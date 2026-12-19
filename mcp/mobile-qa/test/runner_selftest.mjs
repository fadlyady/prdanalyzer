/**
 * Selftest runner/run_plan.mjs tanpa device (server MCP tiruan test/fake-mcp.mjs):
 * status sesuai kesepakatan (BLOCKED untuk tidak dijalankan, LOW untuk manual/tanpa assertion, NOT IN SCOPE role lain,
 * dependency antar run + TAG, PLAN_VIOLATION, sesi putus), plan belum disetujui -> semua BLOCKED.
 * Workspace uji: projects/ZZ_SELFTEST/ (dihapus di akhir).
 */
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { spawnSync } from 'node:child_process';
const here = path.dirname(fileURLToPath(import.meta.url)); const ROOT = path.resolve(here, '../../..');
let pass = 0, failN = 0; const ok = (c, m) => { c ? pass++ : failN++; console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); };
const P = path.join(ROOT, 'projects', 'ZZ_SELFTEST'); const W = path.join(P, 'features'); const F = path.join(W, 'mobdemo');
fs.rmSync(P, { recursive: true, force: true }); fs.mkdirSync(path.join(F, 'plans'), { recursive: true });
// run sebelumnya (role owner) yang meloloskan bagian A
const prev = path.join(F, 'runs', 'run_prev'); fs.mkdirSync(prev, { recursive: true });
fs.writeFileSync(path.join(prev, 'report_data.json'), JSON.stringify({ run_role: 'owner', run_tag: 'QAAUTO-PREV', roles: { owner: [{ id: 'MOB-X-001A', status: 'PASSED' }] } }));
fs.writeFileSync(path.join(F, 'runs', 'index.json'), JSON.stringify({ runs: [{ run_id: 'run_prev', path: path.relative(ROOT, prev), finished_at: '2026-11-26T00:00:00Z' }] }));
const step = (id, o) => ({ id, ...o });
const plan = { schema: 'qa-plan/v1', platform: 'android', feature: 'mobdemo', role: 'agent', mode: 'full', approval_granularity: 'plan', source: { testcases: 'x' },
  blocked: [{ id: 'MOB-B-001', title: 'draft', reason: 'Status TC "Draft" (belum Ready)' }], not_in_scope: [{ id: 'MOB-O-001', title: 'owner saja', reason: 'role owner' }],
  testcases: [
    { id: 'MOB-OK-001', title: 'lolos', priority: 'P1', expected: ['[UI] Muncul "Home"'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'Home' })] },
    { id: 'MOB-MAN-001', title: 'manual', priority: 'P2', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, manual: 'lakukan di HP' }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'X' })] },
    { id: 'MOB-NA-001', title: 'tanpa assertion', priority: 'P2', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } })] },
    { id: 'MOB-DB-001', title: 'layer db', priority: 'P2', expected: ['[UI] X', '[DB] Y'], layers_not_in_scope: ['DB'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'X' })] },
    { id: 'MOB-VIO-001', title: 'violation', priority: 'P1', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { label: 'VIOLATE' } }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'X' })] },
    { id: 'MOB-UNK-001', title: 'langkah tak dikenal', priority: 'P2', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, foo: 1 })] },
    { id: 'MOB-X-001B', title: 'dependency ada', priority: 'P1', depends_on: ['MOB-X-001A'], expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'type', target: { id: 'q' }, value: '${TAG:MOB-X-001A}' }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'X' })] },
    { id: 'MOB-Y-001B', title: 'dependency belum', priority: 'P1', depends_on: ['MOB-Y-001A'], expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } })] },
    { id: 'MOB-FAIL-001', title: 'gagal', priority: 'P1', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'FAILME' })] },
    { id: 'MOB-MB-001', title: 'mutasi diblokir', priority: 'P1', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { label: 'PARTIAL' }, mutation: { category: 'financial' } }), step('S2', { tcStep: 2, manual: 'isi OTP' }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'FAILME' })] },
    { id: 'MOB-CRASH-001', title: 'sesi putus', priority: 'P1', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { label: 'CRASH' } })] },
    { id: 'MOB-AFTER-001', title: 'setelah putus', priority: 'P1', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { id: 'a' } })] },
  ] };
const planFile = path.join(F, 'plans', 'mobdemo.android.agent.plan.json'); fs.writeFileSync(planFile, JSON.stringify(plan, null, 2));
const run = (extraEnv, ts) => spawnSync('node', [path.join(here, '../runner/run_plan.mjs'), planFile], { cwd: path.join(here, '..'), encoding: 'utf8',
  env: { ...process.env, QA_ACTIVE_PROFILE: 'ZZ_SELFTEST', QA_WORKSPACE_ROOT: ROOT, QA_MOBILE_MCP_SERVER: path.join(here, 'fake-mcp.mjs'), FAKE_TS: ts, ...extraEnv } });
