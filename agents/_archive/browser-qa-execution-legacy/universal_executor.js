/**
 * Universal Agnostic Test Case Executor for browser-qa-execution skill
 *
 * Capabilities:
 * - Application-agnostic (E-Commerce, CRM, Admin Portals, etc.)
 * - Reads Markdown (.md) testcases parsed via parse_testcase.py
 * - Connects to active Google Chrome via CDP (port 9222)
 * - Interprets natural language steps (navigate, fill, click, select, assert)
 * - Enforces fast dropdown fallback (no 30s hangs)
 * - Detects backend/DB dependencies and marks PARTIAL TEST WITH REASON
 * - Records exploratory charters from real results only (--charter-results); otherwise 'TIDAK DIJALANKAN'
 * - Compiles executive Word report (.docx) without embedded images
 */

const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const {
  ensureBrowserOpen,
  closeBrowser,
  validateCredentialsForRole,
  getDetailedCredentialsFromEnv,
  discoverUrlVariables,
  checkRuntimeDependencies,
  getOpenBrowserTabs,
  checkCDPAlive,
  resolveProjectRoot,
  resolveTestCaseUrl
} = require('./test_runner_bridge');

const PROJECT_ROOT = resolveProjectRoot(__dirname);
// Lokasi dari scripts/lib/qa-paths.json: run tanpa fitur terdaftar -> runner-skill/browser-execution/_unassigned-runs/
const AUTOMATE_RESULT_DIR = require(path.join(PROJECT_ROOT, 'scripts', 'lib', 'qa-env.cjs')).unassignedRunsDir(PROJECT_ROOT, 'web');
const ENV_PATH = path.join(PROJECT_ROOT, '.env');
const CDP_URL = process.env.CDP_URL || 'http://localhost:9222';

