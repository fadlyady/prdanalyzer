/**
 * Audit run (fase 1 rencana "plan sebagai kontrak", 2026-12-01).
 *  - Log append-only berantai hash: setiap entri membawa `prev` (hash entri sebelumnya, "GENESIS" untuk entri pertama)
 *    dan `h` = sha256(kanonik(entri tanpa h)). Satu baris diubah/dihapus = rantai putus -> laporan menandai run INVALID.
 *    Kanonik = JSON kunci terurut tanpa spasi (sama dengan json.dumps(sort_keys=True, separators=(',',':'), ensure_ascii=False)).
 *  - Rujukan data di plan/TC: {{TAG}}, {{secret:KEY}}, {{secret:KEY#n}}, {{secret:KEY#n.name|phone}}, {{date:+35d}}, {{date:+35d|id-long}},
 *    {{date:+35d|months-ahead}}. Nilai rahasia diresolve DI DALAM guard (AI hanya melihat nama key) dan tidak pernah ditulis ke log.
 *  - Penyamaran nilai untuk log: rujukan tetap ditulis sebagai rujukan; nilai literal disamarkan (email/telepon).
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

export const GENESIS = 'GENESIS';

export function canon(v) {
  if (v === undefined) return 'null';
  if (v === null || typeof v !== 'object') return JSON.stringify(v);
  if (Array.isArray(v)) return `[${v.map(x => (x === undefined ? 'null' : canon(x))).join(',')}]`;
  return `{${Object.keys(v).filter(k => v[k] !== undefined).sort().map(k => `${JSON.stringify(k)}:${canon(v[k])}`).join(',')}}`;
}
export const sha256 = s => crypto.createHash('sha256').update(String(s), 'utf8').digest('hex');

/** Entri berantai: {...obj, prev} + h. */
export function chainEntry(prev, obj) {
  const e = { ...obj, prev: prev || GENESIS };
  delete e.h;
  return { ...e, h: sha256(canon(e)) };
}

export function lastHash(file) {
  try {
    const lines = fs.readFileSync(file, 'utf8').split('\n').filter(l => l.trim());
    if (!lines.length) return null;
    return JSON.parse(lines[lines.length - 1]).h || null;
  } catch { return null; }
}

/** Verifikasi rantai satu file .jsonl -> {ok, entries, brokenAt, reason}. File tanpa h sama sekali = format lama (unchained). */
export function verifyChain(file) {
  if (!fs.existsSync(file)) return { ok: true, entries: 0, missing: true };
  const lines = fs.readFileSync(file, 'utf8').split('\n').filter(l => l.trim());
  let prev = GENESIS; let chained = 0;
  for (let i = 0; i < lines.length; i++) {
    let o; try { o = JSON.parse(lines[i]); } catch { return { ok: false, entries: lines.length, brokenAt: i + 1, reason: 'baris bukan JSON' }; }
    if (!o.h) { if (chained) return { ok: false, entries: lines.length, brokenAt: i + 1, reason: 'entri tanpa hash di tengah rantai' }; continue; }
    const { h, ...rest } = o;
    if (rest.prev !== prev) return { ok: false, entries: lines.length, brokenAt: i + 1, reason: 'prev tidak cocok (entri dihapus/disisipkan)' };
    if (sha256(canon(rest)) !== h) return { ok: false, entries: lines.length, brokenAt: i + 1, reason: 'hash tidak cocok (entri diubah)' };
    prev = h; chained++;
  }
  return { ok: true, entries: lines.length, chained, unchained: chained === 0 && lines.length > 0 };
}

/** Penulis log berantai (satu instans per file). */
export class ChainLog {
  constructor(file = null) { this.setFile(file); }
  setFile(file) {
    this.file = file || null; this.prev = null;
    if (this.file) { fs.mkdirSync(path.dirname(this.file), { recursive: true }); this.prev = lastHash(this.file); }
    return this;
  }
  append(obj) {
    const e = chainEntry(this.prev, obj);
    if (this.file) { try { fs.appendFileSync(this.file, JSON.stringify(e) + '\n'); this.prev = e.h; } catch { /* disk penuh dsb. */ } }
    else this.prev = e.h;
    return e;
  }
}

// ---------- Penyamaran ----------
export const maskText = s => String(s ?? '')
  .replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, m => `${m.slice(0, 2)}***@***`)
  .replace(/(\+?62|0)8\d{6,}/g, m => `${m.slice(0, 4)}******`)
  .replace(/\b\d{10,15}\b/g, m => `${m.slice(0, 4)}******`);

