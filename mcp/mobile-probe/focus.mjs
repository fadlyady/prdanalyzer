#!/usr/bin/env node
/**
 * focus.mjs — eksplorasi TERARAH & read-only dari tab tertentu (default: Beranda, Profil), untuk grounding fitur.
 *
 *   export QA_ACTIVE_PROFILE=<ALIAS>
 *   node focus.mjs                       # Beranda + Profil, kedalaman 2
 *   node focus.mjs --others              # + scan tab lain (Pesanan, Bantuan): hanya item yang cocok kata kunci WD
 *   node focus.mjs --tabs Profil --depth 1 --max-min 15
 *   node focus.mjs --tabs Profil --only "My Balance|Pengaturan"   # hanya item tingkat-1 yang cocok regex
 *
 * Asumsi: app staging SUDAH login di HP. Tidak me-reset app (noReset), tidak login, tidak mengetik apa pun.
 * Aturan aman:
 *  - Tidak pernah tap label mutasi (hapus/simpan/kirim/bayar/keluar/ubah/tambah/...) atau link eksternal (WA grup, telepon).
 *  - Item sensitif (verifikasi, ubah nomor/email/PIN, OTP, 2FA, aktifkan) TIDAK dibuka — dicatat sebagai "manual"
 *    supaya tidak memicu kirim OTP. Buka manual + `node snap.mjs` bila perlu.
 *  - Halaman yang berisi field input (form) = daun: tidak ada tap lanjutan di dalamnya (tidak ada submit).
 *  - Dialog izin sistem selalu "Jangan izinkan". Switch/checkbox/toggle tidak disentuh.
 * Hasil: projects/<slug>/knowledge/mobile/probe-results/focus_<ts>/NN_*.xml|.png + index.md + navmap.json
 */
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { remote } from 'webdriverio';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : d; };
const flag = n => argv.includes(`--${n}`);
const ROOT = path.resolve(__dirname, '..', '..');
const QA_ENV = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const ENV = QA_ENV.readQaEnv(ROOT);
const PKG = opt('package', ENV.MOBILE_APP_PACKAGE_STAGING || '');
const APPIUM = new URL(opt('appium', ENV.APPIUM_URL || 'http://127.0.0.1:4723'));
const UDID = opt('udid', ENV.ANDROID_DEVICE_SERIAL || null);
const TABS = opt('tabs', 'Beranda,Profil').split(',').map(s => s.trim()).filter(Boolean);
const OTHERS = flag('others') ? ['Pesanan', 'Bantuan'].filter(t => !TABS.includes(t)) : [];
const DEPTH = Number(opt('depth', '2'));
const ONLY = opt('only', null) ? new RegExp(opt('only'), 'i') : null;   // filter item tingkat-1, mis. --only "My Balance|Pengaturan"
const MAX_SCREENS = Number(opt('max', '160'));
const DEADLINE = Date.now() + Number(opt('max-min', '30')) * 60000;
if (!PKG) { console.error('MOBILE_APP_PACKAGE_STAGING belum diisi di .secrets/<QA_ACTIVE_PROFILE>.env'); process.exit(1); }
if (!/\.stag(ing)?$/.test(PKG)) { console.error(`Package ${PKG} bukan build staging — ditolak.`); process.exit(1); }

