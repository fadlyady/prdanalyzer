'use strict';
/**
 * Lease akun & pencatatan kuota saat run (D-033/D-039, CS-32).
 *  - Lease: file `projects/<slug>/.locks/<AKUN>.json` {owner, feature, plan, since, ttl_min}. Mencegah dua sesi/runner di
 *    KOMPUTER YANG SAMA memakai akun yang sama bersamaan (mis. web & mobile, atau dua sesi Claude). Antar-komputer tetap
 *    lewat koordinasi tim / log akun harian, karena folder projects/ lokal.
 *  - Lease kedaluwarsa (ttl) atau milik owner yang sama boleh diambil ulang. Lepas otomatis di akhir run.
 *  - Pemakaian kuota: TC yang benar-benar dijalankan (bukan BLOCKED/NOT IN SCOPE) dan punya field Resources ->
 *    baris di `runs/resource_usage.jsonl` fitur (dibaca qa_resource.py budget & qa_exec_plan.py).
 */
const fs = require('fs'); const os = require('os'); const path = require('path');

const ownerId = (extra = '') => `${os.userInfo().username}@${os.hostname()}${extra ? ':' + extra : ''}`;
const lockDir = projectDir => path.join(projectDir, '.locks');
const lockFile = (projectDir, account) => path.join(lockDir(projectDir), `${String(account).replace(/[^\w-]/g, '_')}.json`);

function readLock(projectDir, account) {
  try { return JSON.parse(fs.readFileSync(lockFile(projectDir, account), 'utf8')); } catch { return null; }
}
function expired(l, now = Date.now()) { return !l || (Date.parse(l.since) + (Number(l.ttl_min) || 120) * 60000) < now; }
function pidAlive(pid) { try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; } }
/** Lease masih berlaku: belum kedaluwarsa dan prosesnya masih hidup (proses yang mati/crash tidak menahan akun). */
function active(l) { return Boolean(l) && !expired(l) && l.pid !== process.pid && (l.host !== os.hostname() || pidAlive(l.pid)); }

/** {ok:true} atau {ok:false, holder} bila akun sedang dipakai proses lain yang masih hidup. */
function acquire(projectDir, account, { owner = ownerId(), feature = null, plan = null, ttlMin = 180, force = false } = {}) {
  if (!projectDir || !account) return { ok: true, skipped: true };
  const cur = readLock(projectDir, account);
  if (active(cur) && !force) return { ok: false, holder: cur };
  fs.mkdirSync(lockDir(projectDir), { recursive: true });
  const l = { account, owner, host: os.hostname(), pid: process.pid, feature, plan, since: new Date().toISOString(), ttl_min: ttlMin };
  fs.writeFileSync(lockFile(projectDir, account), JSON.stringify(l, null, 2));
  return { ok: true, lease: l, replaced: cur && active(cur) ? cur : null };
}
function release(projectDir, account) {
  if (!projectDir || !account) return false;
  const cur = readLock(projectDir, account);
  if (cur && cur.pid === process.pid && cur.host === os.hostname()) { try { fs.unlinkSync(lockFile(projectDir, account)); } catch { /* sudah hilang */ } return true; }
  return false;
}

/** 'otp:1@owner; wd:1@OWNER_1' -> [{kind, n, who}] (sama dengan exec_plan.parse_resources). */
function parseResources(text) {
  const out = [];
  for (const part of String(text || '').split(/[;,]/)) {
    const m = part.match(/^\s*([\w.-]+)\s*:\s*([\d.]+)\s*(?:@\s*([\w.-]+))?\s*$/);
    if (m) out.push({ kind: m[1].toLowerCase(), n: Number(m[2]), who: m[3] || '' });
  }
  return out;
}
/** Catat pemakaian untuk TC yang dijalankan. account = akun login run (dipakai bila who kosong atau = role run). */
// waktu lokal + offset (mis. 2026-12-16T10:00:00+07:00): reset kuota (00:00 / 05:00) dihitung dalam waktu lokal.
// toISOString() (UTC tanpa penanda) membuat run 05:00–12:00 WIB terbaca sebelum reset 05:00 -> kuota terhitung kurang.
function localIso(d = new Date()) {
  const off = -d.getTimezoneOffset(), a = Math.abs(off);
  return new Date(d.getTime() + off * 60000).toISOString().slice(0, 19) + (off >= 0 ? '+' : '-') + String(Math.floor(a / 60)).padStart(2, '0') + ':' + String(a % 60).padStart(2, '0');
}

function recordUsage(featureDir, results, planTcs, { account, role, runId }) {
  if (!featureDir || !account) return 0;
  const byId = new Map((planTcs || []).map(t => [t.id, t]));
  const lines = [];
  for (const r of results || []) {
    if (!r || /^(BLOCKED|NOT IN SCOPE)/.test(r.status || '')) continue;
    if (r.mutation_blocked && r.mutation_executed === false) continue; // mutasi pertama sudah diblokir (mis. persetujuan "Dibatasi") -> kuota tidak terpakai
    const tc = byId.get(r.id); if (!tc || !tc.resources) continue;
    for (const u of parseResources(tc.resources)) {
      const acc = !u.who || u.who.toLowerCase() === String(role || '').toLowerCase() ? account : (/^[A-Z][A-Z0-9_]*_\d+$/.test(u.who) ? u.who : null);
      if (!acc) continue; // role lain: bukan akun run ini
      lines.push(JSON.stringify({ t: localIso(), kind: u.kind, n: u.n, account: acc, tc: r.id, run: runId || null, source: 'runner' }));
    }
  }
  if (!lines.length) return 0;
  fs.mkdirSync(path.join(featureDir, 'runs'), { recursive: true });
  fs.appendFileSync(path.join(featureDir, 'runs', 'resource_usage.jsonl'), lines.join('\n') + '\n');
  return lines.length;
}

module.exports = { ownerId, acquire, release, readLock, expired, active, parseResources, recordUsage, lockFile };
