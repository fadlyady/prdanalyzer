#!/usr/bin/env node
/**
 * Web Plan Runner — FASE 2 (eksekusi batch tanpa AI) skill browser-qa-execution.
 * Menjalankan plan qa-plan/v1 platform web yang SUDAH DISETUJUI, lewat server MCP browser-qa-guard sebagai backend
 * (guard mutasi, domain, kunci plan, audit berantai tetap sama persis dengan mode interaktif). Pola sama dengan runner mobile.
 *
 *   node mcp/browser-qa/runner/run_plan.mjs <plan.json> [--only ID,ID] [--skip-setup] [--skip-teardown]
 *                                         [--url-var E2E_BASE_URL_STAGING] [--account <suffix>] [--breaker 3]
 *                                         [--wave W0,W1] [--continue-on-gate-fail] [--force-lease]
 *  - Lease akun (CS-32): akun login dikunci selama run (projects/<slug>/.locks); pemakaian kuota TC yang dijalankan dicatat ke runs/resource_usage.jsonl.
 *  - Wave (D-031): TC diurutkan sesuai baris "Eksekusi" (order); gate W0 = smoke FAILED product/environment -> wave berikutnya BLOCKED.
 *
 * Sebelum run: python3 scripts/qa_plan.py ready <plan.json>  (gerbang "plan siap batch").
 * Aturan (claude/explore-vs-batch-execution-design-20261201.md §6):
 *  - Runner TIDAK pernah mengeksplorasi/berimprovisasi. Langkah gagal -> TC dihentikan + kategori triase, TC berikutnya lanjut.
 *  - Langkah "optional": true yang gagal dilewati (dicatat). Assertion "check" gagal = product (FAILED).
 *  - Target tidak ditemukan/ambigu = selector (BLOCKED); bila entri registry sebelumnya verified = ui-change-or-defect (BLOCKED, triase).
 *  - Pemutus beruntun: N TC berturut-turut gagal selector di halaman yang sama -> sisa TC yang masuk halaman itu BLOCKED.
 *  - Berhenti total hanya bila: init/plan/login gagal, persetujuan dihentikan user, sesi browser putus.
 *  - Setelah run: qa_close_browser -> triage.json/md -> scripts/qa_mcp_report.py (laporan + verdict) -> harvest selector -> runs/index.json.
 */
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { createRequire } from 'node:module';
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { execFileSync } from 'node:child_process';