// ---------- Rujukan data ----------
// {{lit:X}} = teks literal "{{X}}" (mis. parameter template WhatsApp {{1}} / {{nama}}) — tidak diresolve sebagai rujukan.
const REF = /\{\{\s*(TAG|lit:[^}]+|secret:[A-Z0-9_]+(?:#\d+(?:\.(?:name|phone))?)?|date:[^}]+)\s*\}\}/g;
export const hasRef = s => typeof s === 'string' && new RegExp(REF.source).test(s);
export const refsIn = s => (typeof s === 'string' ? [...s.matchAll(new RegExp(REF.source, 'g'))].map(m => m[1].trim()) : []);

const HARI = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];

/** {{date:+35d|fmt}} relatif ke `base` (tanggal mulai run). fmt: iso (default) | id-long | dd/mm/yyyy | months-ahead. */
export function resolveDate(spec, base = new Date()) {
  const [offRaw, fmtRaw] = spec.split('|').map(x => x.trim());
  const m = /^([+-]?\d+)\s*([dwm])?$/i.exec(offRaw || '+0d');
  if (!m) throw new Error(`Rujukan tanggal tidak valid: {{date:${spec}}}`);
  const n = Number(m[1]); const unit = (m[2] || 'd').toLowerCase();
  const d = new Date(base.getFullYear(), base.getMonth(), base.getDate());
  if (unit === 'd') d.setDate(d.getDate() + n); else if (unit === 'w') d.setDate(d.getDate() + 7 * n); else d.setMonth(d.getMonth() + n);
  const fmt = (fmtRaw || 'iso').toLowerCase();
  const p = x => String(x).padStart(2, '0');
  if (fmt === 'iso') return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  if (fmt === 'id-long') return `${HARI[d.getDay()]}, ${d.getDate()} ${BULAN[d.getMonth()]} ${d.getFullYear()}`;
  if (fmt === 'dd/mm/yyyy') return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
  if (fmt === 'months-ahead') return String((d.getFullYear() - base.getFullYear()) * 12 + d.getMonth() - base.getMonth());
  throw new Error(`Format tanggal tidak dikenal: ${fmt}`);
}

/** Pecah nilai .secrets daftar "nomor:Nama,nomor:Nama" atau "a,b,c" menjadi item {raw, name, phone}. */
export function secretItems(raw) {
  return String(raw || '').split(',').map(s => s.trim()).filter(Boolean).map(x => {
    const i = x.indexOf(':');
    if (i > 0) { const a = x.slice(0, i).trim(); const b = x.slice(i + 1).trim(); const aNum = /^\+?\d[\d\s-]{6,}$/.test(a); return { raw: x, phone: aNum ? a : b, name: aNum ? b : a }; }
    return /^\+?\d[\d\s-]{6,}$/.test(x) ? { raw: x, phone: x, name: '' } : { raw: x, phone: '', name: x };
  });
}

/**
 * Resolve rujukan dalam string. Mengembalikan {value, refs, secret} — secret=true bila memuat nilai .secrets (jangan dilog).
 * Rujukan yang tidak bisa diresolve -> error (lebih baik gagal daripada mengetik "{{secret:..}}" ke aplikasi).
 */
export function resolveRefs(s, { tag = '', env = {}, base = new Date() } = {}) {
  if (typeof s !== 'string' || !s.includes('{{')) return { value: s, refs: [], secret: false };
  const refs = []; let secret = false;
  const value = s.replace(REF, (_, inner) => {
    const r = inner.trim(); refs.push(r);
    if (r.startsWith('lit:')) return `{{${r.slice(4).trim()}}}`;
    if (r === 'TAG') { if (!tag) throw new Error('{{TAG}} dipakai tetapi TAG run belum ada (muat plan / set mode dulu).'); return tag; }
    if (r.startsWith('date:')) return resolveDate(r.slice(5), base);
    const m = /^secret:([A-Z0-9_]+)(?:#(\d+)(?:\.(name|phone))?)?$/.exec(r);
    if (!m) throw new Error(`Rujukan tidak dikenal: {{${r}}}`);
    const raw = env[m[1]];
    if (raw === undefined || raw === '') throw new Error(`Key ${m[1]} tidak ada / kosong di .secrets profil aktif — lengkapi dulu (readiness).`);
    secret = true;
    if (!m[2]) return raw;
    const it = secretItems(raw)[Number(m[2]) - 1];
    if (!it) throw new Error(`${m[1]} tidak punya item ke-${m[2]}.`);
    return m[3] === 'name' ? it.name : m[3] === 'phone' ? it.phone : it.raw;
  });
  return { value, refs, secret };
}

/** Resolve semua string di objek target (selector/text/name/...). */
export function resolveTarget(t, ctx) {
  if (!t || typeof t !== 'object') return { target: t, secret: false, refs: [] };
  const out = {}; let secret = false; const refs = [];
  for (const [k, v] of Object.entries(t)) {
    if (typeof v === 'string') { const r = resolveRefs(v, ctx); out[k] = r.value; secret = secret || r.secret; refs.push(...r.refs); } else out[k] = v;
  }
  return { target: out, secret, refs };
}

/** Nilai untuk log: rujukan rahasia tetap sebagai rujukan; selain itu nilai hasil resolve yang disamarkan. */
export function logValue(raw, resolved) {
  if (raw === undefined || raw === null) return undefined;
  const refs = refsIn(raw);
  if (refs.some(r => r.startsWith('secret:'))) return String(raw);
  return maskText(String(resolved ?? raw)).slice(0, 200);
}