const read = ts => JSON.parse(fs.readFileSync(path.join(F, 'runs', `run_mobdemo_${ts}`, 'report_data.json'), 'utf8'));
const r1 = run({ FAKE_MANUAL_CONFIRM: '1' }, '20261127_010101'); const d = read('20261127_010101'); const st = Object.fromEntries(d.roles.agent.map(x => [x.id, x]));
ok(st['MOB-OK-001'].status === 'PASSED', 'runner: TC lolos -> PASSED');
ok(st['MOB-MAN-001'].status === 'PASSED' && /MANUAL/.test(st['MOB-MAN-001'].notes), 'runner: manual tanpa catatan QA + asersi sesudahnya -> PASSED (D-048)');
ok(st['MOB-NA-001'].status === 'PASSED (LOW CONFIDENCE)' && /tanpa assertion/.test(st['MOB-NA-001'].notes), 'runner: Expected [UI] tanpa assertion -> LOW CONFIDENCE');
ok(st['MOB-MB-001'].status === 'PARTIAL TEST WITH REASON' && /dilewati: mutasi/.test(String(st['MOB-MB-001'].notes)) && /tidak bisa diteruskan/.test(String(st['MOB-MB-001'].notes)), 'runner: mutasi diblokir -> manual dilewati, kegagalan sesudahnya PARTIAL (bukan FAILED)');
ok(st['MOB-DB-001'].status === 'PASSED' && /NOT IN SCOPE/.test(st['MOB-DB-001'].notes), 'runner: layer DB -> NOT IN SCOPE dicatat, status UI tidak turun');
ok(st['MOB-VIO-001'].status === 'BLOCKED' && /PLAN_VIOLATION/.test(st['MOB-VIO-001'].notes), 'runner: PLAN_VIOLATION -> BLOCKED (bukan FAILED)');
ok(st['MOB-UNK-001'].status === 'BLOCKED', 'runner: langkah tak dikenal -> BLOCKED');
ok(st['MOB-X-001B'].status === 'PASSED' && /QAAUTO-PREV/.test(st['MOB-X-001B'].notes), 'runner: dependency PASSED di run lain -> dijalankan + TAG diteruskan');
ok(st['MOB-Y-001B'].status === 'BLOCKED' && /belum PASSED/.test(st['MOB-Y-001B'].notes), 'runner: dependency belum PASSED -> BLOCKED');
ok(st['MOB-FAIL-001'].status === 'FAILED' && st['MOB-FAIL-001'].suggested_category === 'product', 'runner: assertion gagal -> FAILED + saran kategori');
ok(st['MOB-CRASH-001'].status === 'BLOCKED' && st['MOB-AFTER-001'].status === 'BLOCKED', 'runner: sesi/device putus -> TC itu & sisanya BLOCKED');
ok(st['MOB-B-001'].status === 'BLOCKED' && st['MOB-O-001'].status === 'NOT IN SCOPE', 'runner: plan.blocked -> BLOCKED, role lain -> NOT IN SCOPE');
ok(d.run_role === 'agent' && d.run_tag === 'QAAUTO-T1' && d.plan && d.plan.approved_by === 'qa', 'runner: laporan memuat role, TAG, plan & penyetuju');
ok(d.summary.not_in_scope === 1 && d.summary.passed_low === 1, 'runner: ringkasan memuat LOW & NOT IN SCOPE (manual+asersi = PASSED, D-048)');
const r0 = run({}, '20261127_000500'); const d0 = read('20261127_000500');
ok(Object.fromEntries(d0.roles.agent.map(x => [x.id, x]))['MOB-MAN-001'].status === 'BLOCKED', 'runner: langkah manual tanpa QA di terminal -> BLOCKED (tidak dijalankan)');
const r2 = run({ FAKE_PLAN_REJECT: '1' }, '20261127_020202'); const d2 = read('20261127_020202');
ok(d2.roles.agent.filter(x => x.status === 'BLOCKED').length >= 11 && !d2.roles.agent.some(x => /^PASSED|^FAILED/.test(x.status)), 'runner: plan belum disetujui -> tidak ada yang dijalankan (semua BLOCKED)');
const r3 = run({ FAKE_LOGIN: 'ALREADY_LOGGED_IN_OR_UNKNOWN' }, '20261127_030303'); const d3 = read('20261127_030303');
ok(!d3.roles.agent.some(x => /^PASSED|^FAILED/.test(x.status)), 'runner: akun tidak terverifikasi (sesi lama) -> tidak ada TC dijalankan');
// ---- FASE 2: triase, pemutus beruntun per target, --only ----
const tcm = (id, label) => ({ id, title: id, priority: 'P2', expected: ['[UI] X'], steps: [step('S1', { tcStep: 1, do: 'tap', target: { label } }), step('E1', { tcExpected: 1, assert: 'visible', expected: 'X' })] });
const plan2 = { ...plan, blocked: [], not_in_scope: [], testcases: [tcm('MOB-S-001', 'MISSING'), tcm('MOB-S-002', 'MISSING'), tcm('MOB-S-003', 'MISSING'), tcm('MOB-S-004', 'MISSING'), tcm('MOB-S-005', 'ADA'), { ...plan.testcases[8] }] };
const pf2 = path.join(F, 'plans', 'mobdemo2.android.agent.plan.json'); fs.writeFileSync(pf2, JSON.stringify(plan2));
spawnSync('node', [path.join(here, '../runner/run_plan.mjs'), pf2], { cwd: path.join(here, '..'), encoding: 'utf8', env: { ...process.env, QA_ACTIVE_PROFILE: 'ZZ_SELFTEST', QA_WORKSPACE_ROOT: ROOT, QA_MOBILE_MCP_SERVER: path.join(here, 'fake-mcp.mjs'), FAKE_TS: '20261201_050505' } });
const d5 = read('20261201_050505'); const s5 = Object.fromEntries(d5.roles.agent.map(x => [x.id, x]));
ok(['MOB-S-001', 'MOB-S-002', 'MOB-S-003'].every(id => s5[id].status === 'BLOCKED' && s5[id].triage === 'selector'), 'runner mobile: target tidak ditemukan -> BLOCKED [selector] (bukan FAILED), runner lanjut');
ok(s5['MOB-S-004'].status === 'BLOCKED' && /pemutus beruntun/.test(s5['MOB-S-004'].notes) && s5['MOB-S-005'].status === 'PASSED', 'runner mobile: pemutus beruntun per target (3x) -> TC berikutnya dengan target sama dilewati, target lain tetap jalan');
ok(s5['MOB-FAIL-001'].status === 'FAILED' && s5['MOB-FAIL-001'].triage === 'product', 'runner mobile: assertion gagal -> FAILED [product]');
const T5 = JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_mobdemo_20261201_050505', 'triage.json'), 'utf8'));
ok(T5.counts.selector === 4 && T5.explore_targets.length === 1 && /--only/.test(T5.rerun_command), 'runner mobile: triage.json (kategori, target eksplorasi unik, perintah --only)');
spawnSync('node', [path.join(here, '../runner/run_plan.mjs'), pf2, '--only', 'MOB-S-005'], { cwd: path.join(here, '..'), encoding: 'utf8', env: { ...process.env, QA_ACTIVE_PROFILE: 'ZZ_SELFTEST', QA_WORKSPACE_ROOT: ROOT, QA_MOBILE_MCP_SERVER: path.join(here, 'fake-mcp.mjs'), FAKE_TS: '20261201_060606' } });
const d6 = read('20261201_060606');
ok(d6.roles.agent.map(x => x.id).join(',') === 'MOB-S-005' && d6.only && d6.only[0] === 'MOB-S-005', 'runner mobile: --only hanya menjalankan & mencatat TC yang diminta');
// ---- wave & gate W0 (D-031) ----
const plan3 = { ...plan, blocked: [], not_in_scope: [], testcases: [
  { ...tcm('MOB-W1-001', 'ADA'), wave: 'W1', order: 3 }, { ...plan.testcases[8], id: 'MOB-W0-002', wave: 'W0', order: 2 }, { ...tcm('MOB-W0-001', 'ADA'), wave: 'W0', order: 1 }] };