const here = path.dirname(fileURLToPath(import.meta.url)); const ROOT = process.env.QA_WORKSPACE_ROOT || path.resolve(here, '../../..'); // mcp/browser-qa/runner -> root repo
const argv = process.argv.slice(2);
const planPath = argv.find(a => !a.startsWith('--') && /\.json$/.test(a));
if (!planPath) { console.log('Usage: node mcp/browser-qa/runner/run_plan.mjs <plan.json> [--only ID,ID] [--skip-setup] [--skip-teardown] [--breaker 3]'); process.exit(1); }
const cli = n => { const i = argv.indexOf(`--${n}`); return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : undefined; };
const flag = n => argv.includes(`--${n}`);
const PLAN_ABS = path.resolve(process.cwd(), planPath);
const plan = JSON.parse(fs.readFileSync(PLAN_ABS, 'utf8'));
if (plan.schema !== 'qa-plan/v1' || (plan.platform || 'web') !== 'web') {
  console.log(`Plan ${planPath} bukan qa-plan/v1 web. Buat dengan: python3 scripts/qa_plan.py init <02-testcases.md> --platform web --role <role>.`); process.exit(1);
}
const req = createRequire(import.meta.url);
const QA = req(path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const VERDICT_LIB = req(path.join(ROOT, 'scripts', 'lib', 'verdict.cjs'));
const TRIAGE = req(path.join(ROOT, 'scripts', 'lib', 'triage.cjs'));
const WG = req(path.join(ROOT, 'scripts', 'lib', 'wave_gate.cjs'));
const PLAN_FEATURE = QA.featureFromPath(ROOT, PLAN_ABS);
if (PLAN_FEATURE && !process.env.QA_WORK_FEATURE) process.env.QA_WORK_FEATURE = PLAN_FEATURE;
const LOC = QA.resolveRunLocation(ROOT, plan.feature, QA.unassignedRunsDir(ROOT, 'web'), PLAN_ABS);
const SELFTEST = Boolean(process.env.QA_BROWSER_MCP_SERVER);
const ONLY = cli('only') ? new Set(cli('only').split(',').map(s => s.trim()).filter(Boolean)) : null;
const REG = TRIAGE.loadRegistry(ROOT, 'web');
const GATE = new WG.WaveGate(plan, { continueOnFail: flag('continue-on-gate-fail'), waves: cli('wave') ? cli('wave').split(',').map(s => s.trim()).filter(Boolean) : null });
// Lease akun (CS-32): satu akun dipakai satu run di komputer ini; lepas otomatis di akhir run.
const LEASE = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'lease.cjs'));
let LEASED = null;
function takeLease(key) {
  const account = String(key || '').replace(/^USER_/, '');
  const pd = (() => { try { return QA.activeProfile(ROOT).projectDir; } catch { return null; } })();
  if (!account || !pd) return null;
  const r = LEASE.acquire(pd, account, { feature: plan.feature, plan: path.basename(PLAN_ABS), force: process.argv.includes('--force-lease') });
  if (!r.ok) throw new Error(`akun ${account} sedang dipakai run lain (${r.holder.owner}, ${r.holder.feature || '-'}/${r.holder.plan || '-'} sejak ${r.holder.since}). Tunggu run itu selesai, atau --force-lease bila yakin sudah berhenti.`);
  LEASED = { pd, account }; log(`LEASE akun ${account} (sampai run selesai)`); return LEASED;
}
const breaker = new TRIAGE.Breaker(Number(cli('breaker') ?? process.env.QA_RUNNER_BREAKER ?? 3));
const log = (...a) => console.log(...a);

const client = new Client({ name: 'web-plan-runner', version: '1.0.0' });
await client.connect(new StdioClientTransport({ command: 'node', args: [process.env.QA_BROWSER_MCP_SERVER || path.join(here, '../src/index.js')], env: { ...process.env } }));
let SESSION_LOST = null; let STOP_BY_USER = false;
const call = async (name, args = {}) => {
  try {
    const r = await client.callTool({ name, arguments: args });
    const t = r.content && r.content[0] && r.content[0].text;
    try { return JSON.parse(t); } catch { return { status: r.isError ? 'ERROR' : 'OK', raw: t }; }
  } catch (e) { SESSION_LOST = SESSION_LOST || e.message; throw e; }
};

/** Argumen target sesuai aturan pemanggilan: target ber-selector dikirim sebagai parameter selector tingkat atas. */
function targetArgs(t) {
  if (!t || typeof t !== 'object' || !Object.keys(t).length) return {};
  if (t.selector) return { selector: t.selector };
  return { target: t };
}

/** Langkah manual QA (mis. membaca OTP lalu mengetiknya). Jawaban QA: Enter = selesai tanpa catatan; teks = catatan (TC maks.
 *  LOW CONFIDENCE); "gagal <alasan>" = hasil langkah manual tidak sesuai (TC FAILED). Tanpa terminal interaktif -> BLOCKED. */
