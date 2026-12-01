/**
 * Approval broker — persetujuan MANUSIA sebelum mutasi / kenaikan mode / persetujuan plan.
 * Dipakai bersama oleh browser-qa-guard, mobile-qa-guard, runner, dan scripts/qa_plan.mjs.
 *
 * Prinsip:
 *  - Saluran harus tidak bisa dijawab AI lewat tool: dialog OS di komputer user
 *    (macOS: osascript "choose from list"; Windows: MessageBox; Linux: zenity).
 *  - Fail-safe: tanpa saluran, gagal membuka dialog, dibatalkan, atau timeout -> DITOLAK. Tidak pernah auto-setuju.
 *  - QA_APPROVAL_CHANNEL: dialog (default) | none (selalu tolak). QA_APPROVAL_TIMEOUT_SEC (default 180).
 *  - Unit test menyuntikkan channel tiruan lewat konstruktor (tidak ada bypass lewat .env).
 *
 * Catatan jujur: agent yang sengaja nakal dengan akses shell penuh tetap bisa mengakali mekanisme lokal;
 * tujuan broker = mencegah salah langkah/overreach + jejak audit (channel, waktu) yang dicek saat review.
 */
import { spawn, spawnSync } from 'node:child_process';

export const DECISIONS = {
  approve: 'Setujui sekali',
  approve_scope: 'Setujui semua mutasi TC ini (sesuai plan)',
  approve_untagged: 'Setujui (termasuk data TANPA TAG)',
  reject: 'Tolak',
  stop: 'Hentikan run',
  // Persetujuan plan (2026-12-01): satu keputusan per run
  approve_full: 'Full testing — jalankan create/update/delete sesuai plan',
  approve_restricted: 'Dibatasi — hanya-baca (langkah mutasi = PARTIAL)',
  allow_financial: 'Izinkan aksi finansial yang tertulis di plan',
  deny_financial: 'Jangan izinkan aksi finansial',
  allow_external: 'Izinkan kirim pesan ke penerima data uji (.secrets)',
  deny_external: 'Jangan kirim pesan ke pihak luar',
};

const mask = s => String(s ?? '')
  .replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, m => `${m.slice(0, 2)}***@***`)
  .replace(/(\+?62|0)8\d{6,}/g, m => `${m.slice(0, 4)}******`);

function which(cmd) { try { return spawnSync(process.platform === 'win32' ? 'where' : 'which', [cmd], { stdio: 'ignore' }).status === 0; } catch { return false; } }

function runWithTimeout(cmd, args, timeoutMs) {
  return new Promise(resolve => {
    let out = ''; let done = false;
    const p = spawn(cmd, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    const t = setTimeout(() => { if (!done) { done = true; try { p.kill(); } catch { /* */ } resolve({ timeout: true, code: null, out }); } }, timeoutMs);
    p.stdout.on('data', d => { out += d; });
    p.on('error', e => { if (!done) { done = true; clearTimeout(t); resolve({ error: e.message, code: null, out }); } });
    p.on('close', code => { if (!done) { done = true; clearTimeout(t); resolve({ code, out: out.trim() }); } });
  });
}

/** Channel dialog OS. options = daftar kunci DECISIONS; mengembalikan kunci terpilih atau null. */
export class DialogChannel {
  constructor(env = {}) { this.platform = process.platform; this.env = env; }
  get name() { return `dialog:${this.platform}`; }
  available() {
    if (this.platform === 'darwin') return which('osascript') ? { ok: true } : { ok: false, reason: 'osascript tidak tersedia' };
    if (this.platform === 'win32') return which('powershell') ? { ok: true } : { ok: false, reason: 'powershell tidak tersedia' };
    if (which('zenity') && (process.env.DISPLAY || process.env.WAYLAND_DISPLAY)) return { ok: true };
    return { ok: false, reason: 'tidak ada dialog grafis (zenity + DISPLAY) di sistem ini' };
  }
  async ask({ title, message, options, timeoutMs }) {
    const labels = options.map(k => DECISIONS[k]);
    if (this.platform === 'darwin') {
      // Escape string AppleScript: backslash, kutip, baris baru (\n dikenali AppleScript di dalam literal string)
      const esc = x => String(x).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r?\n/g, '\\n');
      const def = options.includes('reject') ? ` default items {"${esc(DECISIONS.reject)}"}` : '';
      const script = `set r to choose from list {${labels.map(l => `"${esc(l)}"`).join(', ')}} with title "${esc(title)}" with prompt "${esc(message)}"${def} OK button name "Pilih" cancel button name "Batal"\nif r is false then return "BATAL"\nreturn item 1 of r`;
      const r = await runWithTimeout('osascript', ['-e', script], timeoutMs);
      return r.timeout ? { timeout: true } : { choice: options[labels.indexOf(r.out)] || null, raw: r.out, error: r.error };
    }
    if (this.platform === 'win32') {
      // Yes = pilihan pertama (setujui), No = tolak, Cancel = hentikan.
      const ps = `Add-Type -AssemblyName PresentationFramework; $r=[System.Windows.MessageBox]::Show(@'\n${message}\n\nYes = ${labels[0]} | No = Tolak | Cancel = Hentikan run\n'@, '${String(title).replace(/'/g, "''")}', 'YesNoCancel', 'Warning', 'No'); Write-Output $r`;
      const r = await runWithTimeout('powershell', ['-NoProfile', '-Command', ps], timeoutMs);
      if (r.timeout) return { timeout: true };
      return { choice: r.out === 'Yes' ? options[0] : r.out === 'Cancel' && options.includes('stop') ? 'stop' : 'reject', raw: r.out };
    }
    const args = ['--list', '--title', title, '--text', message, '--column', 'Keputusan', ...labels, '--width', '640', '--height', '420'];
    const r = await runWithTimeout('zenity', args, timeoutMs);
    return r.timeout ? { timeout: true } : { choice: options[labels.indexOf(r.out)] || null, raw: r.out };
  }
}