const pf3 = path.join(F, 'plans', 'mobdemo3.android.agent.plan.json'); fs.writeFileSync(pf3, JSON.stringify(plan3));
spawnSync('node', [path.join(here, '../runner/run_plan.mjs'), pf3], { cwd: path.join(here, '..'), encoding: 'utf8', env: { ...process.env, QA_ACTIVE_PROFILE: 'ZZ_SELFTEST', QA_WORKSPACE_ROOT: ROOT, QA_MOBILE_MCP_SERVER: path.join(here, 'fake-mcp.mjs'), FAKE_TS: '20261201_070707' } });
const d7 = read('20261201_070707'); const s7 = Object.fromEntries(d7.roles.agent.map(x => [x.id, x]));
ok(d7.roles.agent.slice(0, 3).map(x => x.id).join(',') === 'MOB-W0-001,MOB-W0-002,MOB-W1-001', 'runner mobile: TC diurutkan sesuai order');
ok(s7['MOB-W0-002'].status === 'FAILED' && s7['MOB-W1-001'].status === 'BLOCKED' && /gate W0/.test(s7['MOB-W1-001'].notes) && d7.waves && d7.waves.gate.tripped,
  'runner mobile: smoke W0 FAILED -> wave berikutnya BLOCKED [gate] + ringkasan wave di report_data');
fs.rmSync(P, { recursive: true, force: true });
if (failN) { console.log(r1.stdout.slice(-3000)); }
console.log(`\n${pass} PASS, ${failN} FAIL`); process.exit(failN ? 1 : 0);