function manualAnswer(ans, text) {
  const a = String(ans || '').trim();
  if (/^(gagal|fail|x)\b/i.test(a)) return { ok: false, failedByQa: true, reason: `QA menyatakan gagal pada langkah manual "${text}": ${a.replace(/^(gagal|fail|x)\b[:\s]*/i, '') || '-'}` };
  return { ok: true, note: a };
}
async function askManual(text) {
  if (SELFTEST && process.env.FAKE_MANUAL_CONFIRM) {
    const f = process.env.FAKE_MANUAL_CONFIRM;
    return f === '0' ? { ok: false, reason: `manual QA tidak dikonfirmasi: ${text}` } : manualAnswer(f === '1' ? '' : f, text);
  }
  if (!process.stdin.isTTY) return { ok: false, reason: `butuh aksi manual QA (jalankan runner di terminal interaktif): ${text}` };
  const { createInterface } = await import('node:readline/promises');
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  process.stdout.write('\x07');
  const ac = new AbortController(); const tm = setTimeout(() => ac.abort(), 300000);
  try {
    const ans = await rl.question(`\n  >>> AKSI MANUAL QA: ${text}\n  >>> Enter = selesai sesuai harapan | ketik catatan bila ada yang janggal | "gagal <alasan>" bila tidak sesuai: `, { signal: ac.signal });
    return manualAnswer(ans, text);
  } catch { return { ok: false, reason: `manual QA tidak dikonfirmasi dalam 5 menit: ${text}` }; }
  finally { clearTimeout(tm); rl.close(); }
}

async function runStep(s, tcId, ctx) {
  const t = s.target || {};
  if (s.action === 'navigate') {
    const r = await call('qa_navigate', { path: t.path, urlVar: t.urlVar, url: t.url, tcId, stepId: s.id });
    if (r.path) ctx.page = r.path; else if (t.path) ctx.page = t.path;
    if (r.status === 'DONE') return { ok: true, detail: `navigate ${t.path || t.urlVar || ''} -> DONE` };
    return { ok: false, fail: { kind: /PLAN_VIOLATION/.test(r.status || '') ? 'action' : 'navigate', status: r.status, reason: r.reason || r.error, target: t, page: ctx.page }, detail: `navigate -> ${r.status}: ${r.reason || r.error || ''}` };
  }
  const args = { action: s.action, ...targetArgs(t), tcId, stepId: s.id };
  if ('value' in s) args.value = s.value;
  if (Number.isInteger(s.index)) args.index = s.index;
  const r = await call('qa_execute_action', args);
  if (r.path) ctx.page = r.path;
  if (r.status === 'STOPPED_BY_USER') { STOP_BY_USER = true; return { ok: false, stop: true, detail: `STOPPED_BY_USER: ${r.reason || ''}` }; }
  if (r.status === 'PARTIAL TEST WITH REASON') return { ok: true, partial: r.reason, detail: `${s.action} -> PARTIAL: ${r.reason}`, evidence: r.evidence };
  if (r.status !== 'DONE' && r.status !== 'DONE_WITH_DOMAIN_WARNING') {
    return { ok: false, fail: { kind: 'action', status: r.status, reason: r.reason || r.error, actionBlocked: r.actionBlocked && r.status !== 'PARTIAL TEST WITH REASON', target: t, page: ctx.page },
      detail: `${s.action} ${JSON.stringify(t)} -> ${r.status}: ${r.reason || r.error || ''}`, evidence: r.evidence };
  }
  const note = r.status === 'DONE_WITH_DOMAIN_WARNING' ? `domain: ${r.domainViolation && r.domainViolation.reason}` : null;
  // assertion milik langkah
  let asserted = 0;
  for (const [k, ck] of (s.check || []).entries()) {
    const a = await call('qa_assert_element', { assertionType: ck.assert, expectedValue: ck.expected, attribute: ck.attribute, timeoutMs: ck.timeoutMs, ...targetArgs(ck.target), tcId, stepId: s.id });
    if (a.status !== 'PASSED') {
      return { ok: false, fail: { kind: 'assert', status: a.status, reason: `${ck.assert} "${ck.expected ?? ''}" -> aktual ${a.actualValue ?? '-'}${a.reason ? ` (${a.reason})` : ''}`, target: ck.target || null, page: ctx.page, check: k + 1 },
        detail: `check ${k + 1} ${ck.assert} -> ${a.status}`, evidence: a.evidence, asserted };
    }
    asserted++;
  }
  return { ok: true, asserted, note, detail: `${s.action} -> DONE${asserted ? ` (+${asserted} check)` : ''}` };
}