// ---- aturan label ----
const DENY_RE = /\b(hapus|delete|remove|buat|create|tambah|add|baru|edit|ubah|update|simpan|save|kirim|send|submit|bayar|pay|checkout|top.?up|keluar|bersihkan|clear|reset|logout|log out|nonaktif|aktifkan|broadcast|gabung|join|whatsapp|hubungi|telepon|call|bagikan|share|beri nilai|rating|beli|pesan sekarang|lanjut|lanjutkan|konfirmasi|proses|terapkan|setuju|izinkan)\b/i;
const SUBMITISH_RE = /^(ya|oke?|ok|tarik|simpan|lanjut|kirim|konfirmasi|selesai|terapkan)$/i;
const SENSITIVE_RE = /verifikasi|verify|ubah (nomor|no\.?|email|hp|telepon|pin)|ganti (nomor|no\.?|email|pin)|kirim (kode|otp)|\botp\b|2fa|two.?factor|autentikasi|authenticator|aktifkan|nonaktifkan|lupa pin|reset pin|atur pin|buat pin/i;
const OUT_OF_SCOPE_RE = /ongkir|cek resi|kelola paket|kirim paket|buat order|lacak/i;
const DENY_ID_RE = /hide|show|toggle|switch|banner|logout|delete|remove/i;
const WD_RE = /saldo|balance|tarik|penarikan|withdraw|rekening|bank|mutasi|riwayat|transaksi|dompet|wallet|\bpin\b|keamanan|security|akun|profil|data diri|nomor|no\.? ?hp|e-?mail|kyc|identitas|ktp|limit|otp|2fa|verifikasi/i;
const OVERLAY_SKIP_RE = /^(lewati|skip|nanti( saja| dulu)?|mungkin nanti|lain kali|not now|maybe later|tutup|close|mengerti|oke, mengerti|saya mengerti)$/i;
const PERM_DENY_RE = /jangan izinkan|don.?t allow|tolak|deny/i;

const ts = new Date().toLocaleString('sv-SE', { timeZone: 'Asia/Jakarta' }).replace(/[-:]/g, '').replace(' ', '_').slice(0, 15);
const OUT = path.join(QA_ENV.projectPath(ROOT, 'knowledge') || path.join(ROOT, 'knowledge'), 'mobile', 'probe-results', `focus_${ts}`);
const secrets = Object.entries(ENV).filter(([k, v]) => /^(USER|PASS|PIN)_/.test(k) && v && v.length >= 4).map(([, v]) => v);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);