// 1. Read .env file
const { readQaEnv } = require(path.join(PROJECT_ROOT, 'scripts', 'lib', 'qa-env.cjs'));
function loadEnv() {
  return readQaEnv(PROJECT_ROOT);
}
function loadEnvLegacy() {
  if (!fs.existsSync(ENV_PATH)) return {};
  const content = fs.readFileSync(ENV_PATH, 'utf-8');
  const env = {};
  content.split('\n').forEach(line => {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) return;
    const [k, ...v] = trimmed.split('=');
    if (k && v.length) env[k.trim()] = v.join('=').trim().replace(/^["']|["']$/g, '');
  });
  return env;
}

// 2. Create timestamped run directory
const QA_ENV = require(path.join(PROJECT_ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const { computeVerdict, verdictSummary } = require(path.join(PROJECT_ROOT, 'scripts', 'lib', 'verdict.cjs'));
let RUN_LOC = null; // lokasi run & laporan (projects/<slug>/features/<fitur>/ bila terdaftar)
let CURRENT_RUN = null;
// Log run ke <run>/run.log (konsol sudah tersamar) agar error bisa dianalisa dari folder run
let RUN_LOG = null;
const _con = { log: console.log, warn: console.warn, error: console.error };
function attachRunLog(dir) {
  try { RUN_LOG = fs.createWriteStream(path.join(dir, 'run.log'), { flags: 'a' }); } catch (e) { RUN_LOG = null; return; }
  const strip = a => a.map(x => (typeof x === 'string' ? x : (x && x.stack) || JSON.stringify(x))).join(' ').replace(/\x1b\[[0-9;]*m/g, '');
  for (const k of ['log', 'warn', 'error']) console[k] = (...a) => { _con[k](...a); try { RUN_LOG && RUN_LOG.write(`[${new Date().toISOString()}] ${k === 'log' ? '' : k.toUpperCase() + ' '}${strip(a)}\n`); } catch (e) { /* abaikan */ } };
}

function createRunDir(featureName = 'test', sourceFile = null) {
  RUN_LOC = QA_ENV.resolveRunLocation(PROJECT_ROOT, featureName, AUTOMATE_RESULT_DIR, sourceFile);
  const now = new Date();
  const pad = n => String(n).padStart(2, '0');
  const timestamp = `${now.getFullYear()}${pad(now.getMonth()+1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
  const cleanFeature = featureName.toLowerCase().replace(/[^a-z0-9_-]/g, '_').slice(0, 30);
  const runId = `run_${cleanFeature}_${timestamp}`;
  const runDir = path.join(RUN_LOC.runsDir, runId);
  fs.mkdirSync(runDir, { recursive: true });
  QA_ENV.registerRun(PROJECT_ROOT, RUN_LOC, { run_id: runId, path: runDir, executor: 'universal_executor', started_at: new Date().toISOString(), status: 'started' });
  attachRunLog(runDir);
  CURRENT_RUN = { runId, runDir };
  return { runId, runDir, timestamp };
}

// 3. Parse testcase file (Markdown or Excel) with Mandatory Schema Contract Guard
function parseTestcaseFile(filePath) {
  const pyScript = path.resolve(__dirname, 'parse_testcase.py');
  const stdout = execSync(`python3 "${pyScript}" "${filePath}"`, { encoding: 'utf-8' });
  const parsed = JSON.parse(stdout);

  if (parsed.contract_status === 'FAILED') {
    throw new Error(`[CONTRACT ERROR] Seluruh skenario dalam file (${filePath}) gagal validasi kontrak wajib (id/title/steps/expected). Rincian: ${JSON.stringify(parsed.invalid_testcases, null, 2)}`);
  }

  if (parsed.contract_status === 'NO_TESTCASE' || parsed.contract_status === 'NO_WEB_TESTCASE') {
    throw new Error(`[CONTRACT ERROR] ${parsed.contract_status}: tidak ada test case web yang bisa dijalankan dari ${filePath}` +
      (parsed.not_web_count ? ` (${parsed.not_web_count} TC untuk platform lain: NOT IN SCOPE).` : ' (format heading TC tidak terbaca).'));
  }
  if (parsed.not_web_count) {
    console.warn(`\x1b[33m[SCOPE] ${parsed.not_web_count} TC bukan untuk web (mobile/API/DB) -> NOT IN SCOPE run ini.\x1b[0m`);
  }

  if (parsed.contract_status === 'PARTIAL_VALID') {
    console.warn(`\x1b[33m[CONTRACT WARNING] Ditemukan ${parsed.invalid_count} test case yang tidak memenuhi kontrak wajib dari total ${parsed.total_testcases} skenario:\x1b[0m`);
    parsed.invalid_testcases.forEach(inv => {
      console.warn(`   ⚠ Dilewati: [${inv.id || 'NO-ID'}] "${inv.title || 'Untitled'}" -> Masalah: ${inv.reasons.join(', ')}`);
    });
  }

  return parsed;
}

// Backward-compatible alias
const parseMarkdownTestcase = parseTestcaseFile;

// 3b. Pola langkah & expected (dipakai runner DAN preflight --lint, supaya keduanya tidak menyimpang)
const STEP_RE = {
  precondLogin: /^(user|pengguna)\s+(telah|sudah)\s+login\b/i,
  wait: /^(tekan\s+(tombol\s+)?enter|tunggu)\b/i,
  nav: /(?:akses\s*menu|navigasi(?:\s*ke)?|buka\s*halaman|berada\s+di\s+halaman)\s*(.+?)\.?\s*$/i,
  checkbox: /(?:tekan|klik|centang)\s*(?:box\s*)?(?:checklist|checkbox)(?:\s*pada\s*([^\.]+))?/i,
  ddOpen: /^(?:klik|tekan|buka)\s+(?:dropdown|combobox|select|pilihan)\s*(?:filter\s*)?["“']([^"”']+)["”']\.?\s*$/i,
  optPick: /^(cari\s+dan\s+)?pilih\s+opsi\b[^"“']*["“']([^"”']+)["”']/i,
  dropdown: /(?:dropdown|pilih)\s*(?:filter)?\s*["']([^"']+)["']\s*(?:dan\s*pilih\s*opsi\s*["']([^"']+)["']|.*?pilih\s*opsi\s*["']([^"']+)["'])/i,
  input: /(?:input|field|pencarian|masukkan)\s*["']?([^"']*)["']?,\s*(?:masukkan|ketik|input)\s*(?:kata\s*kunci|nomor|string)?\s*["']([^"']+)["']/i,
  click: /(?:klik|tekan)\s*(?:tombol|button|link|opsi|menu)?\s*["“']([^"”']+)["”']/i,
  // Label tanpa kutip ("Tekan tombol Aksi Massal" / "Tekan opsi Aktifkan"): dicocokkan PERSIS ke teks tombol/opsi.
  clickBare: /^(?:klik|tekan|pilih)\s+(?:tombol|button|link|opsi|menu)\s+([^"“”'.]{2,60}?)\s*\.?$/i,
};
const NAV_PREFIX_RE = /^(?:akses\s*menu|navigasi|buka\s*halaman)\b/i;

/** Nama pola runner untuk satu langkah, atau null bila tidak dikenali (-> BLOCKED saat run). */
function classifyStep(text) {
  const t = String(text || '').trim();
  if (STEP_RE.precondLogin.test(t)) return 'precondition_login';
  if (STEP_RE.wait.test(t)) return 'wait';
  if (STEP_RE.nav.test(t)) return 'navigation';
  if (STEP_RE.checkbox.test(t)) return 'checkbox';
  if (STEP_RE.ddOpen.test(t)) return 'dropdown_open';
  if (STEP_RE.optPick.test(t)) return 'option_pick';
  if (STEP_RE.dropdown.test(t)) return 'dropdown_select';
  if (STEP_RE.input.test(t)) return 'input';
  if (STEP_RE.click.test(t)) return 'click';
  if (STEP_RE.clickBare.test(t)) return 'click_unquoted';
  return null;
}

const EXP_RE = {
  loading: /(indikator\s+loading|loading|skeleton|spinner|memuat\s+data)/i,
  refreshed: /(jumlah|total)\s+(data|baris|hasil)[^"“]*?(ter-?update|terupdate|berubah|diperbarui|sesuai\s+hasil)/i,
  othersHidden: /\b(lain|lainnya)\b[^"“]*?(tidak|tak)\s+(ditampilkan|tampil|muncul)/i,
  contains: /(mengandung|memuat|berisi|contain|keyword|kata\s*kunci|case[-\s]?insensitive)/i,
};

/** Jenis verifikasi untuk satu baris Expected. 'unverifiable' -> PASSED (LOW CONFIDENCE). */
function classifyExpected(line) {
  const l = String(line || '');
  if (/^\[(API|DB|LOG|NETWORK|DATABASE)[^\]]*\]/i.test(l)) return 'non_ui';
  const quoted = /["“”][^"“”]{1,120}["“”]/.test(l);
  if (/^(jika|apabila|bila|kalau|if)\b/i.test(l)) return /(tidak\s+ada|belum\s+tersedia|kosong|empty|tidak\s+ditemukan)/i.test(l) && quoted ? 'conditional_empty' : 'unverifiable';
  if (quoted && /selain\s+["“]/i.test(l)) return 'except';
  if (quoted && /kolom\s+["“]/i.test(l)) return 'column';
  if (quoted) return 'text';
  if (EXP_RE.othersHidden.test(l)) return 'others_hidden';
  if (EXP_RE.refreshed.test(l)) return 'observed_refresh';
  if (EXP_RE.loading.test(l)) return 'observed_loading';
  return 'unverifiable';
}

/** Saran kategori kegagalan untuk reviewer (product/script/environment/data) + alasan singkat. */
function suggestCategory(note, refreshed, selConfirmed = null) {
  const n = String(note || '');
  if (/^MISSING OPTION/.test(n)) return { suggested_category: 'product', suggestion: 'Opsi di TC tidak ada di UI: bila PRD memang menyebut opsi ini -> product; bila hanya beda penamaan -> perbaiki TC (status jadi bukan defect).' };
  if (/tidak terpilih|tidak bisa dipilih|tidak ditemukan\/tidak bisa diklik|tidak ditemukan\.?$/.test(n) && !/^Expected/.test(n)) return { suggested_category: 'script', suggestion: 'Elemen/locator tidak cocok — cek screenshot sebelum dianggap defect.' };
  if (/^Expected/.test(n) && refreshed === false && selConfirmed === true) return { suggested_category: 'product', suggestion: 'Opsi filter terverifikasi terpilih tetapi isi tabel tidak berubah — kemungkinan filter tidak bekerja (cek screenshot & network).' };
  if (/^Expected/.test(n) && refreshed === false) return { suggested_category: 'script', suggestion: 'Isi tabel tidak berubah setelah filter — pastikan filter benar-benar diterapkan (cek screenshot) sebelum dianggap defect.' };
  if (/^Expected/.test(n)) return { suggested_category: 'product', suggestion: 'Data teramati tidak sesuai Expected setelah filter diterapkan — cek screenshot & nilai contoh.' };
  return {};
}

/** Preflight: prediksi hasil per TC sebelum browser dibuka (langkah tak dikenali, mutasi, expected tak terverifikasi). */
function lintTestcases(testcases, POLICY, env = null) {
  // Akun per role (hanya NAMA variabel yang dicek, nilai kredensial tidak dibaca/ditampilkan)
  const hasAccount = role => !env || !role || Object.keys(env).some(k => new RegExp(`^USER_${String(role).replace(/[^\w]/g, '').toUpperCase()}(_|$)`).test(k));
  return testcases.map(tc => {
    const steps = (tc.steps || []).map((st, i) => {
      const text = String(st);
      const kind = classifyStep(text);
      const marker = /\[MUTATION(?::([a-z_]+))?\]/i.exec(text);
      const hit = POLICY ? POLICY.classify(text.replace(/\[MUTATION[^\]]*\]/gi, '')) : null;
      const mutation = marker ? (marker[1] || 'create') : (hit && !NAV_PREFIX_RE.test(text.trim()) ? hit.category : null);
      const warn = [];
      if (!kind && /^(data|terdapat|ada|tersedia|sudah\s+ada)\b/i.test(text.trim())) warn.push('pernyataan precondition data — pindahkan ke bagian Precondition atau ubah jadi aksi (mis. Pada input "X", masukkan "Y")');
      else if (!kind) warn.push('pola tidak dikenali runner CLI');
      if (kind === 'click_unquoted') warn.push('label tanpa tanda kutip — disarankan Klik tombol "Label"');
      if (kind === 'checkbox' && !/(pertama|semua|select\s*all|baris|data)/i.test(text)) warn.push('checkbox tanpa target jelas (baris/semua)');
      return { n: i + 1, text: text.slice(0, 140), kind, mutation, warn };
    });
    const lines = String(tc.expected || '').split('\n').map(l => l.replace(/^\s*(?:[-*]|\d+[.)])\s*/, '').trim()).filter(Boolean);
    const expected = lines.map(l => ({ line: l.slice(0, 140), kind: classifyExpected(l) }));
    const unrecognized = steps.filter(s => !s.kind);
    const muts = steps.filter(s => s.mutation);
    const uiExp = expected.filter(e => e.kind !== 'non_ui');
    let forecast = 'RUNNABLE';
    if (!hasAccount(tc.role)) forecast = `BLOCKED (akun role ${tc.role} belum ada di profil)`;
    else if (unrecognized.length) forecast = 'BLOCKED';
    else if (muts.length) forecast = 'PARTIAL (mutasi; safe mode berhenti sebelum aksi)';
    else if (!uiExp.length || uiExp.every(e => e.kind === 'unverifiable')) forecast = 'PARTIAL (expected tak teramati)';
    else if (uiExp.some(e => e.kind === 'unverifiable')) forecast = 'LOW CONFIDENCE bila lolos';
    return { id: tc.id, title: tc.title, role: tc.role || null, forecast, steps, expected };
  });
}

function printLint(lint) {
  console.log(`\n\x1b[34m=== PREFLIGHT TESTCASE (tanpa browser) ===\x1b[0m`);
  for (const t of lint) {
    const col = /^RUNNABLE/.test(t.forecast) ? '\x1b[32m' : /^BLOCKED/.test(t.forecast) ? '\x1b[31m' : '\x1b[33m';
    console.log(`${col}${t.id}\x1b[0m [${t.role || '-'}] -> ${t.forecast}`);
    for (const s of t.steps) {
      if (!s.kind || s.mutation || s.warn.length) console.log(`   langkah ${s.n}: ${s.kind || 'TIDAK DIKENALI'}${s.mutation ? ` [MUTASI:${s.mutation}]` : ''}${s.warn.length ? ` — ${s.warn.join('; ')}` : ''} | "${s.text.slice(0, 70)}"`);
    }
    for (const e of t.expected) if (e.kind === 'unverifiable') console.log(`   expected tak terverifikasi otomatis: "${e.line.slice(0, 80)}" (tulis teks teramati dalam kutip / kolom "C" … "V")`);
  }
  const by = lint.reduce((a, t) => { const k = t.forecast.split(' ')[0]; a[k] = (a[k] || 0) + 1; return a; }, {});
  console.log(`Ringkasan preflight: ${Object.entries(by).map(([k, v]) => `${k} ${v}`).join(', ')}\n`);
}

// 4. Smart Locator Resolvers
async function findInput(page, term) {
  const cleanTerm = term.replace(/["']/g, '').trim();
  const generic = /^(pencarian|cari|search|kata kunci)$/i.test(cleanTerm);
  const q = cleanTerm.replace(/(["\\])/g, '\\$1');
  const selectors = [
    ...(/^[A-Za-z][\w-]*$/.test(cleanTerm) ? [`#${cleanTerm}`] : []),
    `input[name="${q}"]`,
    `input[placeholder*="${q}" i]`,
    `textarea[placeholder*="${q}" i]`,
    `input[aria-label*="${q}" i]`,
    `label:has-text("${q}") ~ input`,
    `label:has-text("${q}") input`,
  ];
  // Selector pencarian generik HANYA untuk petunjuk generik. Field spesifik (placeholder yang disebut di TC)
  // yang tidak ada = halaman/field salah -> gagal, bukan mengisi kotak cari lain di halaman yang salah.
  if (generic) selectors.push('input[placeholder*="cari" i]', 'input[placeholder*="search" i]', 'input[type="search"]:visible');
  for (const s of selectors) {
    try {
      const loc = page.locator(s).first();
      if (await loc.count() > 0 && await loc.isVisible()) return loc;
    } catch (e) { /* selector tidak valid untuk teks ini -> coba berikutnya */ }
  }
  if (generic) {
    const fb = page.locator('input[type="search"]:visible, input[type="text"]:visible').first();
    if (await fb.count() > 0) return fb;
  }
  return null;
}

async function findButtonOrClickable(page, term, { exactOnly = false } = {}) {
  const cleanTerm = term.replace(/["']/g, '').trim();
  // Nama persis lebih dulu: "Aktifkan" tidak boleh mengenai "Nonaktifkan".
  for (const r of ['button', 'menuitem', 'link', 'option', 'tab']) {
    const l = page.getByRole(r, { name: cleanTerm, exact: true });
    const n = Math.min(await l.count().catch(() => 0), 10);
    for (let i = 0; i < n; i++) if (await l.nth(i).isVisible().catch(() => false)) return l.nth(i);
  }
  const ex = page.getByText(cleanTerm, { exact: true });
  const ne = Math.min(await ex.count().catch(() => 0), 10);
  for (let i = 0; i < ne; i++) {
    const el = ex.nth(i);
    if (!(await el.isVisible().catch(() => false))) continue;
    const ok = await el.evaluate(e => !e.closest('table, [role="table"], [role="grid"]') || !!e.closest('button, a, [role="button"], [role="menuitem"]')).catch(() => false);
    if (ok) return el;
  }
  if (exactOnly) return null;
  const selectors = [
    `button:has-text("${cleanTerm}")`,
    `[role="button"]:has-text("${cleanTerm}")`,
    `a:has-text("${cleanTerm}")`,
    `span[role="link"]:has-text("${cleanTerm}")`,
    `input[type="submit"][value*="${cleanTerm}" i]`,
    `[data-slot*="button"]:has-text("${cleanTerm}")`
  ];
  for (const s of selectors) {
    const loc = page.locator(s).first();
    if (await loc.count() > 0 && await loc.isVisible()) return loc;
  }
  return null;
}

/** Item menu/tab: nama persis (role) lebih dulu, lalu elemen TERKECIL terlihat yang memuat teks (bukan <li> induk). */
async function findMenuItem(page, item) {
  for (const r of ['menuitem', 'link', 'button', 'tab', 'treeitem']) {
    const l = page.getByRole(r, { name: item, exact: true });
    const n = Math.min(await l.count().catch(() => 0), 10);
    for (let i = 0; i < n; i++) if (await l.nth(i).isVisible().catch(() => false)) return l.nth(i);
  }
  const l = page.locator('a, button, [role="menuitem"], [role="link"], [role="treeitem"], [role="tab"], li, span, div').filter({ hasText: item });
  const n = Math.min(await l.count().catch(() => 0), 80); let best = null; let bestLen = Infinity;
  for (let i = 0; i < n; i++) {
    const el = l.nth(i);
    if (!(await el.isVisible().catch(() => false))) continue;
    const t = ((await el.innerText().catch(() => '')) || '').trim();
    if (t.length < bestLen) { best = el; bestLen = t.length; }
  }
  return best;
}

/** Tunggu jaringan & indikator loading (spinner/skeleton/aria-busy) selesai — maks ~10 dtk. */
async function waitForUiIdle(page) {
  await page.waitForTimeout(500);
  await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
  const busy = page.locator('[aria-busy="true"]:visible, .spinner:visible, .loading:visible, [class*="skeleton"]:visible, [class*="spinner"]:visible, .ant-spin-spinning:visible, #nprogress .bar:visible, [class*="loader" i]:visible');
  for (let i = 0; i < 20; i++) { if ((await busy.count().catch(() => 0)) === 0) break; await page.waitForTimeout(500); }
  await page.waitForTimeout(300);
}

/** Ringkasan halaman: path, judul utama (h1), dan isi baris tabel — untuk mendeteksi perpindahan halaman / refresh data. */
async function pageState(page) {
  return page.evaluate(() => {
    const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const h = [...document.querySelectorAll('main h1, h1, [role="heading"][aria-level="1"]')].find(vis);
    const rows = [...document.querySelectorAll('tbody tr, [role="row"]')].filter(r => vis(r) && !r.querySelector('th, [role="columnheader"]'));
    return {
      path: location.pathname + location.hash,
      heading: h ? h.innerText.replace(/\s+/g, ' ').trim().slice(0, 120) : '',
      rows: rows.length,
      sig: rows.slice(0, 25).map(r => r.innerText.replace(/\s+/g, ' ').trim().slice(0, 200)).join('\n'),
    };
  }).catch(() => ({ path: '', heading: '', rows: 0, sig: '' }));
}

/** Tunggu halaman benar-benar berpindah (path atau judul h1 berubah) lalu stabil. false bila tetap di halaman awal. */
async function waitForPageChange(page, before, timeoutMs = 8000) {
  const t0 = Date.now();
  let moved = false;
  while (Date.now() - t0 < timeoutMs) {
    await page.waitForTimeout(250);
    const s = await pageState(page);
    if (s.path !== before.path || (s.heading && s.heading !== before.heading)) { moved = true; break; }
  }
  if (!moved) return false;
  await waitForUiIdle(page);
  // SPA bisa dialihkan balik (mis. redirect default setelah login): cek ulang setelah idle.
  const fin = await pageState(page);
  return fin.path !== before.path || (!!fin.heading && fin.heading !== before.heading);
}

/**
 * Setelah aksi yang memicu fetch (pilih filter / ketik pencarian): tunggu isi tabel BERUBAH (debounce + request),
 * lalu idle & stabil. Mengembalikan true bila tabel berubah, false bila tetap sama dalam batas waktu.
 */
async function waitForDataRefresh(page, before, timeoutMs = 8000) {
  // Halaman tanpa tabel (mis. form): tidak ada data untuk ditunggu -> cukup idle. null = tidak berlaku.
  if (!before.rows && (await page.locator('table:visible, [role="table"]:visible, [role="grid"]:visible').count().catch(() => 0)) === 0) {
    await waitForUiIdle(page); return null;
  }
  const t0 = Date.now();
  let changed = false;
  while (Date.now() - t0 < timeoutMs) {
    await page.waitForTimeout(300);
    const s = await pageState(page);
    if (s.sig !== before.sig || s.rows !== before.rows || s.path !== before.path) { changed = true; break; }
  }
  await waitForUiIdle(page);
  // Stabil = dua pembacaan berturut sama dan bukan baris kosong/skeleton.
  let prev = await pageState(page);
  for (let i = 0; i < 15; i++) {
    await page.waitForTimeout(400);
    const cur = await pageState(page);
    const skeleton = cur.rows > 0 && cur.sig.replace(/\s/g, '') === '';
    if (cur.sig === prev.sig && cur.rows === prev.rows && !skeleton) break;
    prev = cur;
  }
  return changed;
}

/** Opsi dropdown: hanya di popup/listbox, BUKAN di sidebar/nav. Persis lebih dulu, lalu kecocokan sebagian (dicatat). */
async function findOption(page, optName) {
  const exact = page.getByRole('option', { name: optName, exact: true });
  const ne = Math.min(await exact.count().catch(() => 0), 10);
  for (let i = 0; i < ne; i++) if (await exact.nth(i).isVisible().catch(() => false)) return { loc: exact.nth(i), text: optName, partial: false };
  const cands = page.locator('[role="option"], [role="menuitemcheckbox"], [role="menuitemradio"], [role="listbox"] li, .ant-select-item-option, label, li, span, div').filter({ hasText: optName });
  const n = Math.min(await cands.count().catch(() => 0), 120);
  let best = null; let bestLen = Infinity; let bestText = '';
  for (let i = 0; i < n; i++) {
    const el = cands.nth(i);
    if (!(await el.isVisible().catch(() => false))) continue;
    const inNav = await el.evaluate(e => !!e.closest('nav, aside, header, [role="navigation"], table, [role="table"], [role="grid"]')).catch(() => true);
    if (inNav) continue;
    const t = ((await el.innerText().catch(() => '')) || '').replace(/\s+/g, ' ').trim();
    if (!t) continue;
    const score = t.toLowerCase() === optName.toLowerCase() ? -1 : t.length;
    if (score < bestLen) { best = el; bestLen = score; bestText = t; }
  }
  // Pegang node-nya (bukan indeks nth) agar klik tidak meleset ke elemen lain bila daftar opsi dirender ulang.
  const handle = best ? await best.elementHandle().catch(() => null) : null;
  return best ? { loc: handle || best, text: bestText, partial: bestText.toLowerCase() !== optName.toLowerCase() } : null;
}

const BUSY_CSS = '[aria-busy="true"], .spinner, .loading, [class*="skeleton"], [class*="spinner"], .ant-spin-spinning, #nprogress, [class*="loader" i], [role="progressbar"]';
/** Pasang pengamat: catat bila indikator loading MUNCUL setelah titik ini (untuk Expected "indikator loading ..."). */
async function armLoadingProbe(page) {
  await page.evaluate((css) => {
    try { if (window.__qaProbe) window.__qaProbe.disconnect(); } catch (e) { /* abaikan */ }
    window.__qaLoadSeen = false;
    const hit = n => n && n.nodeType === 1 && (n.matches(css) || !!n.querySelector(css));
    window.__qaProbe = new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === 'attributes' && hit(m.target)) { window.__qaLoadSeen = true; return; }
        for (const n of m.addedNodes || []) if (hit(n)) { window.__qaLoadSeen = true; return; }
      }
    });
    window.__qaProbe.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'aria-busy'] });
  }, BUSY_CSS).catch(() => {});
}
async function readLoadingProbe(page) {
  return page.evaluate(() => { const v = !!window.__qaLoadSeen; try { window.__qaProbe && window.__qaProbe.disconnect(); } catch (e) { /* abaikan */ } return v; }).catch(() => false);
}

/** Status terpilih sebuah opsi di popup: true/false, atau null bila tidak bisa dipastikan (popup tertutup / tanpa penanda). */
async function optionSelectedState(page, optName) {
  return page.evaluate((name) => {
    const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const n = norm(name);
    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const boxSel = 'input[type="checkbox"], input[type="radio"], [role="checkbox"], [role="radio"]';
    const textEls = [...document.querySelectorAll('body *')].filter(el => vis(el) && !el.closest('nav, aside, table, [role="table"], [role="grid"]')
      && norm(el.innerText).includes(n) && norm(el.innerText).length <= n.length + 40);
    textEls.sort((a, b) => norm(a.innerText).length - norm(b.innerText).length);
    for (const t of textEls.slice(0, 5)) {
      let row = t;
      for (let i = 0; i < 5 && row; i++, row = row.parentElement) {
        const own = row.getAttribute && (row.getAttribute('aria-selected') ?? row.getAttribute('aria-checked'));
        if (own != null) return own === 'true';
        const boxes = row.querySelectorAll ? row.querySelectorAll(boxSel) : [];
        if (boxes.length === 1) { const b = boxes[0]; return !!(b.checked || b.getAttribute('aria-checked') === 'true' || b.getAttribute('data-state') === 'checked'); }
        if (boxes.length > 1) break;
      }
    }
    return null;
  }, optName).catch(() => null);
}
/** Klik checkbox/radio di baris opsi (dipakai bila klik teks opsi tidak membuatnya terpilih). */
async function clickOptionBox(page, optName) {
  const ok = await page.evaluate((name) => {
    const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const n = norm(name);
    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    document.querySelectorAll('[data-qa-optbox]').forEach(e => e.removeAttribute('data-qa-optbox'));
    const textEls = [...document.querySelectorAll('body *')].filter(el => vis(el) && !el.closest('nav, aside, table, [role="table"], [role="grid"]')
      && norm(el.innerText).includes(n) && norm(el.innerText).length <= n.length + 40);
    textEls.sort((a, b) => norm(a.innerText).length - norm(b.innerText).length);
    for (const t of textEls.slice(0, 5)) {
      let row = t;
      for (let i = 0; i < 5 && row; i++, row = row.parentElement) {
        const boxes = row.querySelectorAll ? row.querySelectorAll('input[type="checkbox"], input[type="radio"], [role="checkbox"], [role="radio"]') : [];
        if (boxes.length === 1) { boxes[0].setAttribute('data-qa-optbox', '1'); return true; }
        if (boxes.length > 1) break;
      }
    }
    return false;
  }, optName).catch(() => false);
  if (!ok) return false;
  await page.locator('[data-qa-optbox="1"]').first().click({ timeout: 3000, force: true }).catch(() => {});
  await page.evaluate(() => document.querySelectorAll('[data-qa-optbox]').forEach(e => e.removeAttribute('data-qa-optbox'))).catch(() => {});
  return true;
}

/** Daftar teks opsi yang sedang terlihat (untuk catatan "opsi tidak ditemukan"). */
async function visibleOptionTexts(page) {
  const t = await page.locator('[role="option"]:visible, [role="menuitemcheckbox"]:visible, [role="menuitemradio"]:visible, .ant-select-item-option:visible').allInnerTexts().catch(() => []);
  if (t.length) return t.map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean).slice(0, 20);
  // Dropdown custom tanpa role: label checkbox/radio yang terlihat di luar tabel & sidebar
  return page.evaluate(() => {
    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    return [...document.querySelectorAll('input[type="checkbox"], input[type="radio"], [role="checkbox"], [role="radio"]')]
      .filter(i => !i.closest('nav, aside, table, [role="table"], [role="grid"]'))
      .map(i => (i.closest('label, li, [role="option"]') || i.parentElement))
      .filter(el => el && vis(el)).map(el => el.innerText.replace(/\s+/g, ' ').trim()).filter(Boolean).slice(0, 20);
  }).catch(() => []);
}

/** Teks sel per kolom tabel (header = nama kolom). null bila kolom tidak ditemukan. */
async function columnCells(page, colName) {
  return page.evaluate((name) => {
    const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const vis = el => { const r = el.getBoundingClientRect(); const st = getComputedStyle(el); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'; };
    const heads = [...document.querySelectorAll('th, [role="columnheader"]')].filter(vis);
    const h = heads.find(x => norm(x.innerText) === norm(name)) || heads.find(x => norm(x.innerText).includes(norm(name)));
    if (!h) return null;
    const idx = [...h.parentElement.children].indexOf(h);
    const table = h.closest('table, [role="table"], [role="grid"]');
    if (!table) return null;
    const rows = [...table.querySelectorAll('tbody tr, [role="row"]')].filter(r => vis(r) && !r.querySelector('th, [role="columnheader"]'));
    return rows.map(r => (r.children[idx] ? r.children[idx].innerText : '').trim());
  }, colName).catch(() => null);
}

// 4b. Session Management & Role Authentication Helpers (Agnostic Logout & Login)
/**
 * Bersihkan state browser QA: cookies (semua domain, termasuk SSO), cache HTTP, dan storage origin target
 * (localStorage, sessionStorage, IndexedDB, service worker, cache storage). Profil Chrome QA persisten di disk,
 * jadi menutup browser saja TIDAK menghapus sesi login — pembersihan ini yang menjamin run mulai dari nol.
 */
async function clearBrowserState(context, page, targetBaseUrl) {
  const done = [];
  try {
    const cdp = await context.newCDPSession(page);
    if (await cdp.send('Network.clearBrowserCookies').then(() => true).catch(() => false)) done.push('cookies');
    if (await cdp.send('Network.clearBrowserCache').then(() => true).catch(() => false)) done.push('cache');
    if (targetBaseUrl) {
      const origin = new URL(targetBaseUrl).origin;
      if (await cdp.send('Storage.clearDataForOrigin', { origin, storageTypes: 'all' }).then(() => true).catch(() => false)) done.push('storage origin target');
    }
    await cdp.detach().catch(() => {});
  } catch (e) { /* fallback di bawah */ }
  await context.clearCookies().catch(() => {});
  return done;
}

async function resetSession(page, context, targetBaseUrl) {
  console.log(`\x1b[33m[SESSION RESET] Menghapus cookies, cache, dan storage...\x1b[0m`);
  try {
    await clearBrowserState(context, page, targetBaseUrl);
    await page.evaluate(() => {
      try { localStorage.clear(); } catch (e) {}
      try { sessionStorage.clear(); } catch (e) {}
    });
    console.log(`\x1b[32m✔ Sesi berhasil di-reset bersih (Logged out).\x1b[0m`);
    if (targetBaseUrl) {
      await page.goto(targetBaseUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(2500);
    }
  } catch (err) {
    console.warn(`[WARN] Gagal reset session storage: ${err.message}`);
  }
}

async function performRoleLogin(page, credential, targetBaseUrl) {
  if (!targetBaseUrl || !credential) return;
  const mUser = credential.username && credential.username.length > 4 ? `${credential.username.slice(0, 2)}***${credential.username.slice(-2)}` : '****';
  console.log(`\x1b[34m[AUTH] Memeriksa status login untuk role "${credential.role}" (${mUser})...\x1b[0m`);

  if (!page.url() || page.url().startsWith('chrome://') || page.url().includes('about:blank')) {
    await page.goto(targetBaseUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(2500);
  }

  const isLoginPage = page.url().includes('/login') || 
                      page.url().includes('/signin') || 
                      (await page.locator('input[type="password"]:visible').count()) > 0;

  if (isLoginPage) {
    if (!credential.username || !credential.password) {
      console.warn(`\x1b[33m[AUTH WARN] Kredensial untuk role "${credential.role}" belum lengkap di .env!\x1b[0m`);
      return { ok: false, reason: 'kredensial belum lengkap di file rahasia profil' };
    }

    console.log(`\x1b[33m[AUTH LOGIN] Mengisi form login untuk role "${credential.role}" (${mUser})...\x1b[0m`);
    const emailInput = page.locator('input[type="email"], input[name="email"], input[name="username"], input[name*="user" i], input[placeholder*="email" i], input[placeholder*="username" i], #email, #username').first();
    const passInput = page.locator('input[type="password"], input[name="password"], #password').first();
    const submitBtn = page.locator('button[type="submit"], input[type="submit"], button:has-text("Masuk"), button:has-text("Login"), button:has-text("Sign in")').first();

    if (await emailInput.count() > 0 && await passInput.count() > 0) {
      await emailInput.fill(credential.username);
      await passInput.fill(credential.password);
      if (await submitBtn.count() > 0 && await submitBtn.isVisible()) {
        await submitBtn.click();
        await page.waitForTimeout(4000);
      }
    }

    // Human Handshake Gate jika muncul OTP/CAPTCHA
    // CSS dan text= tidak boleh dicampur dalam satu daftar koma (Playwright melempar error) -> dicek terpisah
    const hasOtp = ((await page.locator('input[name*="otp" i], input[placeholder*="otp" i], input[autocomplete="one-time-code"], iframe[src*="recaptcha"], iframe[src*="challenges.cloudflare"], iframe[src*="hcaptcha"]').count().catch(() => 0)) > 0)
      || ((await page.getByText(/^\s*(verifikasi|kode otp|otp|masukkan kode)\b/i).count().catch(() => 0)) > 0);
    if (hasOtp) {
      console.log(`\n\x1b[35m[HUMAN HANDSHAKE GATE] Terdeteksi OTP / CAPTCHA verifikasi pada browser!\x1b[0m`);
      console.log(`Silakan selesaikan verifikasi langsung di jendela browser Chrome.`);
      console.log(`Script menunggu hingga 30 detik untuk mendeteksi login berhasil...`);
      for (let w = 0; w < 30; w++) {
        await page.waitForTimeout(1000);
        if (!page.url().includes('/login') && (await page.locator('input[type="password"]:visible').count()) === 0) {
          console.log(`\x1b[32m✔ Login berhasil dan dashboard terdeteksi!\x1b[0m\n`);
          break;
        }
      }
    }
    // Verifikasi login: masih di halaman login / field password masih tampil = gagal
    const still = page.url().includes('/login') || page.url().includes('/signin') || (await page.locator('input[type="password"]:visible').count()) > 0;
    if (still) {
      const errText = await page.locator('[role="alert"], .error, .ant-message, .toast, [class*="error"]').first().innerText().catch(() => '');
      return { ok: false, reason: `masih di halaman login setelah submit${errText ? ` (pesan: ${errText.slice(0, 80)})` : ''}` };
    }
    console.log(`\x1b[32m[AUTH] Login berhasil.\x1b[0m`);
    return { ok: true };
  } else {
    // Sesi selalu baru & kosong: tanpa form login berarti aplikasi login otomatis (SSO perangkat / sesi di luar context)
    // -> akun yang aktif TIDAK bisa dipastikan sama dengan kredensial terpilih. Jangan diterima.
    return { ok: false, reason: `form login tidak muncul di sesi baru (halaman ${page.url().replace(/^https?:\/\/[^/]+/, '') || '-'}): akun yang aktif tidak bisa dipastikan sesuai kredensial terpilih` };
  }
}

async function executeUniversalSuite(testcaseMdPath) {
  let resolvedPath = testcaseMdPath;
  if (!fs.existsSync(resolvedPath)) {
    const candidates = [
      path.resolve(process.cwd(), testcaseMdPath),
      // nama fitur saja -> projects/<slug>/features/<fitur>/02-testcases.md (project aktif)
      ...(QA_ENV.activeProfile(PROJECT_ROOT).workDir ? [path.join(QA_ENV.activeProfile(PROJECT_ROOT).workDir, testcaseMdPath, '02-testcases.md'),
        path.join(QA_ENV.activeProfile(PROJECT_ROOT).workDir, testcaseMdPath)] : [])
    ];
    const found = candidates.find(c => fs.existsSync(c));
    if (found) {
      resolvedPath = found;
    } else {
      throw new Error(`File testcase tidak ditemukan: ${testcaseMdPath}`);
    }
  }
  testcaseMdPath = resolvedPath;

  // Pre-flight runtime dependency check
  const depCheck = checkRuntimeDependencies();
  if (!depCheck.ok) {
    console.error(`\n\x1b[31m=== [PRE-FLIGHT DEPENDENCY ERROR] ===\x1b[0m`);
    depCheck.missing.forEach(m => console.error(` ✖ Dependensi belum lengkap: ${m.name} (${m.type}) -> Solusi: jalankan '${m.fix}'`));
    throw new Error(`Dependensi pengujian belum lengkap. Silakan instal dependensi terlebih dahulu.`);
  }

  const env = loadEnv();
  const parsedData = parseMarkdownTestcase(testcaseMdPath);
  let testcases = parsedData.testcases || [];

  if (testcases.length === 0) {
    throw new Error(`Tidak ada test case yang berhasil diekstrak dari: ${testcaseMdPath}`);
  }

  const baseFileName = path.basename(testcaseMdPath, '.md');
  // Guard bersama (ESM) — policy, domain, persetujuan manusia
  const POLICY = await import(path.join(QA_ENV.qaPath(PROJECT_ROOT, 'mcp', 'browser'), 'src', 'policy.js'));
  const { DomainGuard } = await import(path.join(QA_ENV.qaPath(PROJECT_ROOT, 'mcp', 'browser'), 'src', 'guards.js'));
  const { ApprovalBroker } = await import(path.join(QA_ENV.qaPath(PROJECT_ROOT, 'mcp', 'browser'), 'src', 'approval.js'));
  // 1 RUN = 1 ROLE (keputusan user): TC multi-role masuk ke run setiap role-nya; TC role lain = NOT IN SCOPE run ini.
  const roleArg = ((process.argv.find(a => /^--role=/i.test(a)) || '').split('=').slice(1).join('=')).trim().toLowerCase();
  const distinctRoles = [...new Set(testcases.flatMap(t => QA_ENV.rolesOf(t.role)))];
  const RUN_ROLE = roleArg || (distinctRoles.length === 1 ? distinctRoles[0] : null);
  if (!RUN_ROLE && distinctRoles.length > 1) {
    const counts = distinctRoles.map(r => `${r} (${testcases.filter(t => QA_ENV.rolesOf(t.role).includes(r)).length} TC)`).join(', ');
    console.log(`\n\x1b[33m[1 RUN = 1 ROLE] File ini memuat beberapa role: ${counts}.\x1b[0m`);
    console.log('Jalankan satu run per role (TC yang menyebut beberapa role ikut di setiap run role-nya):');
    distinctRoles.forEach(r => console.log(`  node agents/skills/browser-qa-execution/scripts/universal_executor.js ${path.relative(PROJECT_ROOT, testcaseMdPath)} --role=${r} [opsi lain]`));
    console.log('Hasil gabungan per fitur setelah semua run: python3 scripts/qa_feature_summary.py <folder fitur>');
    return { needsDecision: 'role', roles: distinctRoles };
  }
  const ROLE_OUT = [];
  if (RUN_ROLE) {
    const keep = [];
    for (const t of testcases) {
      const rs = QA_ENV.rolesOf(t.role);
      if (!rs.length || rs.includes(RUN_ROLE)) {
        if (!rs.length) t._notes = [`role tidak ditulis di TC — dijalankan sebagai ${RUN_ROLE}`];
        t.role = RUN_ROLE; keep.push(t);
      } else ROLE_OUT.push({ id: t.id, title: t.title, priority: t.priority || null, roles: rs });
    }
    testcases = keep;
    if (!testcases.length) { console.log(`Tidak ada TC untuk role ${RUN_ROLE} di file ini (role tersedia: ${distinctRoles.join(', ') || '-'}).`); return { empty: true }; }
    console.log(`\x1b[32m[1 RUN = 1 ROLE] Run ini: role ${RUN_ROLE} — ${testcases.length} TC; ${ROLE_OUT.length} TC role lain = NOT IN SCOPE run ini.\x1b[0m`);
  }
  // Preflight testcase: prediksi langkah tak dikenali / mutasi / expected tak terverifikasi SEBELUM browser dibuka.
  const LINT = lintTestcases(testcases, POLICY, env);
  if (process.argv.includes('--lint')) {
    printLint(LINT);
    console.log('Mode --lint: tidak ada browser/run yang dijalankan. Perbaiki TC yang BLOCKED/LOW CONFIDENCE, lalu jalankan tanpa --lint.');
    return { lint: LINT };
  }
  const DOMAIN = new DomainGuard(env);
  const BROKER = new ApprovalBroker(env);
  const RUN_TAG = `${(env.QA_DATA_TAG_PREFIX || 'QAAUTO').replace(/[^\w-]/g, '')}-${new Date().toISOString().slice(2, 16).replace(/[-T:]/g, '')}`;
  const approvalLog = [];
  let haltRun = false;
  // Kategori mutasi sebuah langkah (dipakai daftar izin awal & eksekusi -> keduanya selalu sama).
  const mutationCategoryOf = (stepText) => {
    const markerMut = /\[MUTATION(?::([a-z_]+))?\]/i.exec(stepText);
    const hit = POLICY.classify(stepText.replace(/\[MUTATION[^\]]*\]/gi, ''));
    const isNav = NAV_PREFIX_RE.test(stepText.trim());
    let category = markerMut ? (markerMut[1] || (hit && hit.category) || 'create') : (hit && !isNav ? hit.category : null);
    if (category && hit && hit.category === 'session_end' && !markerMut) category = 'session_end';
    return { category, marked: Boolean(markerMut) };
  };
  // IZIN MUTASI SEKALI DI AWAL (keputusan user): mode full -> satu dialog berisi daftar langkah mutasi per TC.
  // Disetujui = langkah di daftar dijalankan tanpa ditanya lagi; ditolak = run berjalan safe (langkah mutasi -> PARTIAL).
  const cliMode0 = ((process.argv.find(a => a.startsWith('--mutation-mode=')) || '').split('=')[1] || '').trim();
  const legacyAllow0 = process.env.ALLOW_MUTATION === 'true' || process.env.ALLOW_DESTRUCTIVE === 'true' || process.argv.includes('--allow-mutation') || process.argv.includes('--allow-destructive');
  let RUN_MODE = POLICY.MODES.includes(cliMode0) ? cliMode0 : legacyAllow0 ? 'full' : 'safe';
  const CONSENT = new Set();
  const consentList = [];
  for (const tc of testcases) {
    if (QA_ENV.notReadyReason(tc)) continue;
    (tc.steps || []).forEach((st, i) => { const m = mutationCategoryOf(String(st)); if (m.category && m.category !== 'session_end') consentList.push({ id: tc.id, i, category: m.category, text: String(st).replace(/\s*\[MUTATION[^\]]*\]/gi, '').slice(0, 110) }); });
  }
  if (['full', 'full_external'].includes(RUN_MODE) && consentList.length) {
    const short = consentList.slice(0, 14).map(m => `• ${m.id} langkah ${m.i + 1} [${m.category}] ${m.text}`);
    if (consentList.length > 14) short.push(`… (+${consentList.length - 14} langkah lagi)`);
    const dec = await BROKER.request({ kind: 'plan', title: `Izin mutasi run — role ${RUN_ROLE || '-'}`, options: ['approve', 'reject'],
      lines: [`Run ini (role ${RUN_ROLE || '-'}, mode ${RUN_MODE}) akan menjalankan ${consentList.length} langkah yang mengubah data di staging:`, ...short,
        'Data yang disentuh hanya yang tertulis di langkah skenario. Finansial & kirim/broadcast tetap diblokir runner CLI.',
        'Setujui = semua langkah di daftar dijalankan tanpa ditanya lagi. Tolak = run tetap berjalan tanpa mutasi (langkah mutasi -> PARTIAL).'] });
    approvalLog.push({ scope: 'run', items: consentList.length, decision: dec.decision, channel: dec.channel, at: dec.at, reason: dec.reason });
    if (dec.approved) { consentList.forEach(m => CONSENT.add(`${m.id}#${m.i}`)); console.log(`\x1b[32m[IZIN MUTASI] ${consentList.length} langkah mutasi disetujui di awal via ${dec.channel}.\x1b[0m`); }
    else { console.log(`\x1b[33m[IZIN MUTASI] Tidak disetujui (${dec.reason || dec.decision}) — run berjalan SAFE.\x1b[0m`); RUN_MODE = 'safe'; }
  }
  const TAGVARS = {}; // TAG run lain untuk TC yang bergantung (Depends on): {{TAG:<ID>}}
  let RUN_ACCOUNT = null;
  const maskUser = u => (u && u.length > 4 ? `${u.slice(0, 2)}***${u.slice(-2)}` : '****');
  const hostMask = u => { try { const h = new URL(u).hostname; return h.length > 6 ? `${h.slice(0, 4)}***` : '***'; } catch { return '***'; } };

  const { runId, runDir, timestamp } = createRunDir(QA_ENV.featureFromPath(PROJECT_ROOT, testcaseMdPath) || baseFileName, testcaseMdPath);

  console.log(`\n\x1b[32m=== MEMULAI UNIVERSAL QA TEST EXECUTION ===\x1b[0m`);
  console.log(`Source File : ${testcaseMdPath}`);
  console.log(`Total Cases : ${testcases.length}`);
  console.log(`Run ID      : ${runId}`);
  console.log(`Evidence Dir: ${runDir}\n`);
  try { fs.writeFileSync(path.join(runDir, 'preflight.json'), JSON.stringify(LINT, null, 2)); } catch (e) { /* abaikan */ }
  printLint(LINT);

  // Gate 2: Target URL Resolution (Agnostic Environment Discovery)
  console.log(`\x1b[34m=== GATE 2: TARGET URL & ENVIRONMENT RESOLUTION ===\x1b[0m`);
  const targetUrlArg = process.argv.find(a => a.startsWith('--target-url='));
  const urlVarArg = process.argv.find(a => a.startsWith('--url-var='));
  const tabIndexArg = process.argv.find(a => a.startsWith('--tab-index='));
  const tabUrlArg = process.argv.find(a => a.startsWith('--tab-url='));
  const isNewTab = process.argv.includes('--new-tab');

  let targetBaseUrl = '';
  if (targetUrlArg) {
    targetBaseUrl = targetUrlArg.split('=').slice(1).join('=').trim();
    console.log(`[GATE 2 URL] Menggunakan URL dari flag --target-url (host ${hostMask(targetBaseUrl)})`);
  } else if (urlVarArg) {
    const varName = urlVarArg.split('=')[1].trim();
    targetBaseUrl = env[varName] || '';
    if (!targetBaseUrl) {
      console.warn(`\x1b[33m[GATE 2 WARN] Variabel "${varName}" tidak ditemukan di file .env.\x1b[0m`);
    } else {
      console.log(`[GATE 2 URL] Menggunakan variabel URL [${varName}] (host ${hostMask(targetBaseUrl)})`);
    }
  } else if (process.env.TARGET_URL) {
    targetBaseUrl = process.env.TARGET_URL.trim();
    console.log(`[GATE 2 URL] Menggunakan TARGET_URL dari process.env (host ${hostMask(targetBaseUrl)})`);
  } else {
    // Auto-discovery scanner on .env
    const urlCandidates = discoverUrlVariables(env);
    if (urlCandidates.length === 1) {
      targetBaseUrl = urlCandidates[0].value;
      console.log(`[GATE 2 AUTO-DETECT] Variabel URL tunggal: ${urlCandidates[0].key} (host ${hostMask(targetBaseUrl)})`);
    } else if (urlCandidates.length > 1) {
      console.log(`\x1b[33m[GATE 2 DISCOVERY] Ditemukan ${urlCandidates.length} kandidat variabel URL di .env:\x1b[0m`);
      urlCandidates.forEach((c, i) => console.log(`   ${i + 1}. ${c.key} (host ${hostMask(c.value)})`));
      throw new Error(`[GATE 2] ${urlCandidates.length} kandidat variabel URL — tanyakan user lalu ulangi dengan --url-var=<KEY> (${urlCandidates.map(c => c.key).join(', ')}).`);
    } else {
      console.warn(`\x1b[33m[GATE 2 WARNING] Tidak ditemukan variabel URL (URL/HOST/DOMAIN) di .env. Browser akan mengandalkan sesi tab aktif.\x1b[0m\n`);
    }
  }

  if (targetBaseUrl) {
    const dg = DOMAIN.check(targetBaseUrl);
    if (!dg.ok) throw new Error(`[GATE 2 DOMAIN GUARD] Target URL ditolak: ${dg.reason}`);
  }

  // Gate 3: Credential Verification & Disambiguation Check
  console.log(`\x1b[34m=== GATE 3: CREDENTIAL VERIFICATION & DISAMBIGUATION ===\x1b[0m`);
  const requiredRoles = new Set();
  testcases.forEach(tc => {
    if (tc.role) {
      tc.role.split(/[\/,]/).forEach(r => {
        const clean = r.trim().toUpperCase();
        if (clean) requiredRoles.add(clean);
      });
    }
  });

  if (requiredRoles.size === 0) {
    console.log(`[GATE 3] Testcase tidak membatasi role spesifik (Default Role Execution).\n`);
  } else {
    console.log(`Role Skenario: ${Array.from(requiredRoles).join(', ')}`);
    for (const r of requiredRoles) {
      const check = validateCredentialsForRole(env, r);
      if (check.status === 'MISSING') {
        console.log(`\x1b[33m[GATE 3 MISSING] ${check.message}\x1b[0m`);
      } else if (check.status === 'AMBIGUOUS') {
        console.log(`\x1b[33m[GATE 3 DISAMBIGUATION] Role "${r}" ambigu: terdapat ${check.candidates.length} kredensial di .env (${check.candidates.map(c => c.key).join(', ')}).\x1b[0m`);
      } else {
        console.log(`\x1b[32m[GATE 3 OK] Role "${r}" -> ${check.credential.key} (${maskUser(check.credential.username)})\x1b[0m`);
      }
    }
    console.log('');
  }

  let browser;
  const runContexts = [];        // context terisolasi milik run ini (ditutup di akhir)
  let launchedByRunner = false;   // Chrome QA diluncurkan oleh runner ini
  const results = [];
  const evidenceFiles = [];
  let haltReason = 'run dihentikan user di dialog persetujuan';
  try {
    // 1. Periksa apakah browser sudah terbuka sebelumnya
    const isAlreadyOpen = await checkCDPAlive();
    let openTabsBefore = [];
    if (isAlreadyOpen) {
      openTabsBefore = await getOpenBrowserTabs();
      console.log(`\x1b[32m[BROWSER STATE] Browser Google Chrome QA sudah terbuka dengan ${openTabsBefore.length} tab terdeteksi.\x1b[0m`);
      openTabsBefore.forEach((tab, i) => {
        console.log(`   - Tab [${i}]: ${DOMAIN.check(tab.url).ok ? 'staging' : 'lain'} ${String(tab.url).replace(/^https?:\/\/[^/]+/, '').slice(0, 60)}`);
      });
    } else {
      // Browser belum terbuka: luncurkan Chrome otomatis dengan target URL (jika ada)
      await ensureBrowserOpen(null); // tab awal kosong; sesi uji selalu di context terisolasi
      launchedByRunner = true;
    }

    // 2. Hubungkan client Playwright melalui CDP (port 9222)
    const res = await fetch(`${CDP_URL}/json`).catch(() => null);
    if (res && res.ok) {
      const targets = await res.json();
      const hasPage = targets.some(t => t.type === 'page');
      if (!hasPage) {
        await fetch(`${CDP_URL}/json/new`, { method: 'PUT' }).catch(() => {});
      }
    }
    browser = await chromium.connectOverCDP(CDP_URL);

    // ISOLASI SESI: runner TIDAK memakai tab/sesi yang sudah ada di Chrome QA (bisa milik aplikasi/run lain).
    // Setiap akun (role) mendapat browser context baru yang terisolasi — cookie, storage, dan cache terpisah,
    // selalu kosong di awal (mirip jendela incognito) — dan ditutup setelah batch role selesai.
    if (tabIndexArg || tabUrlArg || isNewTab) console.log(`\x1b[33m[TAB] --tab-index/--tab-url/--new-tab diabaikan: runner selalu memakai tab sendiri di sesi terisolasi.\x1b[0m`);
    const openIsolatedSession = async (label) => {
      const ctx = await browser.newContext({ viewport: null });
      runContexts.push(ctx);
      const p = await ctx.newPage();
      console.log(`\x1b[34m[SESSION] Sesi terisolasi baru untuk ${label} (tanpa cookie/login/cache sebelumnya).\x1b[0m`);
      return { ctx, page: p };
    };
    let context = null;
    let page = null;

    // Cek target bisa diakses (sekali, di sesi terisolasi sementara). Tidak bisa diakses -> semua TC BLOCKED (environment).
    let targetUnreachable = null;
    if (targetBaseUrl) {
      const probe = await openIsolatedSession('cek target');
      console.log(`\x1b[34m[NAVIGATE] Cek akses URL target (host ${hostMask(targetBaseUrl)})\x1b[0m`);
      let navErr = null;
      await probe.page.goto(targetBaseUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(e => { navErr = e; });
      if (/^chrome-error:\/\//.test(probe.page.url()) || (navErr && /net::ERR_|ERR_NAME|ERR_CONNECTION/.test(String(navErr.message)))) {
        await probe.page.screenshot({ path: path.join(runDir, 'TARGET_unreachable.png') }).catch(() => {});
        evidenceFiles.push({ filename: 'TARGET_unreachable.png', scenario: 'ENV', timestamp: new Date().toLocaleTimeString() });
        targetUnreachable = `Target URL tidak bisa diakses (host ${hostMask(targetBaseUrl)}${navErr ? `, ${String(navErr.message).match(/net::[A-Z_]+/) || 'error'}` : ''}). Cek VPN/jaringan/status staging lalu jalankan ulang.`;
        console.log(`\x1b[31m[NAVIGATE] ${targetUnreachable}\x1b[0m`);
      }
      await probe.ctx.close().catch(() => {});
      runContexts.splice(runContexts.indexOf(probe.ctx), 1);
    }

    // ==========================================
    // ROLE BATCHING: Kelompokkan Skenario Berdasarkan Role
    // Mencegah login berulang-ulang di tiap baris testcase
    // ==========================================
    const batchesByRole = {};
    testcases.forEach(tc => {
      const rName = (tc.role || '').trim();
      const normR = rName ? rName.toUpperCase() : 'ROLE_NOT_SPECIFIED';
      if (!batchesByRole[normR]) {
        batchesByRole[normR] = {
          roleDisplay: rName || 'Role Belum Ditentukan',
          normalizedRole: normR,
          cases: []
        };
      }
      batchesByRole[normR].cases.push(tc);
    });

    console.log(`\x1b[32m[ROLE BATCHING] Ditemukan ${Object.keys(batchesByRole).length} kelompok role pengujian:\x1b[0m`);
    Object.keys(batchesByRole).forEach(k => {
      console.log(`   - Role "${batchesByRole[k].roleDisplay}": ${batchesByRole[k].cases.length} skenario`);
    });
    console.log('');

    const partialContextList = [];
    const groupedRolesForReport = {};
    if (ROLE_OUT.length) {
      groupedRolesForReport['role lain (run terpisah)'] = ROLE_OUT.map(t => ({ id: t.id, title: t.title, priority: t.priority, action: t.title, status: 'NOT IN SCOPE',
        notes: `Run ini untuk role ${RUN_ROLE}; TC ini untuk role ${t.roles.join(', ')} — jalankan di run role tersebut (--role=${t.roles[0]}).` }));
      results.push(...groupedRolesForReport['role lain (run terpisah)']);
    }

    const skipRolesArg = process.argv.find(a => a.startsWith('--skip-roles='));
    const skippedRoles = skipRolesArg ? skipRolesArg.split('=')[1].split(',').map(r => r.trim().toUpperCase()) : [];

    let currentActiveRole = null;

    for (const [normRole, batch] of Object.entries(batchesByRole)) {
      console.log(`\n\x1b[35m══════════════════════════════════════════════════\x1b[0m`);
      console.log(`\x1b[35m=== BATCH ROLE: ${batch.roleDisplay.toUpperCase()} (${batch.cases.length} SKENARIO) ===\x1b[0m`);
      console.log(`\x1b[35m══════════════════════════════════════════════════\x1b[0m\n`);

      groupedRolesForReport[batch.roleDisplay.toLowerCase()] = [];

      // TC yang tidak dijalankan = BLOCKED (bukan FAILED): target tidak bisa diakses / run dihentikan.
      if (targetUnreachable || haltRun) {
        const why = targetUnreachable || `Tidak dijalankan: ${haltReason}.`;
        for (const tc of batch.cases) {
          const it = { id: tc.id, title: tc.title, action: tc.title, status: 'BLOCKED', priority: tc.priority || null, failure_category: 'environment', notes: why };
          results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it);
        }
        console.log(`   [33m[BLOCKED BATCH] ${why}[0m
`);
        continue;
      }

      // 1. Periksa apakah role di-skip via parameter --skip-roles
      if (skippedRoles.some(sr => normRole.includes(sr))) {
        console.log(`   \x1b[33m[SKIPPED BATCH] Seluruh skenario untuk role "${batch.roleDisplay}" dilewati sesuai parameter (--skip-roles)\x1b[0m\n`);
        for (const tc of batch.cases) {
          const skipItem = {
            id: tc.id,
            title: tc.title,
            action: tc.title,
            status: 'SKIP WITH REASON', priority: tc.priority || null,
            notes: `Kredensial untuk role "${batch.roleDisplay}" dilewati sesuai parameter pengujian.`
          };
          results.push(skipItem);
          groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(skipItem);
        }
        continue;
      }

      // 2. Validasi kredensial role di .env (Gate 3) dengan Smart Resolver
      let targetLookup = normRole;
      if (normRole === 'ROLE_NOT_SPECIFIED') {
        const cliRoleArg = process.argv.find(a => a.toLowerCase().startsWith('--role=') || a.toLowerCase().startsWith('--default-role='));
        if (cliRoleArg) {
          targetLookup = cliRoleArg.split('=')[1].trim().toUpperCase();
          console.log(`   \x1b[32m[ACTOR RESOLUTION] Menggunakan role dari parameter CLI: ${targetLookup}\x1b[0m`);
        }
      }

      let credCheck = validateCredentialsForRole(env, targetLookup === 'ROLE_NOT_SPECIFIED' ? '' : targetLookup);

      if (credCheck.status === 'ROLE_NOT_SPECIFIED') {
        if (credCheck.availableRoleNames.length === 1) {
          targetLookup = credCheck.availableRoleNames[0];
          credCheck = validateCredentialsForRole(env, targetLookup);
          console.log(`   \x1b[32m[AUTO-SELECT ROLE] Hanya ditemukan 1 role di .env [${targetLookup}], otomatis digunakan untuk skenario tanpa actor.\x1b[0m`);
        } else {
          console.log(`   \x1b[31m[GATE 3 ROLE NOT SPECIFIED] ${credCheck.message}\x1b[0m`);
          console.log(`   \x1b[33m[SKIPPED BATCH] Skenario tanpa actor dilewati. Harap sertakan parameter --role=<NAMA_ROLE> atau definisikan actor di test case.\x1b[0m\n`);
          for (const tc of batch.cases) {
            const skipItem = {
              id: tc.id,
              title: tc.title,
              action: tc.title,
              status: 'SKIP WITH REASON', priority: tc.priority || null, priority: tc.priority || null,
              notes: `Test case tidak mendefinisikan actor dan terdapat >1 role di .env (${credCheck.availableRoleNames.join(', ')}). Gunakan --role=<ROLE>.`
            };
            results.push(skipItem);
            groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(skipItem);
          }
          continue;
        }
      }

      if (credCheck.status === 'MISSING') {
        console.log(`   \x1b[33m[GATE 3 MISSING] ${credCheck.message}\x1b[0m`);
        console.log(`   \x1b[33m[BLOCKED BATCH] Seluruh skenario untuk role "${batch.roleDisplay}" ditandai BLOCKED (akun belum siap).\x1b[0m\n`);
        for (const tc of batch.cases) {
          const skipItem = {
            id: tc.id,
            title: tc.title,
            action: tc.title,
            status: 'BLOCKED', priority: tc.priority || null, failure_category: 'data',
            notes: `Kredensial untuk role "${batch.roleDisplay}" belum ada di file rahasia profil (USER_${targetLookup}_<n>/PASS_${targetLookup}_<n>). Tambahkan akun lalu jalankan ulang.`
          };
          results.push(skipItem);
          groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(skipItem);
        }
        continue;
      }

      let selectedCred = credCheck.credential;
      if (selectedCred) RUN_ACCOUNT = selectedCred.key;
      if (credCheck.status === 'AMBIGUOUS') {
        const credArg = process.argv.find(a => a.toLowerCase().startsWith(`--credential-${targetLookup.toLowerCase()}=`) || a.toLowerCase().startsWith(`--user-${targetLookup.toLowerCase()}=`));
        const ownerArg = (targetLookup === 'OWNER' ? process.argv.find(a => a.startsWith('--owner-key=')) : null);
        const chosenKey = credArg ? credArg.split('=')[1].trim().toUpperCase() : (ownerArg ? ownerArg.split('=')[1].trim().toUpperCase() : null);

        const keyMatches = (c) => {
          const key = String(c.key || '').toUpperCase(); const ident = String(c.identifier || '').toUpperCase();
          return key === chosenKey || key === `USER_${chosenKey}` || ident === chosenKey || `${targetLookup}_${ident}` === chosenKey;
        };
        selectedCred = chosenKey ? credCheck.candidates.find(keyMatches) : null;
        if (chosenKey && !selectedCred) console.log(`   \x1b[33m[GATE 3] --credential-${targetLookup.toLowerCase()}=${chosenKey} tidak cocok dengan kredensial mana pun (${credCheck.candidates.map(c => c.key).join(', ')}).\x1b[0m`);
        if (!selectedCred) {
          const keys = credCheck.candidates.map(c => c.key).join(', ');
          console.log(`   \x1b[33m[GATE 3 AMBIGUOUS] Role ${targetLookup} punya ${credCheck.candidates.length} kredensial (${keys}). Tanyakan user lalu ulangi dengan --credential-${targetLookup.toLowerCase()}=<KEY>.\x1b[0m\n`);
          for (const tc of batch.cases) {
            const it = { id: tc.id, title: tc.title, action: tc.title, status: 'BLOCKED', priority: tc.priority || null, failure_category: 'data', notes: `Kredensial role ${targetLookup} ambigu (${keys}); user belum memilih (--credential-${targetLookup.toLowerCase()}=<KEY>).` };
            results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it);
          }
          continue;
        }
      }

      // 3. Sesi per akun: context baru yang terisolasi -> tidak mungkin memakai login akun/role sebelumnya.
      if (context) { await context.close().catch(() => {}); runContexts.splice(runContexts.indexOf(context), 1); context = null; }
      ({ ctx: context, page } = await openIsolatedSession(`role ${targetLookup} (akun ${selectedCred ? selectedCred.key : '-'})`));
      currentActiveRole = null;

      // 4. Melakukan login satu kali untuk seluruh skenario dalam batch ini
      if (selectedCred && targetBaseUrl) {
        const login = await performRoleLogin(page, selectedCred, targetBaseUrl);
        if (login && login.ok === false) {
          console.log(`   \x1b[31m[AUTH] Login role ${targetLookup} gagal: ${login.reason}\x1b[0m\n`);
          await page.screenshot({ path: path.join(runDir, `LOGIN_${targetLookup}_failed.png`) }).catch(() => {});
          for (const tc of batch.cases) {
            const it = { id: tc.id, title: tc.title, action: tc.title, status: 'BLOCKED', priority: tc.priority || null, failure_category: 'environment', notes: `Login role ${targetLookup} gagal: ${login.reason}` };
            results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it);
          }
          currentActiveRole = null;
          continue;
        }
      }
      currentActiveRole = targetLookup;
      if (selectedCred) RUN_ACCOUNT = selectedCred.key;

      for (let idx = 0; idx < batch.cases.length; idx++) {
       try {
        const tc = batch.cases[idx];
        if (haltRun) {
          const it = { id: tc.id, title: tc.title, priority: tc.priority || null, action: tc.title, status: 'BLOCKED', failure_category: 'environment', notes: `Tidak dijalankan: ${haltReason}.` };
          results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it); continue;
        }
        console.log(`\x1b[36m[ROLE: ${batch.roleDisplay.toUpperCase()}] [RUN ${idx + 1}/${batch.cases.length}] ${tc.id}: ${tc.title}\x1b[0m`);
        // Kriteria masuk: TC belum Ready / menunggu Q-PM -> tidak dijalankan (BLOCKED)
        const notReady = QA_ENV.notReadyReason(tc);
        if (notReady) {
          const it = { id: tc.id, title: tc.title, priority: tc.priority || null, action: tc.title, status: 'BLOCKED', failure_category: 'data', notes: `Tidak dijalankan: ${notReady}.` };
          results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it); console.log(`   \x1b[33mBLOCKED — ${it.notes}\x1b[0m\n`); continue;
        }
        // Ketergantungan antar run (TC dipecah per role): bagian sebelumnya wajib PASSED di run lain; TAG-nya diteruskan ({{TAG:<ID>}}).
        let depMissing = null;
        for (const dep of tc.depends_on || []) {
          const hit = QA_ENV.latestPassed(PROJECT_ROOT, RUN_LOC, dep);
          if (!hit) { depMissing = dep; break; }
          TAGVARS[dep] = hit.run_tag || ''; (tc._notes = tc._notes || []).push(`data dari ${dep} (run ${hit.run_id}, TAG ${hit.run_tag || '-'})`);
        }
        if (depMissing) {
          const it = { id: tc.id, title: tc.title, priority: tc.priority || null, action: tc.title, status: 'BLOCKED', failure_category: 'data', notes: `Tidak dijalankan: bergantung pada ${depMissing} yang belum PASSED di run mana pun — jalankan run role-nya dulu.` };
          results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it); console.log(`   \x1b[33mBLOCKED — ${it.notes}\x1b[0m\n`); continue;
        }

        // Isolasi antar TC: mulai dari halaman awal yang dimuat ulang (filter/state SPA dari TC sebelumnya tidak terbawa)
        if (targetBaseUrl && !process.argv.includes('--no-reset-between-tc')) {
          await page.goto(targetBaseUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
          await waitForUiIdle(page);
        }
        // Dynamic URL navigation per testcase
        const urlRes = resolveTestCaseUrl(tc, targetBaseUrl);
        if (urlRes.isOverride && urlRes.ok && !DOMAIN.check(urlRes.url).ok) {
          const it = { id: tc.id, title: tc.title, priority: tc.priority || null, action: tc.title, status: 'BLOCKED', failure_category: 'environment', notes: `Target URL TC ditolak domain guard: ${DOMAIN.check(urlRes.url).reason}` };
          results.push(it); groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(it); console.log(`   \x1b[33mBLOCKED — ${it.notes}\x1b[0m\n`); continue;
        }
        if (urlRes.isOverride && urlRes.ok) {
          const currentUrl = page.url();
          if (currentUrl !== urlRes.url) {
            console.log(`   \x1b[35m[DYNAMIC URL] Navigasi ke URL spesifik test case: ${urlRes.url}\x1b[0m`);
            await page.goto(urlRes.url, { waitUntil: 'domcontentloaded', timeout: 20000 }).catch(e => console.warn(`   [URL NAV WARN] ${e.message}`));
            await page.waitForTimeout(2000);
          }
        }

    // ---- B0: eksekusi strict — tidak ada langkah/elemen yang dilewati diam-diam ----
    const expectedLines = String(tc.expected || '').split('\n').map(l => l.replace(/^\s*(?:[-*]|\d+[.)])\s*/, '').trim()).filter(Boolean);
    const nonUiLines = expectedLines.filter(l => /^\[(API|DB|LOG|NETWORK|DATABASE)[^\]]*\]/i.test(l));
    const uiLines = expectedLines.filter(l => !nonUiLines.includes(l));
    const nonUiLayers = [...new Set(nonUiLines.map(l => l.match(/^\[([A-Z]+)/i)[1].toUpperCase()))];
    const hasBackendVerification = nonUiLayers.includes('DB') || nonUiLayers.includes('DATABASE') ||
                                   /database|tabel\s+db|\bsql\b/i.test(uiLines.join(' '));

    let scenarioPassed = true;
    let failureNote = '';
    let blockedNote = '';
    let isMutationSkipped = false;
    let mutationSkipReason = '';
    let stopRun = false;
    const capturedInputs = [];
    let lastBefore = null;      // pageState sebelum aksi pemicu fetch terakhir (filter/cari)
    let lastRefresh = null;     // true/false: tabel berubah setelah aksi itu
    let dropdownOpen = false;   // dropdown masih terbuka setelah pilih opsi
    const runnerNotes = [...(tc._notes || [])]; // catatan transparansi runner (kecocokan sebagian, tabel tidak berubah, data dependency, dsb.)
    let loadingSeen = false;    // indikator loading teramati muncul setelah aksi filter/cari
    let lastFilter = null;      // { value, kind: 'option'|'input' } nilai filter/pencarian terakhir
    let selConfirmed = null;    // opsi filter terakhir terverifikasi terpilih (true/false/null)
    const failShot = async (suffix) => {
      const sName = `${tc.id}_${suffix}.png`;
      await page.screenshot({ path: path.join(runDir, sName) }).catch(() => {});
      evidenceFiles.push({ filename: sName, scenario: tc.id, timestamp: new Date().toLocaleTimeString() });
    };
    const fail = async (note, suffix = 'failed_step') => { scenarioPassed = false; failureNote = note; await failShot(suffix); };

    const steps = tc.steps || [];
    for (let sIdx = 0; sIdx < steps.length; sIdx++) {
      const stepText = String(steps[sIdx]).replace(/\{\{TAG:([^}]+)\}\}/g, (_, k) => TAGVARS[k.trim()] ?? '').replace(/\{\{TAG\}\}/g, RUN_TAG);
      console.log(`   - Step ${sIdx + 1}: ${stepText.slice(0, 70)}...`);

      // Gate 4 di runner: izin mutasi diberikan SEKALI di awal (daftar per TC); mode ask = per langkah.
      const envX = loadEnv();
      const mutationMode = RUN_MODE;
      const mc = mutationCategoryOf(stepText);
      const markerMut = mc.marked; const category = mc.category;
      if (category) {
        let block = null;
        if (category === 'session_end' && !markerMut) block = 'logout/keluar hanya bila langkah ditandai [MUTATION:session_end]';
        else if (mutationMode === 'safe') block = 'mode aman (safe) aktif — create/edit/delete tidak diizinkan';
        else if (category === 'financial' && envX.QA_FINANCIAL_SANDBOX !== 'true') block = 'aksi finansial selalu diblokir (set QA_FINANCIAL_SANDBOX=true hanya untuk payment sandbox)';
        else if (category === 'external') block = 'kirim/broadcast tidak dijalankan runner CLI (penerima tidak bisa diverifikasi) — jalankan lewat MCP browser-qa-guard mode full_external';
        if (!block && mutationMode === 'ask') {
          const dec = await BROKER.request({
            kind: 'action', title: `Persetujuan mutasi — ${tc.id}`,
            lines: [`Runner CLI meminta izin menjalankan langkah mutasi (mode ask).`, `TC: ${tc.id} — ${tc.title}`, `Langkah ${sIdx + 1}: ${stepText.slice(0, 200)}`, `Kategori: ${category}`, `TAG run: ${RUN_TAG}`, 'Runner CLI tidak memverifikasi TAG data — setujui hanya bila data yang disentuh memang data uji.'],
            options: ['approve', 'reject', 'stop'], context: { tcId: tc.id, step: sIdx + 1, category },
          });
          approvalLog.push({ tcId: tc.id, step: sIdx + 1, category, decision: dec.decision, channel: dec.channel, at: dec.at, reason: dec.reason });
          if (dec.decision === 'stop') { stopRun = true; block = 'user menghentikan run di dialog persetujuan'; }
          else if (!dec.approved) block = `persetujuan user tidak diberikan (${dec.reason || dec.decision})`;
          else console.log(`     \x1b[32m[MUTATION APPROVED] ${category} disetujui user via ${dec.channel}\x1b[0m`);
        } else if (!block) {
          if (CONSENT.has(`${tc.id}#${sIdx}`)) console.log(`     \x1b[32m[MUTATION] ${category} — disetujui di awal run\x1b[0m`);
          else block = 'langkah ini tidak ada di daftar izin mutasi awal run';
        }
        if (block) {
          console.log(`     \x1b[33m[PARTIAL TEST - MUTATION SKIPPED] ${block}\x1b[0m`);
          isMutationSkipped = true;
          mutationSkipReason = `Aksi mutasi (langkah ${sIdx + 1}: "${stepText.slice(0, 120)}") tidak dijalankan: ${block}.`;
          await failShot('partial_mutation');
          break;
        }
      }

      // Pattern 0a: pernyataan precondition login (dipenuhi gate login runner)
      if (STEP_RE.precondLogin.test(stepText.trim())) {
        if (!currentActiveRole) { blockedNote = `Langkah ${sIdx + 1} mensyaratkan sudah login, tetapi tidak ada sesi login role yang terverifikasi.`; await failShot('precondition_login'); break; }
        console.log(`     [PRECONDITION] Sudah login sebagai ${currentActiveRole} (diverifikasi gate login).`);
        continue;
      }
      // Pattern 0b: tunggu loading / tekan Enter
      if (STEP_RE.wait.test(stepText.trim())) {
        const before = lastBefore || await pageState(page);
        if (/enter/i.test(stepText)) { await armLoadingProbe(page); await page.keyboard.press('Enter').catch(() => {}); }
        if (lastBefore || /enter/i.test(stepText)) {
          const r = await waitForDataRefresh(page, before, 6000);
          if (/enter/i.test(stepText) && await readLoadingProbe(page)) loadingSeen = true;
          if (r !== null) { lastRefresh = r || !!lastRefresh; console.log(`     [WAIT] ${lastRefresh ? 'Data tabel diperbarui.' : 'Isi tabel tidak berubah dalam batas waktu.'}`); }
        } else await waitForUiIdle(page);
        continue;
      }

      // Pattern 1: Navigation
      const navMatch = stepText.match(STEP_RE.nav);
      if (navMatch) {
        const targetMenu = navMatch[1].trim().replace(/^(?:navigasi|menu)\s+/i, '').replace(/^["'`]|["'`]$/g, '');
        if (targetMenu.startsWith('/') || /^https?:\/\//i.test(targetMenu)) {
          const destUrl = targetMenu.startsWith('/') ? `${(targetBaseUrl || '').replace(/\/$/, '')}${targetMenu}` : targetMenu;
          const dg = DOMAIN.check(destUrl);
          if (!dg.ok) { blockedNote = `Navigasi ke ${dg.host || destUrl} ditolak domain guard: ${dg.reason}`; await failShot('domain_blocked'); break; }
          console.log(`     [NAV] ${destUrl.replace(/^https?:\/\/[^/]+/, '')}`);
          await page.goto(destUrl, { waitUntil: 'domcontentloaded', timeout: 20000 }).catch(e => console.warn(`     [NAV WARN] ${e.message}`));
          await page.waitForTimeout(2500);
          const after = DOMAIN.check(page.url());
          if (!after.ok) { blockedNote = `Halaman berpindah ke luar staging setelah navigasi (${after.reason}).`; await failShot('domain_blocked'); break; }
        } else {
          const menuParts = targetMenu.split('>').map(p => p.trim()).filter(Boolean);
          console.log(`     [NAV] Navigasi hierarki menu: ${menuParts.join(' -> ')}`);
          await waitForUiIdle(page); // jangan klik saat SPA masih memuat/mengalihkan halaman awal
          const navBefore = await pageState(page);
          const isActive = loc => loc.evaluate(el => {
            const a = el.closest('a, [role="menuitem"], [role="link"], [role="treeitem"], [role="tab"], li') || el;
            return a.getAttribute('aria-current') === 'page' || a.getAttribute('aria-selected') === 'true';
          }).catch(() => false);
          let missing = null; let leafWasActive = false;
          const clickPath = async (parts) => {
            for (let pi = 0; pi < parts.length; pi++) {
              const part = parts[pi];
              const menuLoc = await findMenuItem(page, part);
              if (!menuLoc) return part;
              if (pi === parts.length - 1) leafWasActive = await isActive(menuLoc);
              let err = null;
              await menuLoc.click({ timeout: 5000 }).catch(e => { err = e; });
              if (err) return part;
              await page.waitForTimeout(pi === parts.length - 1 ? 300 : 900); // tunggu submenu terbuka penuh
            }
            return null;
          };
          missing = await clickPath(menuParts);
          if (missing) { await fail(`Menu "${missing}" tidak ditemukan/tidak bisa diklik (navigasi ${menuParts.join(' > ')}). Cek locator (script) atau perubahan UI (product).`, 'menu_not_found'); break; }
          // Verifikasi halaman tujuan BENAR-BENAR terbuka (path/judul berubah) sebelum langkah berikutnya.
          let landed = await waitForPageChange(page, navBefore, 8000);
          if (!landed && !leafWasActive) {
            console.log(`     [NAV RETRY] Halaman belum berpindah setelah klik menu — mencoba sekali lagi.`);
            await waitForUiIdle(page);
            const leaf = await findMenuItem(page, menuParts[menuParts.length - 1]);
            if (!leaf) missing = menuParts[menuParts.length - 1];
            else { await leaf.click({ timeout: 5000 }).catch(() => {}); landed = await waitForPageChange(page, navBefore, 8000); }
          }
          const fin = await pageState(page);
          if (!landed && !leafWasActive) {
            // Mungkin memang sudah di halaman tujuan (URL awal = halaman tujuan, tanpa aria-current):
            // terima HANYA bila elemen yang dirujuk langkah berikutnya (teks dalam kutip) terlihat.
            const nextStep = String(steps[sIdx + 1] || '');
            // hanya kutipan pertama (nama field/dropdown/tombol), bukan nilai yang akan diketik
            const anchors = [...nextStep.matchAll(/["“]([^"”]{2,80})["”]/g)].map(m => m[1].trim()).slice(0, 1);
            for (const a of anchors) {
              const seen = await page.getByPlaceholder(a).first().isVisible().catch(() => false) ||
                           await page.getByText(a, { exact: true }).first().isVisible().catch(() => false);
              if (seen) { leafWasActive = true; console.log(`     [NAV] Halaman tidak berpindah, tetapi elemen "${a}" dari langkah berikutnya terlihat — dianggap sudah di halaman tujuan.`); break; }
            }
          }
          if (!landed && !leafWasActive) {
            blockedNote = `Navigasi ${menuParts.join(' > ')} tidak memindahkan halaman (masih di ${fin.path.split('?')[0]}${fin.heading ? ` — "${fin.heading}"` : ''}) setelah 2 percobaan. Langkah berikutnya TIDAK dijalankan agar TC tidak diuji di halaman yang salah.`;
            await failShot('nav_not_landed');
            break;
          }
          console.log(`     [NAV OK] ${fin.path.split('?')[0]}${fin.heading ? ` — judul "${fin.heading}"` : ''}${landed ? '' : ' (sudah di halaman tujuan)'}`);
        }
        continue;
      }

      // Pattern 2: Checkbox / Checklist
      const checkMatch = stepText.match(STEP_RE.checkbox);
      if (checkMatch) {
        // Target eksplisit: "data/baris pertama" = checkbox baris pertama tabel (BUKAN checkbox header "pilih semua").
        const wantAll = /(semua|select\s*all|seluruh)/i.test(stepText);
        const rowSel = 'tbody tr input[type="checkbox"]:visible, [role="row"]:not(:has([role="columnheader"])) [role="checkbox"]:visible, tbody tr .ant-checkbox-input';
        const headSel = 'thead input[type="checkbox"]:visible, [role="columnheader"] [role="checkbox"]:visible, thead .ant-checkbox-input';
        let chk = page.locator(wantAll ? headSel : rowSel).first();
        if (await chk.count() === 0) chk = page.locator('input[type="checkbox"]:visible, [role="checkbox"]:visible, .ant-checkbox-input').first();
        if (await chk.count() === 0) { await fail('Checkbox tidak ditemukan pada halaman.', 'checkbox_not_found'); break; }
        try { await chk.click({ timeout: 5000 }); await page.waitForTimeout(1000); } catch (e) { await fail(`Checkbox tidak bisa diklik: ${e.message.split('\n')[0]}`); break; }
        continue;
      }

      // Pattern 2b: buka dropdown / combobox filter ("Klik dropdown filter "X"")
      const ddOpen = stepText.match(STEP_RE.ddOpen);
      if (ddOpen) {
        const name = ddOpen[1];
        const cands = [page.locator(`[role="combobox"]:has-text("${name}")`), page.locator(`[aria-haspopup]:has-text("${name}")`), page.locator(`input[placeholder*="${name}" i]`), page.locator(`button:has-text("${name}")`), page.getByText(name, { exact: true })];
        let opened = false;
        for (const c of cands) {
          const el = c.first();
          if (await el.count() > 0 && await el.isVisible().catch(() => false)) { try { await el.click({ timeout: 5000 }); opened = true; } catch (e) { /* coba kandidat lain */ } break; }
        }
        if (!opened) { await fail(`Dropdown "${name}" tidak ditemukan / tidak bisa dibuka.`, 'dropdown_not_found'); break; }
        await page.waitForTimeout(700);
        continue;
      }
      // Pattern 2c: pilih opsi dari dropdown yang terbuka ("Pilih opsi "Y"" / "Cari dan pilih opsi ... "Y"")
      const optPick = stepText.match(STEP_RE.optPick);
      if (optPick) {
        const optName = optPick[2];
        if (optPick[1]) {
          const searchBox = page.locator('[role="listbox"] input:visible, [role="dialog"] input[type="search"]:visible, .ant-select-dropdown input:visible, input[aria-autocomplete]:visible, input[placeholder*="search option" i]:visible, input[placeholder*="cari opsi" i]:visible').first();
          if (await searchBox.count() > 0) {
            await searchBox.fill(optName).catch(() => {});
            // Daftar opsi hasil pencarian bisa dimuat dari server / dirender ulang: tunggu sampai stabil.
            let prev = null;
            for (let i = 0; i < 12; i++) { await page.waitForTimeout(350); const cur = (await visibleOptionTexts(page)).join('|'); if (cur && cur === prev) break; prev = cur; }
          }
        }
        const found = await findOption(page, optName);
        if (!found) {
          const avail = await visibleOptionTexts(page);
          await fail(`MISSING OPTION: Opsi "${optName}" tidak ada di dropdown yang terbuka. ${avail.length ? `Opsi yang tersedia: ${avail.map(v => `"${v}"`).join(', ')}.` : 'Daftar opsi tidak terbaca otomatis — lihat screenshot.'} Konfirmasi ke PRD/PO: nama opsi di TC berbeda dari UI (TC perlu disesuaikan) atau opsi memang hilang (defect).`, 'missing_option');
          await page.keyboard.press('Escape').catch(() => {}); break;
        }
        if (found.partial) { runnerNotes.push(`opsi "${optName}" dipilih lewat kecocokan sebagian: "${found.text}"`); console.log(`     [OPTION] "${optName}" -> "${found.text}" (kecocokan sebagian)`); }
        const before = await pageState(page);
        await armLoadingProbe(page);
        let clickErr = null;
        await found.loc.click({ timeout: 4000 }).catch(e => { clickErr = e; });
        await page.waitForTimeout(300);
        // Verifikasi opsi BENAR-BENAR terpilih (checkbox/aria). Klik teks bisa tidak berefek (label ganda, node dirender ulang).
        let sel = await optionSelectedState(page, optName);
        if (clickErr || sel === false) {
          console.log(`     [OPTION RETRY] Opsi "${optName}" belum terpilih setelah klik teks — klik checkbox di barisnya.`);
          if (await clickOptionBox(page, optName)) { await page.waitForTimeout(300); sel = await optionSelectedState(page, optName); }
        }
        if (clickErr && sel !== true) { await fail(`Opsi "${optName}" tidak bisa dipilih: ${clickErr.message.split('\n')[0]}`); break; }
        if (sel === false) { await fail(`Opsi "${optName}" sudah diklik tetapi tidak terpilih (checkbox tetap kosong). Cek screenshot: kendala locator (script) atau komponen tidak merespons (product).`, 'option_not_selected'); break; }
        if (sel === null) runnerNotes.push(`status terpilih opsi "${optName}" tidak bisa dipastikan otomatis`);
        selConfirmed = sel;
        dropdownOpen = true; lastBefore = before; lastFilter = { value: optName, kind: 'option' };
        // Selalu tunggu tabel diperbarui (debounce + request), bukan jeda tetap.
        lastRefresh = await waitForDataRefresh(page, before, 8000);
        if (await readLoadingProbe(page)) loadingSeen = true;
        if (lastRefresh !== null) console.log(`     [WAIT] ${lastRefresh ? 'Data tabel diperbarui setelah memilih opsi.' : 'Isi tabel tidak berubah dalam 8 dtk setelah memilih opsi.'}`);
        continue;
      }

      // Pattern 3: Select Dropdown
      const dropdownMatch = stepText.match(STEP_RE.dropdown);
      if (dropdownMatch) {
        const dropdownName = dropdownMatch[1] || 'dropdown';
        const optionName = dropdownMatch[2] || dropdownMatch[3];
        const ddBtn = await findButtonOrClickable(page, dropdownName);
        if (!ddBtn) { await fail(`Dropdown "${dropdownName}" tidak ditemukan.`, 'dropdown_not_found'); break; }
        try { await ddBtn.click(); await page.waitForTimeout(800); } catch (e) { await fail(`Dropdown "${dropdownName}" tidak bisa dibuka: ${e.message.split('\n')[0]}`); break; }
        if (optionName) {
          let optionLoc = page.getByRole('option', { name: optionName, exact: true }).first();
          if ((await optionLoc.count().catch(() => 0)) === 0) optionLoc = page.locator(`[role="option"]:has-text("${optionName}"), [role="menuitem"]:has-text("${optionName}"), li:has-text("${optionName}")`).last();
          if ((await optionLoc.count().catch(() => 0)) === 0) optionLoc = page.getByText(optionName, { exact: true }).last();
          if ((await optionLoc.count().catch(() => 0)) === 0) {
            const avail = await visibleOptionTexts(page);
            await fail(`MISSING OPTION: Opsi "${optionName}" tidak ada di dropdown "${dropdownName}". ${avail.length ? `Opsi yang tersedia: ${avail.map(v => `"${v}"`).join(', ')}.` : 'Daftar opsi tidak terbaca otomatis — lihat screenshot.'} Konfirmasi ke PRD/PO: TC perlu disesuaikan atau opsi memang hilang (defect).`, 'missing_option');
            await page.keyboard.press('Escape').catch(() => {});
            break;
          }
          const before = await pageState(page);
          await armLoadingProbe(page);
          try { await optionLoc.click({ timeout: 4000 }); } catch (e) { await fail(`Opsi "${optionName}" tidak bisa dipilih: ${e.message.split('\n')[0]}`); break; }
          await page.waitForTimeout(300);
          if ((await optionSelectedState(page, optionName)) === false && await clickOptionBox(page, optionName)) await page.waitForTimeout(300);
          dropdownOpen = true; lastBefore = before; lastFilter = { value: optionName, kind: 'option' };
          lastRefresh = await waitForDataRefresh(page, before, 8000);
          if (await readLoadingProbe(page)) loadingSeen = true;
        }
        continue;
      }

      // Pattern 4: Input / Fill
      const inputMatch = stepText.match(STEP_RE.input);
      if (inputMatch) {
        const inputHint = (inputMatch[1] || '').trim() || 'pencarian';
        const valToFill = inputMatch[2];
        const inp = await findInput(page, inputHint);
        if (!inp) { await fail(`Field "${inputHint}" tidak ditemukan.`, 'field_not_found'); break; }
        try {
          const before = await pageState(page);
          await armLoadingProbe(page);
          await inp.fill(valToFill);
          capturedInputs.push({ field: inputHint, value: valToFill });
          if (/tekan\s*enter/i.test(stepText)) await inp.press('Enter');
          lastBefore = before; lastFilter = { value: valToFill, kind: 'input' };
          lastRefresh = await waitForDataRefresh(page, before, 6000); // debounce pencarian + request
          if (await readLoadingProbe(page)) loadingSeen = true;
          if (lastRefresh !== null) console.log(`     [WAIT] ${lastRefresh ? 'Data tabel diperbarui setelah input.' : 'Isi tabel tidak berubah dalam 6 dtk setelah input.'}`);
        } catch (e) { await fail(`Input error pada "${inputHint}": ${e.message.split('\n')[0]}`); break; }
        continue;
      }

      // Pattern 5: Click Button
      const clickMatch = stepText.match(STEP_RE.click) || stepText.match(STEP_RE.clickBare);
      if (clickMatch) {
        const btnText = clickMatch[1].trim();
        const btn = await findButtonOrClickable(page, btnText, { exactOnly: !STEP_RE.click.test(stepText) });
        if (!btn) { await fail(`Tombol/link "${btnText}" tidak ditemukan.`, 'button_not_found'); break; }
        try { await btn.click({ timeout: 5000 }); await page.waitForTimeout(2000); } catch (e) { await fail(`Klik "${btnText}" gagal: ${e.message.split('\n')[0]}`); break; }
        continue;
      }

      // Tidak ada pola yang cocok -> BLOCKED (script), bukan dilewati diam-diam
      blockedNote = `Langkah ${sIdx + 1} tidak dikenali runner CLI: "${stepText.slice(0, 120)}". Jalankan TC ini lewat MCP browser-qa-guard (plan) atau tulis ulang langkah (mis. Klik tombol "X" / Pada field "Y", masukkan "Z" / Akses menu A > B).`;
      await failShot('step_unrecognized');
      break;
    }

    // Tutup dropdown yang masih terbuka sebelum verifikasi (sebagian filter baru ter-apply saat dropdown ditutup,
    // dan dropdown terbuka menutupi tabel di screenshot evidence). Klik judul halaman (area netral), fallback Escape.
    if (dropdownOpen && scenarioPassed && !blockedNote && !isMutationSkipped) {
      const before = await pageState(page);
      const h1 = page.locator('main h1:visible, h1:visible').first();
      const neutral = (await h1.count().catch(() => 0)) > 0 && !(await h1.evaluate(e => !!e.closest('a, button, [role="button"], [role="link"]')).catch(() => true));
      if (neutral) await h1.click({ timeout: 3000 }).catch(() => page.keyboard.press('Escape').catch(() => {}));
      else await page.keyboard.press('Escape').catch(() => {});
      const r = await waitForDataRefresh(page, before, 3000);
      if (r) lastRefresh = true;
    }

    // ---- Verifikasi Expected [UI] (teks teramati dalam tanda kutip) ----
    const expectNotes = [];
    let verified = 0; const unverifiedLines = [];
    if (scenarioPassed && !blockedNote && !isMutationSkipped) {
      for (const line of uiLines) {
        const quotes = [...line.matchAll(/["“”]([^"“”]{1,120})["“”]/g)].map(m => ({ q: m[1].trim(), idx: m.index, end: m.index + m[0].length }));
        if (!quotes.length) {
          // Expected tanpa teks teramati yang tetap bisa dibuktikan dari observasi runner
          const k = classifyExpected(line);
          if (k === 'observed_loading' && loadingSeen) { verified++; expectNotes.push('indikator loading teramati muncul lalu selesai'); continue; }
          if (k === 'observed_refresh' && lastRefresh === true) { verified++; expectNotes.push('isi tabel berubah setelah filter/pencarian'); continue; }
          if (k === 'others_hidden' && lastFilter) {
            const rows = await page.evaluate(() => [...document.querySelectorAll('tbody tr, [role="row"]')].filter(r => r.offsetParent !== null && !r.querySelector('th, [role="columnheader"]')).map(r => r.innerText.replace(/\s+/g, ' '))).catch(() => []);
            if (!rows.length) { unverifiedLines.push(`${line} (tabel kosong)`); continue; }
            const v = lastFilter.value;
            const ok = r => lastFilter.kind === 'input' ? r.toLowerCase().includes(v.toLowerCase())
              : new RegExp(`(^|[^\\p{L}\\p{N}])${v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}($|[^\\p{L}\\p{N}])`, 'iu').test(r);
            const bad = rows.filter(r => !ok(r));
            if (bad.length) { await fail(`Expected tidak terpenuhi: ${bad.length} dari ${rows.length} baris tidak terkait filter "${v}" (contoh: "${bad[0].slice(0, 60)}").`, 'expected_failed'); break; }
            verified++; expectNotes.push(`baris lain: ${rows.length} baris terkait "${v}"`); continue;
          }
          unverifiedLines.push(line); continue;
        }
        const lineNeg = /^(tidak|tak)\s+(ada|boleh|menampilkan|muncul)\b|^no\s/i.test(line) || /\btidak\s+ada\s+data\b/i.test(line);
        const rowTexts = async () => page.evaluate(() => [...document.querySelectorAll('tbody tr, [role="row"]')].filter(r => r.offsetParent !== null && !r.querySelector('th, [role="columnheader"]')).map(r => r.innerText)).catch(() => []);
        const wordRe = v => new RegExp(`(^|[^\\p{L}\\p{N}])${v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}($|[^\\p{L}\\p{N}])`, 'iu');
        // Kalimat bersyarat ("Jika/Apabila ... tidak ada / belum tersedia ... empty state") hanya berlaku saat tabel kosong
        if (/^(jika|apabila|bila|kalau|if)\b/i.test(line)) {
          if (/(tidak\s+ada|belum\s+tersedia|kosong|empty|tidak\s+ditemukan)/i.test(line)) {
            const rows = await rowTexts();
            if (rows.length) { expectNotes.push(`syarat "${line.slice(0, 40)}…" tidak berlaku (tabel berisi ${rows.length} baris)`); continue; }
            const qv = quotes.map(x => x.q);
            const seen = [];
            for (const v of qv) if (await page.getByText(v, { exact: false }).first().isVisible().catch(() => false)) seen.push(v);
            if (!seen.length) { await fail(`Expected tidak terpenuhi: tabel kosong tetapi pesan ${qv.map(v => `"${v}"`).join('/')} tidak tampil.`, 'expected_failed'); break; }
            verified++; continue;
          }
          unverifiedLines.push(line); continue;
        }
        // "... selain "V" tidak ditampilkan" = setiap baris tabel memuat V
        const exceptM = line.match(/selain\s+["“]([^"”]+)["”]/i);
        if (exceptM && /(tidak|tak)\s+(ditampilkan|tampil|muncul|ada)/i.test(line)) {
          const rows = await rowTexts();
          if (!rows.length) { unverifiedLines.push(`${line} (tabel kosong)`); continue; }
          const bad = rows.filter(r => !wordRe(exceptM[1]).test(r));
          if (bad.length) { await fail(`Expected tidak terpenuhi: ${bad.length} dari ${rows.length} baris tidak memuat "${exceptM[1]}" (contoh: "${bad[0].replace(/\s+/g, ' ').slice(0, 50)}").`, 'expected_failed'); break; }
          verified++; expectNotes.push(`selain "${exceptM[1]}": ${rows.length} baris dicek`); continue;
        }
        // Assertion per kolom tabel: kolom "C" ... (seluruh/semua/hanya | tidak ada) ... "V"
        const colM = line.match(/kolom\s+["“]([^"”]+)["”]/i);
        if (colM) {
          const colName = colM[1].trim();
          const vals = quotes.map(x => x.q).filter(v => v !== colName);
          if (vals.length) {
            const cells = await columnCells(page, colName);
            if (cells === null) { await fail(`Expected tidak bisa dicek: kolom "${colName}" tidak ditemukan di tabel.`, 'expected_failed'); break; }
            if (!cells.length) { unverifiedLines.push(`${line} (tabel kosong)`); continue; }
            const esc = v => v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            // "mengandung/memuat/keyword" = substring (pencarian: "abcx" mengandung "abc");
            // selain itu nilai utuh (status/enum: "Active" ≠ "Inactive").
            const substr = EXP_RE.contains.test(line);
            const normC = c => c.replace(/\s+/g, ' ');
            const has = c => vals.some(v => substr ? normC(c).toLowerCase().includes(v.toLowerCase())
              : new RegExp(`(^|[^\\p{L}\\p{N}])${esc(v)}($|[^\\p{L}\\p{N}])`, 'iu').test(normC(c)));
            const all = /\b(seluruh|semua|hanya|setiap)\b/i.test(line);
            if (lineNeg) {
              const bad = cells.filter(has);
              if (bad.length) { await fail(`Expected tidak terpenuhi: ${bad.length} baris kolom "${colName}" memuat ${vals.map(v => `"${v}"`).join('/')} (seharusnya tidak ada).`, 'expected_failed'); break; }
            } else if (all) {
              const bad = cells.filter(c => !has(c));
              if (bad.length) { await fail(`Expected tidak terpenuhi: ${bad.length} dari ${cells.length} baris kolom "${colName}" tidak memuat ${vals.map(v => `"${v}"`).join('/')} (contoh: "${bad[0].slice(0, 40)}").`, 'expected_failed'); break; }
            } else if (!cells.some(has)) { await fail(`Expected tidak terpenuhi: tidak ada baris kolom "${colName}" yang memuat ${vals.map(v => `"${v}"`).join('/')}.`, 'expected_failed'); break; }
            verified++; expectNotes.push(`kolom "${colName}": ${cells.length} baris dicek (${substr ? 'mengandung' : 'nilai utuh'})`);
            continue;
          }
        }
        if (lineNeg && !colM) {
          // "Tidak ada data ... "V" ..." tanpa kolom: cek kolom tabel mana pun, lalu teks halaman
          const allCells = await page.evaluate(() => [...document.querySelectorAll('tbody tr, [role="row"]')].filter(r => r.offsetParent !== null && !r.querySelector('th')).map(r => r.innerText)).catch(() => []);
          const escW = v => v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
          const bad = quotes.map(x => x.q).filter(v => allCells.some(c => new RegExp(`(^|[^\\p{L}\\p{N}])${escW(v)}($|[^\\p{L}\\p{N}])`, 'iu').test(c)));
          if (bad.length) { await fail(`Expected tidak terpenuhi: data tabel masih memuat ${bad.map(v => `"${v}"`).join('/')} (seharusnya tidak ada).`, 'expected_failed'); break; }
          verified++; continue;
        }
        for (let qi = 0; qi < quotes.length; qi++) {
          const { q, idx, end } = quotes[qi];
          // Jendela negasi hanya sampai tanda kutip berikutnya (agar "A" tampil dan "B" tidak tampil tidak tertukar)
          const nextStart = qi + 1 < quotes.length ? quotes[qi + 1].idx : line.length;
          const prevEnd = qi > 0 ? quotes[qi - 1].end : 0;
          const after = line.slice(end, Math.min(nextStart, end + 35));
          const before = line.slice(Math.max(prevEnd, idx - 25), idx);
          const around = `${before} ${after}`;
          const negative = /(tidak|tak)\s+(tampil|muncul|terlihat|ada|boleh)|hilang|not\s+(be\s+)?(shown|visible|displayed)|disappear/i.test(after) ||
                           /(tidak|tak)\s+(menampilkan|ada)\s*$/i.test(before);
          if (q.startsWith('/') && /url|halaman|path/i.test(around)) {
            const okUrl = page.url().includes(q);
            if (!okUrl) { await fail(`Expected tidak terpenuhi: URL tidak memuat "${q}".`, 'expected_failed'); break; }
            verified++; continue;
          }
          const loc = page.getByText(q, { exact: false });
          if (negative) {
            await page.waitForTimeout(800);
            const vis = await loc.first().isVisible().catch(() => false);
            if (vis) { await fail(`Expected tidak terpenuhi: teks "${q}" seharusnya TIDAK tampil, tetapi tampil.`, 'expected_failed'); break; }
          } else {
            const vis = await loc.first().waitFor({ state: 'visible', timeout: 6000 }).then(() => true).catch(() => false);
            if (!vis) { await fail(`Expected tidak terpenuhi: teks "${q}" tidak tampil di halaman.`, 'expected_failed'); break; }
          }
          verified++;
        }
        if (!scenarioPassed) break;
      }
      if (nonUiLayers.length) expectNotes.push(`Layer ${nonUiLayers.join('/')}: NOT IN SCOPE run UI (validasi lewat skill DB/API bila diperlukan).`);
    }

    // Capture Evidence Screenshot
    const sName = `${tc.id}_result.png`;
    await page.screenshot({ path: path.join(runDir, sName) }).catch(() => {});
    evidenceFiles.push({ filename: sName, scenario: tc.id, timestamp: new Date().toLocaleTimeString() });

    // Determine Status (standar status-verdict-evidence §1)
    let status; let notes;
    // Browser/tab mati di tengah TC: "elemen tidak ditemukan" itu palsu -> TC tidak selesai dijalankan = BLOCKED.
    const sessionLost = !(browser && browser.isConnected()) || !page || page.isClosed();
    if (sessionLost) {
      haltRun = true; haltReason = 'browser/sesi terputus di tengah run';
      throw new Error(`browser/sesi terputus saat TC berjalan${failureNote ? ` (gejala: ${failureNote.slice(0, 80)})` : ''}`);
    }
    if (!scenarioPassed) { status = 'FAILED'; notes = failureNote; }
    else if (blockedNote) { status = 'BLOCKED'; notes = blockedNote; }
    else if (isMutationSkipped) { status = 'PARTIAL TEST WITH REASON'; notes = `PARTIAL TEST: ${mutationSkipReason}`; }
    else if (!uiLines.length) { status = 'PARTIAL TEST WITH REASON'; notes = 'Tidak ada Expected [UI] — tidak ada yang bisa diverifikasi di run UI.'; }
    else if (!verified) { status = 'PARTIAL TEST WITH REASON'; notes = unverifiedLines.some(l => /\(tabel kosong\)$/.test(l)) ? `Langkah UI berjalan, tetapi tabel kosong sehingga Expected per kolom tidak bisa diverifikasi (data uji belum tersedia?): ${unverifiedLines.map(l => l.slice(0, 70)).join(' | ')}` : 'Langkah UI berjalan, tetapi Expected [UI] tidak memuat teks teramati dalam tanda kutip — tidak bisa diverifikasi otomatis; cek screenshot.'; }
    else if (unverifiedLines.length) { status = 'PASSED (LOW CONFIDENCE)'; notes = `${verified} assertion teks lulus; ${unverifiedLines.length} baris expected tanpa teks teramati belum diverifikasi: ${unverifiedLines.map(l => l.slice(0, 60)).join(' | ')}`; }
    else { status = 'PASSED'; notes = `${verified} assertion teks Expected [UI] lulus.`; }
    if (expectNotes.length) notes += ` ${expectNotes.join(' ')}`;
    if (status === 'FAILED' && /^Expected tidak/.test(failureNote) && lastRefresh === false) {
      notes += selConfirmed === true
        ? ' [Catatan runner: opsi terverifikasi terpilih, tetapi isi tabel TIDAK berubah — indikasi filter tidak bekerja.]'
        : ' [Catatan runner: isi tabel TIDAK berubah setelah filter/pencarian diterapkan — kemungkinan filter tidak ter-apply atau respons lambat. Cek screenshot sebelum melapor sebagai defect.]';
    }
    if (runnerNotes.length) notes += ` [Runner: ${runnerNotes.join('; ')}]`;
    if (status === 'FAILED') { const sg = suggestCategory(failureNote, lastRefresh, selConfirmed); if (sg.suggested_category) notes += ` [Saran reviewer: ${sg.suggested_category} — ${sg.suggestion}]`; }

    const tcResultItem = {
      id: tc.id,
      title: tc.title,
      priority: tc.priority || null,
      failure_category: status === 'FAILED' ? null : status === 'BLOCKED' ? 'script' : undefined, // FAILED diisi reviewer (M5)
      // Saran untuk reviewer (TIDAK dipakai verdict; FAILED tetap dianggap product sampai direview)
      ...(status === 'FAILED' ? suggestCategory(failureNote, lastRefresh, selConfirmed) : {}),
      action: steps.length ? steps[steps.length - 1] : tc.title,
      status: status,
      notes: notes
    };

    results.push(tcResultItem);
    groupedRolesForReport[batch.roleDisplay.toLowerCase()].push(tcResultItem);

    if (hasBackendVerification && (status.startsWith('PASSED'))) {
      partialContextList.push({
        id: tc.id,
        title: tc.title,
        expected: tc.expected || '',
        captured_inputs: capturedInputs,
        status: 'PARTIAL_DB_VERIFICATION_NEEDED'
      });
    }

    if (stopRun) { haltRun = true; }

    console.log(`   Status: ${status.startsWith('PASSED') ? '\x1b[32m' : status === 'FAILED' ? '\x1b[31m' : '\x1b[33m'}${status}\x1b[0m — ${String(notes).slice(0, 160)}\n`);
       } catch (tcErr) {
        // Error runner/browser di tengah TC: TC tidak selesai dijalankan -> BLOCKED (bukan FAILED).
        const tcX = batch.cases[idx];
        const msg = String((tcErr && tcErr.message) || tcErr).split('\n')[0].slice(0, 200);
        const alive = !!(browser && browser.isConnected());
        const it = { id: tcX.id, title: tcX.title, priority: tcX.priority || null, action: tcX.title, status: 'BLOCKED', failure_category: alive ? 'script' : 'environment',
          notes: `Eksekusi terhenti karena error ${alive ? 'runner' : 'browser'}: ${msg}. TC tidak selesai dijalankan sehingga tidak dinilai FAILED.` };
        const prev = results.findIndex(r => r.id === tcX.id);
        if (prev >= 0) results.splice(prev, 1);
        const grp = groupedRolesForReport[batch.roleDisplay.toLowerCase()]; const gi = grp.findIndex(r => r.id === tcX.id); if (gi >= 0) grp.splice(gi, 1);
        results.push(it); grp.push(it);
        console.log(`   \x1b[33mBLOCKED — ${it.notes}\x1b[0m\n`);
        if (!alive) { haltRun = true; haltReason = `browser terputus (${msg})`; }
        else if (!page || page.isClosed()) { try { page = await context.newPage(); } catch (e) { haltRun = true; haltReason = `sesi browser tidak bisa dipulihkan (${msg})`; } }
       }
  }
}

  // ==========================================
  // EXPLORATORY CHARTERS — hanya hasil NYATA (standar: tidak pernah PASS default)
  // ==========================================
  // Charter dijalankan agent/QA via tool MCP browser, hasilnya disimpan sebagai JSON
  // [{charter, action, observed, verdict: PASS|FAIL|OBSERVATION, evidence?}] lalu diberikan lewat
  // --charter-results=<file.json>. Tanpa file itu, charter dicatat "TIDAK DIJALANKAN".
  const CHARTER_CHECKLIST = [
    'The Impatient User (Rapid Double Click CTA)',
    'The Boundary & Extreme Input Tester (256 Chars + XSS + Emoji)',
    'The Refresh & State Retention Tour (F5 / Cmd+R)',
    'The Backdrop & Modal Escape Tour (Keyboard Escape)',
    'The Reset & Pagination Consistency Tour'
  ];
  let exploratoryScenarios = [];
  const charterArg = process.argv.find(a => a.startsWith('--charter-results='));
  if (charterArg) {
    const cf = path.resolve(charterArg.split('=').slice(1).join('='));
    try {
      const raw = JSON.parse(fs.readFileSync(cf, 'utf-8'));
      exploratoryScenarios = (Array.isArray(raw) ? raw : raw.charters || []).map(c => ({
        charter: c.charter || c.title || '-', action: c.action || '-', observed: c.observed || '-',
        verdict: String(c.verdict || 'TIDAK DIJALANKAN').toUpperCase(), evidence: c.evidence || null, source: path.relative(PROJECT_ROOT, cf)
      }));
      fs.copyFileSync(cf, path.join(runDir, 'charters.json'));
      console.log(`\x1b[35m=== CHARTER EXPLORATORY: ${exploratoryScenarios.length} hasil dimuat dari ${path.relative(PROJECT_ROOT, cf)} ===\x1b[0m`);
    } catch (e) {
      console.error(`[WARN] --charter-results tidak terbaca (${e.message}); charter dicatat TIDAK DIJALANKAN.`);
    }
  }
  const CHARTER_KEYS = ['impatient', 'boundary', 'refresh', 'escape', 'reset'];
  const doneText = exploratoryScenarios.map(c => c.charter.toLowerCase()).join(' | ');
  for (const [i, name] of CHARTER_CHECKLIST.entries()) {
    if (!doneText.includes(CHARTER_KEYS[i])) {
      exploratoryScenarios.push({ charter: name, action: '-', observed: 'Tidak dijalankan pada run ini (tidak ada hasil charter nyata).', verdict: 'TIDAK DIJALANKAN' });
    }
  }
  const charterExecuted = exploratoryScenarios.filter(c => c.verdict !== 'TIDAK DIJALANKAN').length;
  if (!charterExecuted) console.log(`\x1b[33m[INFO] Charter exploratory belum dijalankan — laporan menulis "TIDAK DIJALANKAN" (bukan PASS).\x1b[0m`);

  // ==========================================
  // COMPILE WORD REPORT (.DOCX)
  // ==========================================
  console.log(`\n\x1b[32m=== MENYUSUN LAPORAN EKSEKUTIF WORD (.DOCX) ===\x1b[0m`);
  const passedCount = results.filter(r => r.status === 'PASSED').length;
  const failedCount = results.filter(r => r.status === 'FAILED').length;
  const partialCount = results.filter(r => r.status.includes('PARTIAL')).length;
  const skippedCount = results.filter(r => r.status.includes('SKIP')).length;

  const VERDICT = computeVerdict({ results, reviewed: false });
  const charterFails = exploratoryScenarios.filter(c => c.verdict === 'FAIL').map(c => c.charter);
  const reportPayload = {
    feature_name: baseFileName.replace(/test-cases-?/i, '').replace(/_/g, ' ').toUpperCase(),
    environment: env.E2E_ENV || 'Staging',
    base_url: (() => { try { return new URL(page.url()).pathname; } catch { return '-'; } })(),
    testcase_file: testcaseMdPath,
    evidence_dir: runDir,
    timestamp: new Date().toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' }),
    qa_lead: 'Senior QA Engineer (Universal Agnostic Bridge)',
    summary: {
      total: results.length,
      passed: passedCount,
      failed: failedCount,
      partial: partialCount,
      skipped: skippedCount,
      passed_low: VERDICT.counts.passed_low,
      blocked: VERDICT.counts.blocked,
      not_in_scope: VERDICT.counts.not_in_scope,
      exploratory: charterExecuted
    },
    // Verdict dari modul tunggal (standar status-verdict-evidence §3); DRAFT sampai direview user (D7)
    release_recommendation: VERDICT.verdict,
    verdict: VERDICT,
    review_status: 'DRAFT',
    recommendation_reason: verdictSummary(VERDICT) + (charterFails.length ? ` Charter FAIL: ${charterFails.join(', ')} (konfirmasi screenshot).` : ''),
    roles: groupedRolesForReport,
    scope_statement: `Scope run: layer UI web untuk ${results.filter(r => !/SKIP|NOT IN SCOPE/.test(r.status)).length} dari ${results.length} TC, environment ${env.E2E_ENV || 'staging'}. Layer API/DB/LOG: NOT IN SCOPE (runner UI).`,
    mutation: { mode_requested: cliMode0 || (legacyAllow0 ? 'full' : 'safe'), mode_effective: RUN_MODE, consent_items: consentList.length, tag: RUN_TAG, approvals: approvalLog, note: 'Runner CLI: izin mutasi diminta sekali di awal run (daftar langkah per TC); mode ask = per langkah.' },
    run_role: RUN_ROLE, account: RUN_ACCOUNT, run_tag: RUN_TAG,
    exploratory_scenarios: exploratoryScenarios,
    evidence_files: evidenceFiles
  };

  const jsonTempPath = path.join(runDir, 'report_data.json');
  fs.writeFileSync(jsonTempPath, JSON.stringify(reportPayload, null, 2));

  if (partialContextList.length > 0) {
    const executionContextPath = path.join(runDir, 'execution_context.json');
    fs.writeFileSync(executionContextPath, JSON.stringify({
      run_id: runId,
      timestamp,
      target_file: testcaseMdPath,
      total_partial_scenarios: partialContextList.length,
      partial_scenarios: partialContextList
    }, null, 2));
  }

  const reportDir = (RUN_LOC && RUN_LOC.reportsDir) || AUTOMATE_RESULT_DIR; fs.mkdirSync(reportDir, { recursive: true });
  const docxOutputPath = path.join(reportDir, `Report_${RUN_LOC && RUN_LOC.feature || baseFileName}_${timestamp}.docx`);
  const pythonScript = path.resolve(__dirname, 'generate_docx_report.py');

  try {
    execSync(`python3 "${pythonScript}" "${jsonTempPath}" "${docxOutputPath}"`);
    console.log(`\x1b[32m[SUCCESS] Laporan Word DOCX berhasil dibuat di:\x1b[0m ${docxOutputPath}\n`);
  } catch (err) {
    console.error(`[ERROR] Gagal generate docx: ${err.message}`);
  }
  try {
    QA_ENV.registerRun(PROJECT_ROOT, RUN_LOC, { run_id: runId, path: runDir, role: RUN_ROLE, run_tag: RUN_TAG, status: 'completed', finished_at: new Date().toISOString(), verdict: reportPayload.release_recommendation, summary: reportPayload.summary, report: path.relative(PROJECT_ROOT, docxOutputPath) });
  } catch (e) { console.error(`[WARN] runs/index.json belum diperbarui: ${e.message}`); }

  const toReview = results.filter(r => /^(FAILED|PASSED \(LOW|PARTIAL|BLOCKED)/.test(r.status)).length;
  if (toReview) {
    const relRun = path.relative(PROJECT_ROOT, runDir);
    console.log(`\x1b[36m[NEXT] Verdict masih DRAFT. ${toReview} TC perlu direview (FAILED/LOW/PARTIAL/BLOCKED):\x1b[0m`);
    console.log(`\x1b[36m       npm run qa:review -- ${relRun} --init   -> isi review.json (lihat "hint" saran runner + screenshot)\x1b[0m`);
    console.log(`\x1b[36m       npm run qa:review -- ${relRun}          -> hitung ulang verdict & laporan final\x1b[0m\n`);
  }

  if (partialCount > 0) {
    console.log(`\x1b[36m======================================================================\x1b[0m`);
    console.log(`\x1b[36m💡 OPSIONAL - VALIDASI DATABASE LANJUTAN:\x1b[0m`);
    console.log(`\x1b[36m   Terdapat ${partialCount} skenario berstatus PARTIAL TEST WITH REASON yang memerlukan\x1b[0m`);
    console.log(`\x1b[36m   verifikasi data di database. Data runtime disimpan di:\x1b[0m`);
    console.log(`\x1b[36m   ${path.join(runDir, 'execution_context.json')}\x1b[0m`);
    console.log(`\x1b[36m   Anda dapat menjalankan skill 'database-qa-validation' jika ingin melanjutkan validasi.\x1b[0m`);
    console.log(`\x1b[36m======================================================================\x1b[0m\n`);
  }

    return {
      runId,
      runDir,
      docxOutputPath,
      summary: reportPayload.summary,
      verdict: reportPayload.release_recommendation,
      results
    };
  } finally {
    console.log(`\n\x1b[33m=== CLEANUP: MENUTUP BROWSER OTOMATIS ===\x1b[0m`);
    const keepBrowser = process.argv.includes('--keep-browser');
    // Sesi login run ini hilang bersama context-nya (tidak pernah tersimpan di profil Chrome QA).
    if (!keepBrowser) {
      for (const c of runContexts.splice(0)) await c.close().catch(() => {});
      console.log('[BROWSER] Sesi terisolasi run ini ditutup (login tidak tertinggal di browser).');
    }
    // Chrome QA ditutup bila diluncurkan runner ini, atau bila tidak ada tab lain yang berisi halaman (idle).
    // Tab lain yang masih berisi halaman = pekerjaan/run lain -> tidak ikut dimatikan.
    let others = [];
    try { others = ((await (await fetch(`${CDP_URL}/json`)).json()) || []).filter(t => t.type === 'page' && !/^(about:blank|chrome:\/\/newtab|chrome:\/\/new-tab-page)/.test(t.url || '')); } catch (e) { others = []; }
    if (browser) {
      await browser.close().catch(() => {}); // connectOverCDP: hanya memutus koneksi Playwright
    }
    if (keepBrowser) console.log('[BROWSER] --keep-browser: Chrome QA & sesi run dibiarkan terbuka (untuk debug).');
    else if (launchedByRunner || !others.length) await closeBrowser(); // tidak ada browser idle setelah run
    else console.log(`[BROWSER] Chrome QA tidak ditutup: masih ada ${others.length} tab lain (run/aplikasi lain) — tab & sesinya tidak disentuh.`);
  }
}

if (require.main === module) {
  const targetFile = process.argv[2];
  if (!targetFile || targetFile === '--help' || targetFile === '-h') {
    console.log(`
Universal Agnostic Test Case Executor (browser-qa-execution)
Usage:
  node universal_executor.js <path/to/testcase.md> [options]

Options:
  --target-url=<URL>     Menentukan target URL pengujian secara langsung (e.g. https://staging.myapp.com)
  --url-var=<KEY>        Menentukan nama variabel URL dari .env yang digunakan (e.g. BASE_URL)
  --tab-index / --tab-url / --new-tab  (diabaikan) runner selalu memakai tab sendiri di sesi terisolasi per akun
  --role=<role>          1 run = 1 role. Wajib bila file memuat >1 role; TC role lain = NOT IN SCOPE run ini
  --skip-roles=<R1,R2>   Melewati eksekusi skenario untuk role tertentu (e.g. --skip-roles=CS)
  --credential-<role>=<KEY>  Pilih akun bila role punya >1 kredensial (e.g. --credential-owner=OWNER_1)
  --keep-browser         Jangan tutup Chrome QA & sesi run di akhir (untuk debug). Default: sesi run ditutup,
                         Chrome ditutup bila dibuka runner atau tidak ada tab lain.
  --no-reset-between-tc  Jangan muat ulang halaman awal di setiap TC
  --mutation-mode=<m>    safe (default) | full: izin mutasi diminta SEKALI di awal (daftar langkah per TC) | ask: per langkah
  --allow-mutation       Legacy: sama dengan --mutation-mode=full (CREATE/EDIT/DELETE; finansial tetap diblokir)
  --allow-destructive    Alias dari --allow-mutation
  --lint                 Preflight TC saja (tanpa browser): langkah tak dikenali, mutasi, expected tak terverifikasi
  --help, -h             Menampilkan panduan ini
`);
    process.exit(0);
  }
  executeUniversalSuite(targetFile).catch(err => {
    console.error('Universal suite failed:', err);
    // Jejak error untuk analisa + status run di runs/index.json (bukan "started" selamanya)
    try {
      if (CURRENT_RUN) {
        fs.writeFileSync(path.join(CURRENT_RUN.runDir, 'run_error.json'), JSON.stringify({ at: new Date().toISOString(), message: String(err && err.message || err), stack: String(err && err.stack || '').split('\n').slice(0, 12) }, null, 2));
        QA_ENV.registerRun(PROJECT_ROOT, RUN_LOC, { run_id: CURRENT_RUN.runId, path: CURRENT_RUN.runDir, status: 'error', finished_at: new Date().toISOString(), error: String(err && err.message || err).slice(0, 300) });
      }
    } catch (e) { /* abaikan */ }
    const done = () => process.exit(1);
    if (RUN_LOG) RUN_LOG.end(done); else done();
  });
}

module.exports = {
  executeUniversalSuite,
  parseTestcaseFile,
  parseMarkdownTestcase
};