const results = []; const setupRes = []; const teardownRes = [];
const byId = new Map();
async function runCase(tc, kind) {
  const res = { id: tc.id, title: tc.title || tc.purpose || '-', priority: tc.priority || null, status: null, failure_category: null, notes: [], evidence: [], steps: [], triage: null };
  const entry = TRIAGE.pageKey(((tc.steps || []).find(s => s.action === 'navigate') || {}).target?.path);
  if (kind === 'tc') {
    for (const dep of tc.depends_on || []) {
      const inRun = byId.get(dep);
      if (inRun) { if (!/^PASSED/.test(inRun.status)) { res.status = 'BLOCKED'; res.failure_category = 'data'; res.notes.push(`Bergantung pada ${dep} yang ${inRun.status} di run ini.`); res.triage = { category: 'data', step: '-', reason: `dependency ${dep} ${inRun.status}` }; return res; } continue; }
      const hit = QA.latestPassed(ROOT, LOC, dep);
      if (!hit) { res.status = 'BLOCKED'; res.failure_category = 'data'; res.notes.push(`Bergantung pada ${dep} yang belum PASSED di run mana pun.`); res.triage = { category: 'data', step: '-', reason: `dependency ${dep} belum PASSED` }; return res; }
      res.notes.push(`Data dari ${dep} (run ${hit.run_id})`);
    }
    if (breaker.isBroken(entry)) {
      res.status = 'BLOCKED'; res.failure_category = 'script';
      res.notes.push(`Tidak dijalankan: pemutus beruntun — ${breaker.threshold} TC berturut-turut gagal selector di halaman ${entry}.`);
      res.triage = { category: 'selector', step: '-', page: entry, reason: 'pemutus beruntun', breaker: true }; return res;
    }
  }
  log(`\n### ${tc.id} — ${res.title}`);
  const ctx = { page: entry };
  let fail = null; let asserted = 0; const partial = []; const notes = []; const manual = []; const manualNotes = []; let assertedAfterManual = 0;
  let mutBlockedAt = null; let mutExecuted = false;
  for (const s of tc.steps || []) {
    if (STOP_BY_USER) break;
    if (s.manual) {
      // Mutasi sebelumnya diblokir (mis. persetujuan "Dibatasi"): langkah manual sesudahnya tidak bermakna -> dilewati, tanpa meminta QA.
      if (mutBlockedAt) { notes.push(`Langkah manual ${s.id} dilewati: mutasi ${mutBlockedAt} diblokir`); log(`  skip ${s.id} (manual; mutasi ${mutBlockedAt} diblokir)`); continue; }
      const m = await askManual(s.manual);
      res.steps.push({ id: s.id, desc: s.manual, ok: m.ok, detail: m.ok ? 'manual QA -> selesai' : m.reason });
      if (!m.ok) { log(`  FAIL ${s.id} manual :: ${m.reason}`); fail = m.failedByQa ? { kind: 'assert', status: 'FAILED', reason: m.reason, step: s.id, manualFail: true } : { kind: 'manual', status: 'MANUAL_NOT_DONE', reason: m.reason, step: s.id }; break; }
      manual.push(s.id); if (m.note) manualNotes.push(`${s.id}: ${m.note}`); assertedAfterManual = 0; log(`  man  ${s.id} ${s.manual}${m.note ? ` (catatan: ${m.note})` : ''}`);
      if (!s.action || s.action === 'TODO') continue;
    }
    let r;
    try { r = await runStep(s, tc.id, ctx); }
    catch (e) { r = { ok: false, fail: { kind: 'exception', status: 'ERROR', reason: e.message, target: s.target, page: ctx.page }, detail: `ERROR ${e.message}` }; }
    res.steps.push({ id: s.id, desc: s.desc, ok: r.ok, detail: r.detail });
    if (r.evidence) res.evidence.push(r.evidence);
    asserted += r.asserted || 0; assertedAfterManual += r.asserted || 0;
    if (r.note) notes.push(r.note);
    if (r.stop) { log(`  STOP ${s.id} ${s.desc || ''} :: ${r.detail}`); fail = { kind: 'action', status: 'STOPPED_BY_USER', reason: r.detail }; break; }
    if (r.ok) {
      if (r.partial) { partial.push(`${s.id}: ${r.partial}`); if (!mutBlockedAt) mutBlockedAt = s.id; }
      else if (s.mutation) mutExecuted = true;
      log(`  ${r.partial ? 'PART' : 'ok  '} ${s.id} ${s.desc || ''} :: ${r.detail}`); continue;
    }
    if (s.optional && r.fail && r.fail.kind !== 'assert') { notes.push(`Langkah opsional ${s.id} dilewati (${r.fail.status})`); log(`  skip ${s.id} (opsional) :: ${r.detail}`); continue; }
    if (mutBlockedAt) {
      // Langkah sesudah mutasi yang diblokir bergantung pada mutasi itu: gagalnya bukan bukti defect/selector -> TC berhenti sebagai PARTIAL.
      partial.push(`${s.id}: tidak bisa diteruskan karena mutasi ${mutBlockedAt} diblokir (${r.fail && (r.fail.reason || r.fail.status) || '-'})`);
      log(`  stop ${s.id} :: bergantung pada mutasi ${mutBlockedAt} yang diblokir`); break;
    }
    log(`  FAIL ${s.id} ${s.desc || ''} :: ${r.detail}`);
    fail = { ...r.fail, step: s.id }; break;
    // SESSION_LOST ditangani di bawah
  }
  if (fail) {
    const cat = fail.status === 'STOPPED_BY_USER' ? 'guard' : fail.manualFail ? 'product' : (SESSION_LOST || fail.kind === 'manual' ? 'environment' : TRIAGE.classify(fail, REG));
    res.triage = { category: cat, step: fail.step || '-', target: fail.target || null, page: TRIAGE.pageKey(fail.page) || entry, reason: String(fail.reason || fail.status || '').slice(0, 300) };
    res.failure_category = TRIAGE.ENUM[cat];
    res.status = TRIAGE.STATUS[cat] || 'BLOCKED';
    res.notes.push(`${cat === 'product' ? 'Gagal' : 'Tidak selesai'} di langkah ${res.triage.step} [${cat}]: ${res.triage.reason}`);
    if (cat === 'ui-change-or-defect') res.notes.push('Target ini sebelumnya VERIFIED: cek dulu apakah UI berubah (eksplorasi ulang) atau fitur rusak (defect).');
  } else if (STOP_BY_USER) {
    res.status = 'BLOCKED'; res.failure_category = 'script'; res.notes.push('Run dihentikan user.');
  } else if (partial.length) {
    res.status = 'PARTIAL TEST WITH REASON'; res.notes.push(`Partial: ${partial.join('; ')}`);
  } else if (!asserted && kind === 'tc') {
    res.status = 'PASSED (LOW CONFIDENCE)'; res.notes.push('Tidak ada assertion (check) di plan untuk TC ini — hasil tidak terbukti otomatis.');
  } else if (manual.length && kind === 'tc' && (manualNotes.length || !assertedAfterManual)) {
    // executor-contract §5 (D-048): manual + asersi otomatis sesudahnya tanpa catatan QA = PASSED; ada catatan / tanpa asersi sesudahnya = LOW
    res.status = 'PASSED (LOW CONFIDENCE)';
    res.notes.push(manualNotes.length ? `Catatan QA pada langkah manual: ${manualNotes.join('; ')}` : 'Hasil langkah manual tidak diverifikasi otomatis sesudahnya (tambahkan check setelah langkah manual).');
  } else res.status = 'PASSED';
  if (manual.length) res.notes.push(`Langkah dilakukan MANUAL oleh QA: ${manual.join(', ')}`);
  if (mutBlockedAt) res.mutation_blocked = mutBlockedAt;
  res.mutation_executed = mutExecuted;
  if (kind === 'tc' && tc.layers_not_in_scope && tc.layers_not_in_scope.length) res.notes.push(`Layer ${tc.layers_not_in_scope.join('/')}: NOT IN SCOPE run UI web.`);
  res.notes.push(...notes);
  if (kind === 'tc') breaker.record(res.triage ? res.triage.page : entry, res.triage && res.triage.category, !res.triage);
  log(`  => ${res.status}${res.triage ? ` [${res.triage.category}]` : ''}`);
  return res;
}