const ent = s => String(s || '').replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(+d)).replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
function parseNodes(xml) {
  const out = [];
  for (const m of xml.matchAll(/<([\w.]+)\s([^>]*?)\/?>/g)) {
    const a = Object.fromEntries([...m[2].matchAll(/([\w-]+)="([^"]*)"/g)].map(x => [x[1], ent(x[2])]));
    const b = (a.bounds || '').match(/\[(\d+),(\d+)\]\[(\d+),(\d+)\]/); if (!b) continue;
    const box = { x1: +b[1], y1: +b[2], x2: +b[3], y2: +b[4] };
    const label = (a['content-desc'] || a.text || a.hint || '').trim();
    out.push({ cls: m[1], a, box, label, line: label.split('\n')[0].trim(), rid: a['resource-id'] || '' });
  }
  return out;
}
function maskXml(xml) {
  xml = xml.replace(/(<[^>]*password="true"[^>]*?\btext=")([^"]*)(")/g, '$1***$3');
  for (const s of secrets) xml = xml.split(s).join('***');
  return xml;
}
const isNav = n => /Tab \d+ dari \d+/.test(n.label);
const navBtn = (nodes, name) => nodes.find(n => isNav(n) && n.line.toLowerCase() === name.toLowerCase());
const sig = nodes => new Set(nodes.filter(n => n.line && !isNav(n)).map(n => n.line));
const sim = (A, B) => { if (!A.size && !B.size) return 1; let i = 0; for (const x of A) if (B.has(x)) i++; return i / (A.size + B.size - i); };
const isSearch = n => /^(cari|search)/i.test(n.a.hint || n.a.text || n.label || '');
const hasForm = nodes => nodes.some(n => /EditText/.test(n.cls) && !isSearch(n));
const slug = s => String(s || 'x').toLowerCase().replace(/[^\w]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || 'x';
const keyOf = n => (n.rid ? `id:${n.rid}` : '') + `|${n.line}`;

let driver, appiumProc, W = 1080, H = 2340, seq = 0;
const index = [], navmap = {};
async function appiumUp() { try { return (await fetch(new URL('/status', APPIUM))).ok; } catch { return false; } }
async function ensureAppium() {
  if (await appiumUp()) return null;
  const p = spawn('appium', ['--address', APPIUM.hostname, '--port', APPIUM.port || '4723', '--log-level', 'error'], { stdio: 'ignore' });
  for (let i = 0; i < 30; i++) { await sleep(1000); if (await appiumUp()) return p; }
  p.kill(); console.error('Appium gagal start dalam 30 detik.'); process.exit(1);
}
const page = async () => { const xml = await driver.getPageSource(); return { xml, nodes: parseNodes(xml) }; };
async function settle(maxMs = 9000) {
  let last = '', stable = 0; const t0 = Date.now();
  while (Date.now() - t0 < maxMs) {
    const { nodes } = await page(); const s = [...sig(nodes)].join('¦');
    stable = s === last ? stable + 1 : 0; last = s;
    if (stable >= 1 && Date.now() - t0 > 1500) return;
    await sleep(900);
  }
}
const tap = n => driver.execute('mobile: clickGesture', { x: Math.round((n.box.x1 + n.box.x2) / 2), y: Math.round((n.box.y1 + n.box.y2) / 2) });
const scroll = dir => driver.execute('mobile: scrollGesture', { left: Math.round(W * 0.05), top: Math.round(H * 0.14), width: Math.round(W * 0.9), height: Math.round(H * 0.66), direction: dir, percent: 0.75 }).catch(() => false);
async function scrollTop() { for (let i = 0; i < 6; i++) { const r = await scroll('up'); if (r === false) break; } await sleep(500); }

// Kembalikan fokus ke app staging; tangani dialog izin. Return nama package asing bila sempat keluar.
async function ensureForeground() {
  const fg = await driver.getCurrentPackage().catch(() => PKG);
  if (fg === PKG) return null;
  if (/permissioncontroller|packageinstaller/.test(fg)) {
    const { nodes } = await page();
    const deny = nodes.find(n => /permission_deny/.test(n.rid) || PERM_DENY_RE.test(n.line));
    if (deny) { await tap(deny); await sleep(1200); log(`    · dialog izin → "${deny.line || 'deny'}"`); }
    return 'permission-dialog';
  }
  await driver.back().catch(() => {}); await sleep(1200);
  if ((await driver.getCurrentPackage().catch(() => '')) !== PKG) { await driver.activateApp(PKG); await sleep(2500); }
  return fg;
}
async function dismissOverlays() {
  for (let i = 0; i < 3; i++) {
    const { nodes } = await page();
    const s = nodes.find(n => n.a.clickable === 'true' && OVERLAY_SKIP_RE.test(n.line));
    if (!s) return; await tap(s); await sleep(1200); log(`    · overlay → "${s.line}"`);
  }
}
// Dialog konfirmasi saat back (mis. "Keluar dari halaman?"): keluar halaman boleh, keluar AKUN tidak.
async function handleLeaveDialog(nodes) {
  const btnKeluar = nodes.find(n => n.a.clickable === 'true' && /^keluar$/i.test(n.line));
  const btnBatal = nodes.find(n => n.a.clickable === 'true' && /^(batal|tidak|kembali)$/i.test(n.line));
  if (!btnKeluar || !btnBatal) return false;
  const txt = nodes.map(n => n.label).join(' ');
  if (/akun|log ?out|sesi|aplikasi/i.test(txt)) { await tap(btnBatal); await sleep(1000); return 'cancel'; }
  await tap(btnKeluar); await sleep(1500); log('    · dialog keluar halaman → "Keluar"'); return 'left';
}
async function goTab(name) {
  for (let i = 0; i < 6; i++) {
    await ensureForeground();
    const { nodes } = await page();
    const b = navBtn(nodes, name);
    if (b && b.a.selected === 'true') { await scrollTop(); return true; }
    if (b) { await tap(b); await settle(); await dismissOverlays(); continue; }
    if (await handleLeaveDialog(nodes)) continue;
    await driver.back().catch(() => {}); await sleep(1200);
  }
  log('    · gagal kembali via back → restart app (noReset, sesi login tetap)');
  await driver.terminateApp(PKG).catch(() => {}); await driver.activateApp(PKG); await settle(15000); await dismissOverlays();
  const { nodes } = await page(); const b = navBtn(nodes, name);
  if (!b) return false; await tap(b); await settle(); await scrollTop(); return true;
}
async function shot(name, xml) {
  seq += 1; const base = `${String(seq).padStart(3, '0')}_${name}`.slice(0, 90);
  fs.mkdirSync(OUT, { recursive: true });
  fs.writeFileSync(path.join(OUT, `${base}.xml`), maskXml(xml));
  fs.writeFileSync(path.join(OUT, `${base}.png`), Buffer.from(await driver.takeScreenshot(), 'base64'));
  return base;
}
// Tangkap layar + semua posisi scroll. Kembalikan union node & daftar kandidat per posisi.
async function captureAll(name, trail) {
  const files = [], all = []; let prev = null;
  for (let s = 0; s < 6 && seq < MAX_SCREENS; s++) {
    const { xml, nodes } = await page(); const sg = sig(nodes);
    if (prev && sim(prev, sg) > 0.92) break;
    files.push(await shot(s ? `${name}_s${s}` : name, xml)); all.push(...nodes); prev = sg;
    if (s === 0 && hasForm(nodes)) { /* tetap scroll utk lihat form bawah */ }
    await scroll('down'); await sleep(700);
  }
  await scrollTop();
  const labels = [...new Set(all.filter(n => n.line && !isNav(n)).map(n => n.line))];
  const ids = [...new Set(all.map(n => n.rid).filter(Boolean))];
  const fg = await driver.getCurrentPackage().catch(() => '?'); const act = await driver.getCurrentActivity().catch(() => '?');
  index.push({ trail, files, foreground: fg, activity: act, form: hasForm(all), labels: labels.slice(0, 60), ids });
  log(`  ✓ ${trail}  (${files.length} posisi, ${labels.length} label${hasForm(all) ? ', FORM' : ''})`);
  return { nodes: all, sg: new Set(labels), form: hasForm(all), files };
}
function candidates(nodes) {
  const seen = new Set(), out = [];
  for (const n of nodes) {
    if (n.a.clickable !== 'true' || isNav(n)) continue;
    if (/EditText|Switch|CheckBox|RadioButton|ToggleButton/.test(n.cls) || n.a.checkable === 'true') continue;
    const area = (n.box.x2 - n.box.x1) * (n.box.y2 - n.box.y1); if (area > W * H * 0.6 || area < 400) continue;
    if (!n.line && !n.rid) continue;
    if (/^(kembali|back)$/i.test(n.line) || n.box.y2 > H * 0.87) continue;
    const k = keyOf(n); if (seen.has(k) || (n.rid && seen.has(`rid:${n.rid}`))) continue; seen.add(k); if (n.rid) seen.add(`rid:${n.rid}`); out.push(n);
  }
  return out;
}
function verdict(n, { parentWD, depth }) {
  const L = n.line, id = n.rid;
  if (DENY_ID_RE.test(id)) return 'skip: toggle/banner';
  if (SENSITIVE_RE.test(L)) return 'manual: sensitif (bisa memicu OTP/ubah data)';
  if (/^tarik saldo$/i.test(L) && depth >= 1) return 'ok';            // buka form WD (form = daun, tidak ada submit)
  if (DENY_RE.test(L)) return 'skip: label mutasi/eksternal';
  if (depth >= 1 && SUBMITISH_RE.test(L)) return 'skip: tombol aksi';
  if (OUT_OF_SCOPE_RE.test(L)) return 'skip: di luar konteks WD';
  if (depth >= 1 && !parentWD && !WD_RE.test(L)) return 'skip: tidak relevan WD';
  return 'ok';
}
async function findAndTap(key) {
  await scrollTop();
  for (let s = 0; s < 6; s++) {
    const { nodes } = await page(); const n = nodes.find(x => keyOf(x) === key && x.a.clickable === 'true');
    if (n) { await tap(n); await settle(); await dismissOverlays(); return true; }
    const before = sig(nodes); await scroll('down'); await sleep(600);
    if (sim(before, sig((await page()).nodes)) > 0.92) break;
  }
  return false;
}
const timeUp = () => Date.now() > DEADLINE || seq >= MAX_SCREENS;

async function exploreTab(tab, { depthMax, wdOnly }) {
  log(`\n== Tab ${tab}`);
  if (!(await goTab(tab))) { log(`  ✗ tab ${tab} tidak ditemukan`); navmap[tab] = { error: 'tab tidak ditemukan' }; return; }
  const root = await captureAll(`${slug(tab)}`, tab);
  const node = navmap[tab] = { files: root.files, items: [] };
  if (depthMax < 1) return;
  for (const c of candidates(root.nodes)) {
    if (timeUp()) break;
    const label = c.line || c.rid; const item = { label, id: c.rid || null };
    if (ONLY && !ONLY.test(label)) continue;
    let v = verdict(c, { parentWD: !wdOnly, depth: 0 });
    if (v === 'ok' && wdOnly && !WD_RE.test(c.line)) v = 'skip: tidak relevan WD';
    if (v !== 'ok') { item.status = v; node.items.push(item); continue; }
    const key = keyOf(c);
    if (!(await goTab(tab)) || !(await findAndTap(key))) { item.status = 'tidak ditemukan saat diulang'; node.items.push(item); continue; }
    const ext = await ensureForeground();
    if (ext && ext !== 'permission-dialog') { item.status = `membuka app lain (${ext}) — dibatalkan`; node.items.push(item); continue; }
    const now = await page();
    if (sim(root.sg, sig(now.nodes)) > 0.85 && navBtn(now.nodes, tab)?.a.selected === 'true') { item.status = 'tidak ada perpindahan layar'; node.items.push(item); continue; }
    const trail = `${tab} › ${label}`;
    const pg = await captureAll(`${slug(tab)}__${slug(label)}`, trail);
    Object.assign(item, { status: 'dibuka', files: pg.files, form: pg.form, children: [] });
    node.items.push(item);
    const pageWD = WD_RE.test(label) || [...pg.sg].some(l => WD_RE.test(l));
    if (depthMax < 2 || pg.form) { if (pg.form) item.note = 'form → daun (tidak ada tap lanjutan)'; continue; }
    if (!pageWD) { item.note = 'bukan halaman WD → tidak didalami'; continue; }
    for (const c2 of candidates(pg.nodes)) {
      if (timeUp()) break;
      const l2 = c2.line || c2.rid; const sub = { label: l2, id: c2.rid || null };
      if (root.sg.has(c2.line) && !WD_RE.test(c2.line)) continue;      // elemen yang sama dengan root (header dsb.)
      const v2 = verdict(c2, { parentWD: true, depth: 1 });
      if (v2 !== 'ok') { sub.status = v2; item.children.push(sub); continue; }
      // masuk ulang ke halaman induk bila perlu
      if (sim(pg.sg, sig((await page()).nodes)) < 0.5) { if (!(await goTab(tab)) || !(await findAndTap(key))) { sub.status = 'gagal kembali ke halaman induk'; item.children.push(sub); continue; } }
      if (!(await findAndTap(keyOf(c2)))) { sub.status = 'tidak ditemukan'; item.children.push(sub); continue; }
      const ext2 = await ensureForeground();
      if (ext2 && ext2 !== 'permission-dialog') { sub.status = `membuka app lain (${ext2}) — dibatalkan`; item.children.push(sub); continue; }
      const now2 = await page();
      if (sim(pg.sg, sig(now2.nodes)) > 0.85) { sub.status = 'tidak ada perpindahan layar'; item.children.push(sub); continue; }
      const p2 = await captureAll(`${slug(tab)}__${slug(label)}__${slug(l2)}`, `${trail} › ${l2}`);
      Object.assign(sub, { status: 'dibuka', files: p2.files, form: p2.form });
      item.children.push(sub);
      await driver.back().catch(() => {}); await sleep(1200);
      const { nodes: bn } = await page(); await handleLeaveDialog(bn); await ensureForeground();
    }
  }
}
function writeReport() {
  if (!index.length) return;
  const md = [`# Eksplorasi terarah — ${PKG} — ${ts}`, '', `_Tab: ${TABS.join(', ')}${OTHERS.length ? ` + scan kata kunci WD di ${OTHERS.join(', ')}` : ''}; kedalaman ${DEPTH}. Read-only: tanpa ketik/submit; field password & nilai .secrets di-mask._`, '', '## Peta navigasi', ''];
  const line = (it, ind) => `${ind}- **${it.label}** — ${it.status}${it.files ? ` → \`${it.files[0]}\`${it.form ? ' (FORM)' : ''}` : ''}${it.note ? ` _(${it.note})_` : ''}`;
  for (const [tab, t] of Object.entries(navmap)) {
    md.push(`### ${tab}${t.files ? ` → \`${t.files[0]}\`` : ''}`, '');
    for (const it of t.items || []) { md.push(line(it, '')); for (const c of it.children || []) md.push(line(c, '  ')); }
    md.push('');
  }
  const manual = Object.entries(navmap).flatMap(([tab, t]) => (t.items || []).flatMap(it => [[`${tab} › ${it.label}`, it.status], ...(it.children || []).map(c => [`${tab} › ${it.label} › ${c.label}`, c.status])])).filter(([, s]) => /^manual/.test(s || ''));
  if (manual.length) { md.push('## Perlu dibuka manual (lalu `node snap.mjs`)', ''); for (const [p] of manual) md.push(`- ${p}`); md.push(''); }
  md.push('## Layar', '');
  for (const s of index) md.push(`### ${s.trail}`, `- file: ${s.files.map(f => `\`${f}\``).join(', ')} · activity \`${s.activity}\`${s.form ? ' · **FORM**' : ''}`, `- resource-id: ${s.ids.join(', ') || '-'}`, `- label: ${s.labels.join(' · ')}`, '');
  fs.writeFileSync(path.join(OUT, 'index.md'), md.join('\n'));
  fs.writeFileSync(path.join(OUT, 'navmap.json'), JSON.stringify({ package: PKG, ts, tabs: TABS, others: OTHERS, depth: DEPTH, navmap, screens: index }, null, 2));
}