export class ApprovalBroker {
  /** @param channel  objek {name, available(), ask()} — default DialogChannel; unit test menyuntikkan tiruan. */
  constructor(env = {}, channel = null) { this.reload(env); this.channel = channel; this.history = []; }
  reload(env = {}) {
    this.env = env;
    this.mode = (env.QA_APPROVAL_CHANNEL || 'dialog').toLowerCase();
    this.timeoutMs = Math.max(15, Number(env.QA_APPROVAL_TIMEOUT_SEC || 180)) * 1000;
    return this;
  }
  getChannel() { if (this.channel) return this.channel; if (this.mode === 'none') return null; return new DialogChannel(this.env); }
  status() {
    const ch = this.getChannel();
    if (!ch) return { available: false, channel: 'none', reason: 'QA_APPROVAL_CHANNEL=none — semua permintaan persetujuan ditolak.' };
    const a = ch.available();
    return { available: a.ok, channel: ch.name, reason: a.ok ? undefined : a.reason };
  }

  /**
   * @param req {kind:'mode'|'action'|'plan'|'tc', title, lines:[], options?:[keys], context?:{}}
   * @returns {decision, approved, allowUntagged, scope, channel, at, latencyMs, reason}
   */
  async request(req) {
    const t0 = Date.now();
    const options = req.options || ['approve', 'reject', 'stop'];
    const base = { kind: req.kind, at: new Date().toISOString(), context: req.context || {} };
    const finish = (decision, extra = {}) => {
      const rec = { ...base, decision, approved: decision.startsWith('approve'), allowUntagged: decision === 'approve_untagged',
        scope: decision === 'approve_scope' ? 'tc' : decision.startsWith('approve') ? 'once' : null,
        channel: extra.channel || null, latencyMs: Date.now() - t0, reason: extra.reason };
      this.history.push(rec); return rec;
    };
    const ch = this.getChannel();
    if (!ch) return finish('reject', { channel: 'none', reason: 'Saluran persetujuan dimatikan (QA_APPROVAL_CHANNEL=none) — ditolak (fail-safe).' });
    const av = ch.available();
    if (!av.ok) return finish('reject', { channel: ch.name, reason: `Saluran persetujuan tidak tersedia (${av.reason}) — ditolak (fail-safe). Jalankan di komputer user yang bisa menampilkan dialog.` });
    const message = mask([...(req.lines || [])].join('\n')).slice(0, 1800);
    let r;
    try { r = await ch.ask({ title: mask(req.title || 'Persetujuan QA'), message, options, timeoutMs: this.timeoutMs }); }
    catch (e) { return finish('reject', { channel: ch.name, reason: `Dialog gagal (${e.message}) — ditolak (fail-safe).` }); }
    if (r.timeout) return finish('reject', { channel: ch.name, reason: `Tidak dijawab dalam ${this.timeoutMs / 1000} detik — ditolak (fail-safe).` });
    if (!r.choice || !options.includes(r.choice)) return finish('reject', { channel: ch.name, reason: r.error ? `Dialog error: ${r.error}` : 'Dibatalkan user.' });
    return finish(r.choice, { channel: ch.name });
  }
}

/** Ringkasan aksi mutasi untuk isi dialog. */
export function describeAction({ tcId, step, action, category, elementText, contextText, url, tag, untagged, value }) {
  let path = url; try { const u = new URL(url); path = u.pathname + (u.search ? '?…' : ''); } catch { /* */ }
  return [
    `TC: ${tcId || '-'}  Langkah: ${step || '-'}`,
    `Aksi: ${action}  Kategori mutasi: ${category}`,
    `Elemen: ${String(elementText || '-').slice(0, 80)}`,
    contextText ? `Konteks: ${String(contextText).replace(/\s+/g, ' ').slice(0, 160)}` : null,
    value ? `Nilai: ${String(value).slice(0, 60)}` : null,
    `Halaman: ${path || '-'}`,
    untagged ? `PERHATIAN: data TIDAK ber-TAG run (${tag}). Pilih "${DECISIONS.approve_untagged}" hanya bila yakin.` : `TAG run: ${tag}`,
  ].filter(Boolean);
}