async function record(r) {
  try {
    await call('qa_record_result', { tcId: r.id, title: r.title, priority: r.priority || undefined, status: r.status, failure_category: r.failure_category || undefined,
      notes: r.notes.join(' | ').slice(0, 1500), evidence: r.evidence.filter(Boolean).slice(0, 10) });
  } catch { /* sesi putus: tetap tercatat di runner_results.json */ }
}

const out = { plan: path.relative(ROOT, PLAN_ABS), startedAt: new Date().toISOString(), only: ONLY ? [...ONLY] : null, init: null, planLock: null, login: null, error: null };
let runDir = null;
try {
  out.init = await call('qa_init_browser', { urlVar: cli('url-var') || plan.urlVar || 'E2E_BASE_URL_STAGING', featureName: plan.feature });
  if (out.init.status !== 'READY') throw new Error(`init: ${out.init.status} ${out.init.reason || ''}`);
  out.planLock = await call('qa_load_plan', { planPath: PLAN_ABS, featureName: plan.feature });
  if (out.planLock.status !== 'PLAN_LOCKED') throw new Error(`Plan tidak bisa dipakai: ${out.planLock.reason || out.planLock.status}. Setujui dulu: node scripts/qa_plan_approve.mjs ${path.relative(ROOT, PLAN_ABS)}`);
  log(`PLAN ${path.basename(PLAN_ABS)} disetujui ${out.planLock.approvedBy} | role ${plan.role} | MODE ${out.planLock.mode} | TAG ${out.planLock.dataTag || '-'}`);
  const acct = String(cli('account') || plan.account || '').replace(new RegExp(`^(USER_)?${String(plan.role).toUpperCase()}_`, 'i'), '');
  const LG = plan.login || {}; // selector form login per aplikasi (project.yaml › surfaces.<web>.login, disalin qa_plan init)
  out.login = await call('qa_login_role', { role: plan.role, suffix: acct || undefined, usernameSelector: LG.username || undefined, passwordSelector: LG.password || undefined, submitSelector: LG.submit || undefined });
  if (out.login.status === 'NEEDS_DECISION') throw new Error(`login role ${plan.role}: akun ambigu (${(out.login.options || []).map(o => `suffix ${o.suffix} = ${o.maskedUsername}`).join(', ')}). Ulangi dengan --account <suffix> atau isi "account" di plan (plan berubah = setujui ulang).`);
  if (out.login.status !== 'LOGIN_OK') throw new Error(`login role ${plan.role}: ${out.login.status} ${out.login.reason || ''}${/usernameSelector/.test(out.login.reason || '') && !LG.username ? ' -> isi project.yaml › surfaces.<surface web>.login.username lalu buat ulang plan (qa_plan.py init), atau tambahkan "login": {"username": "<selector>"} di plan.' : ''}`);
  log(`LOGIN OK (${out.login.keyUsed})`);
  takeLease(out.login.keyUsed);
  if (!flag('skip-setup')) for (const c of plan.setup || []) { const r = await runCase(c, 'setup'); setupRes.push(r); if (r.triage) log(`  ! setup ${c.id} gagal [${r.triage.category}] — TC yang memakai datanya kemungkinan BLOCKED/FAILED`); }
  for (const tc of WG.sortByOrder(plan.testcases || [])) {
    if (ONLY && !ONLY.has(tc.id)) continue;
    if (!GATE.selected(tc)) continue;
    if (STOP_BY_USER || SESSION_LOST) break;
    const g = GATE.before(tc) || WG.chainBlock(tc, results, plan.testcases);
    if (g) { results.push(g); byId.set(g.id, g); await record(g); continue; }
    const r = WG.applyLayers(tc, await runCase(tc, 'tc')); GATE.after(tc, r); results.push(r); byId.set(r.id, r); await record(r);
  }
  if (STOP_BY_USER) throw new Error('Run dihentikan user di dialog persetujuan.');
  if (SESSION_LOST) throw new Error(`Sesi browser terputus: ${SESSION_LOST}`);
} catch (e) { out.error = e.message; log('ERROR', e.message); }
finally {
  if (!SESSION_LOST && out.planLock && out.planLock.status === 'PLAN_LOCKED' && out.planLock.mode !== 'safe' && (plan.teardown || []).length && !flag('skip-teardown')) {
    log('\n--- TEARDOWN ---');
    for (const c of plan.teardown) { try { teardownRes.push(await runCase(c, 'setup')); } catch (e) { teardownRes.push({ id: c.id, status: 'BLOCKED', notes: [e.message] }); } }
  }
  // TC yang belum sempat dijalankan karena run terhenti -> BLOCKED (environment)
  const done = new Set(results.map(r => r.id));
  for (const tc of plan.testcases || []) {
    if ((ONLY && !ONLY.has(tc.id)) || done.has(tc.id) || !GATE.selected(tc)) continue;
    if (!out.error) continue;
    const r = { id: tc.id, title: tc.title || '-', priority: tc.priority || null, status: 'BLOCKED', failure_category: 'environment', notes: [`Tidak dijalankan: run terhenti (${out.error})`], evidence: [], steps: [],
      triage: { category: 'environment', step: '-', reason: out.error } };
    results.push(r); if (!SESSION_LOST) await record(r);
  }
  if (!ONLY) {
    // TC belum siap / role lain bukan kasus plan terkunci -> tidak dikirim ke qa_record_result; qa_mcp_report mengambilnya dari plan_snapshot.
    for (const b of plan.blocked || []) results.push({ id: b.id, title: b.title || '-', priority: b.priority || null, status: 'BLOCKED', failure_category: 'data', notes: [`Tidak dijalankan: ${b.reason}`], evidence: [], steps: [], triage: null });
    for (const n of plan.not_in_scope || []) results.push({ id: n.id, title: n.title || '-', priority: null, status: 'NOT IN SCOPE', failure_category: null, notes: [`Run role ${plan.role}: ${n.reason}`], evidence: [], steps: [], triage: null });
  }
  if ((plan.charters || []).length) log(`\nCatatan: ${plan.charters.length} charter tidak dijalankan runner batch (charter = eksplorasi, fase 1).`);
  if (LEASED) LEASE.release(LEASED.pd, LEASED.account);
  try { out.close = await call('qa_close_browser'); runDir = out.close.runDir ? path.resolve(ROOT, out.close.runDir) : null; } catch (e) { out.close = { error: e.message }; }
  await client.close().catch(() => {});
}