try {
  appiumProc = await ensureAppium();
  driver = await remote({
    hostname: APPIUM.hostname, port: Number(APPIUM.port || 4723), path: '/', logLevel: 'error',
    capabilities: {
      platformName: 'Android', 'appium:automationName': 'UiAutomator2', 'appium:udid': UDID,
      'appium:appPackage': PKG, 'appium:autoLaunch': false, 'appium:noReset': true, 'appium:dontStopAppOnReset': true,
      'appium:newCommandTimeout': 600, 'appium:uiautomator2ServerInstallTimeout': 120000, 'appium:adbExecTimeout': 60000,
    },
  });
  ({ width: W, height: H } = await driver.getWindowSize());
  if ((await driver.getCurrentPackage().catch(() => '')) !== PKG) { await driver.activateApp(PKG); await settle(15000); }
  await dismissOverlays();
  const { nodes } = await page();
  if (!nodes.some(isNav)) await goTab(TABS[0] || 'Beranda');
  if (!(await page()).nodes.some(isNav)) throw new Error('Bottom menu tidak terlihat — pastikan app sudah login & di halaman utama.');
  for (const t of TABS) { if (timeUp()) break; await exploreTab(t, { depthMax: DEPTH, wdOnly: false }); }
  for (const t of OTHERS) { if (timeUp()) break; await exploreTab(t, { depthMax: 1, wdOnly: true }); }
  if (timeUp()) log('\n(batas waktu/jumlah layar tercapai — hasil parsial)');
  await goTab(TABS[0] || 'Beranda').catch(() => {});
} catch (e) { console.error(`[focus] ERROR: ${String(e.message || e).split('\n')[0]}`); process.exitCode = 1; }
finally {
  writeReport();
  try { if (driver) await driver.deleteSession(); } catch { /* ignore */ }
  if (appiumProc) appiumProc.kill();
  if (index.length) console.log(`\nHasil: ${path.relative(ROOT, OUT)}  (${seq} tangkapan)`);
}