// ---- hasil, triase, laporan ----
const dir = runDir || (() => { const d = path.join(LOC.runsDir, `run_${plan.feature}_INCOMPLETE_${Date.now()}`); fs.mkdirSync(d, { recursive: true }); return d; })();
out.waves = GATE.summary(results);
if (LEASED) { const fdir = QA.featureFromPath(ROOT, PLAN_ABS) ? path.dirname(path.dirname(PLAN_ABS)) : null; const n = LEASE.recordUsage(fdir, results, plan.testcases, { account: LEASED.account, role: plan.role, runId: path.basename(runDir || '') }); if (n) log(`Pemakaian kuota dicatat: ${n} baris -> runs/resource_usage.jsonl`); }
if (out.waves && out.waves.gate.tripped) log(`\nGATE W0 GAGAL: ${out.waves.gate.failed.join(', ')}${out.waves.gate.continued ? ' (dilanjutkan: --continue-on-gate-fail)' : ' — wave berikutnya BLOCKED; laporkan blocker ke dev'}`);
fs.writeFileSync(path.join(dir, 'runner_results.json'), JSON.stringify({ ...out, setup: setupRes, teardown: teardownRes, testcases: results }, null, 2));
const tri = TRIAGE.writeTriage(dir, { results: [...results, ...setupRes.map(r => ({ ...r, id: `${r.id} (setup)` }))], platform: 'web', planFile: PLAN_ABS, root: ROOT, registryUsed: REG.length });
const V = VERDICT_LIB.computeVerdict({ results: results.map(r => ({ id: r.id, status: r.status, priority: r.priority, failure_category: r.failure_category })), reviewed: false, restricted: Boolean(out.planLock && out.planLock.restricted) });
const cnt = p => results.filter(r => (r.status || '').startsWith(p)).length;
const summary = { total: results.length, passed: cnt('PASSED'), passed_low: results.filter(r => r.status === 'PASSED (LOW CONFIDENCE)').length, failed: cnt('FAILED'), partial: cnt('PARTIAL'), blocked: cnt('BLOCKED'), not_in_scope: cnt('NOT IN SCOPE') };
let report = null;
if (!SELFTEST && runDir) {
  try { execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_mcp_report.py'), runDir], { stdio: 'inherit' }); report = 'reports/'; } catch { log('Laporan belum dibuat — jalankan: python3 scripts/qa_mcp_report.py ' + path.relative(ROOT, runDir)); }
  const alias = QA.activeProfile(ROOT).alias;
  if (alias) {
    try {
      execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_selectors.py'), 'harvest', '--alias', alias, '--plan', PLAN_ABS, '--run', runDir], { stdio: 'ignore' });
      execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_selectors.py'), 'render', '--alias', alias], { stdio: 'ignore' });
      log('Registry selector diperbarui (harvest + render).');
    } catch { log('Harvest selector belum berhasil — jalankan manual: python3 scripts/qa_selectors.py harvest --alias <ALIAS> --plan <plan> --run <run>'); }
  }
}
try {
  QA.registerRun(ROOT, LOC, { run_id: path.basename(dir), type: 'web', executor: 'web-plan-runner', role: plan.role, path: dir, plan: path.relative(ROOT, PLAN_ABS), only: ONLY ? [...ONLY] : undefined,
    status: out.error ? 'INCOMPLETE' : 'COMPLETED', finished_at: new Date().toISOString(), verdict: V.verdict, summary, triage: tri.counts, run_tag: out.planLock && out.planLock.dataTag || null });
} catch (e) { log('runs/index.json belum diperbarui: ' + e.message); }
log(`\n================ ${out.error ? 'RUN TIDAK SELESAI — ' : ''}${V.verdict} (DRAFT) | ${summary.passed}/${summary.total} passed (${summary.passed_low} LOW), ${summary.failed} failed, ${summary.partial} partial, ${summary.blocked} blocked ================`);
log(`Triase: ${Object.entries(tri.counts).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join(', ') || 'tidak ada kegagalan'} -> ${path.relative(ROOT, path.join(dir, 'triage.md'))}`);
if (tri.rerun_command) log(`Setelah eksplorasi ulang target di triage.md: ${tri.rerun_command}`);
log(`Evidence & hasil: ${path.relative(ROOT, dir)}`);
process.exit(0);
