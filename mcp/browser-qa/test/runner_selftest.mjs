/**
 * Selftest runner/run_plan.mjs web (FASE 2) tanpa Chrome (server MCP tiruan test/fake-mcp.mjs):
 * status & kategori triase (product/selector/ui-change-or-defect/guard/data), langkah opsional, tanpa check -> LOW,
 * pemutus beruntun per halaman, selector tingkat atas, --only, plan belum disetujui, sesi putus.
 * Workspace uji: projects/ZZ_WEBSELF/ (dihapus di akhir).
 */
import fs from 'node:fs'; import os from 'node:os'; const require_os = () => os; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { spawnSync } from 'node:child_process';
const here = path.dirname(fileURLToPath(import.meta.url)); const ROOT = path.resolve(here, '../../..');
let pass = 0, failN = 0; const ok = (c, m) => { c ? pass++ : failN++; console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); };
const P = path.join(ROOT, 'projects', 'ZZ_WEBSELF'); const F = path.join(P, 'features', 'webdemo');
fs.rmSync(P, { recursive: true, force: true }); fs.mkdirSync(path.join(F, 'plans'), { recursive: true });
const SEL = path.join(P, 'knowledge', 'web', 'selectors'); fs.mkdirSync(path.join(SEL, 'pages'), { recursive: true });
fs.writeFileSync(path.join(SEL, '_index.json'), JSON.stringify({ schema: 'qa-selectors/v1', alias: 'ZZ_WEBSELF', platform: 'web', call_rules: [], ui_patterns: {}, flows: {}, known_issues: [] }));
fs.writeFileSync(path.join(SEL, 'pages', 'px.json'), JSON.stringify({ _key: 'px', paths: ['/x'], elements: { gone: { target: { text: 'VERIFIED-GONE' }, confidence: 'verified', verified_runs: ['r1'] } } }));
const nav = (id, p) => ({ id, tcStep: 'pre', action: 'navigate', target: { path: p } });
const click = (id, text, extra = {}) => ({ id, tcStep: 1, action: 'click', target: { text }, ...extra });
const tc = (id, steps, extra = {}) => ({ id, title: id, priority: 'P1', roles: ['owner'], depends_on: [], expected: ['[UI] x'], steps, ...extra });
const ck = e => ({ check: [{ assert: 'text_visible', expected: e }] });
const plan = { schema: 'qa-plan/v1', platform: 'web', feature: 'webdemo', role: 'owner', mode: 'full', approval_granularity: 'plan', source: { testcases: 'x' },
  blocked: [{ id: 'WEB-BLK-001', title: 'draft', reason: 'Status TC "Draft"' }], not_in_scope: [{ id: 'WEB-NIS-001', title: 'agent', reason: 'role agent' }],
  testcases: [
    tc('WEB-OK-001', [nav('N', '/a'), click('S1', 'Simpan', ck('Berhasil'))]),
    tc('WEB-NOCHK-001', [nav('N', '/a'), click('S1', 'Simpan')]),
    tc('WEB-PROD-001', [nav('N', '/a'), click('S1', 'Simpan', ck('FAILME'))]),
    tc('WEB-DEP-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { depends_on: ['WEB-PROD-001'] }),
    tc('WEB-SEL-001', [nav('N', '/b'), click('S1', 'MISSING', ck('ok'))]),
    tc('WEB-SEL-002', [nav('N', '/b'), click('S1', 'AMBIG', ck('ok'))]),
    tc('WEB-SEL-003', [nav('N', '/b'), click('S1', 'MISSING', ck('ok'))]),
    tc('WEB-SEL-004', [nav('N', '/b'), click('S1', 'Simpan', ck('ok'))]),
    tc('WEB-OTHER-001', [nav('N', '/c'), click('S1', 'Simpan', ck('ok'))]),
    tc('WEB-UIC-001', [nav('N', '/x'), click('S1', 'VERIFIED-GONE', ck('ok'))]),
    tc('WEB-OPT-001', [nav('N', '/a'), click('S0', 'MISSING', { optional: true }), click('S1', 'Simpan', ck('ok'))]),
    tc('WEB-VIO-001', [nav('N', '/a'), click('S1', 'VIOLATE', ck('ok'))]),
    tc('WEB-SELP-001', [nav('N', '/a'), { id: 'S1', tcStep: 1, action: 'fill', target: { selector: 'input.nama' }, value: 'v', check: [{ assert: 'text_visible', expected: 'ok' }] }]),
    tc('WEB-PART-001', [nav('N', '/a'), click('S1', 'PARTIAL', ck('ok'))], { layers_not_in_scope: ['DB'] }),
  ] };
const planFile = path.join(F, 'plans', 'webdemo.web.owner.plan.json'); fs.writeFileSync(planFile, JSON.stringify(plan, null, 2));
const run = (extraEnv, ts, extraArgs = [], pf = planFile) => spawnSync('node', [path.join(here, '../runner/run_plan.mjs'), pf, ...extraArgs], { cwd: ROOT, encoding: 'utf8',
  env: { ...process.env, QA_ACTIVE_PROFILE: 'ZZ_WEBSELF', QA_WORKSPACE_ROOT: ROOT, QA_BROWSER_MCP_SERVER: path.join(here, 'fake-mcp.mjs'), FAKE_TS: ts, ...extraEnv } });
const rd = ts => path.join(F, 'runs', `run_webdemo_${ts}`);
const res = ts => Object.fromEntries(JSON.parse(fs.readFileSync(path.join(rd(ts), 'runner_results.json'), 'utf8')).testcases.map(x => [x.id, x]));
const tri = ts => JSON.parse(fs.readFileSync(path.join(rd(ts), 'triage.json'), 'utf8'));
const calls = ts => { const f = path.join(rd(ts), 'fake_calls.jsonl'); return fs.existsSync(f) ? fs.readFileSync(f, 'utf8').trim().split('\n').filter(Boolean).map(l => JSON.parse(l)) : []; };
const r1 = run({}, '20261201_010101'); if (r1.status !== 0) console.log(r1.stdout.slice(-2000), r1.stderr.slice(-2000));
const st = res('20261201_010101'); const T = tri('20261201_010101'); const C = calls('20261201_010101');
ok(st['WEB-OK-001'].status === 'PASSED', 'runner web: TC lolos dengan check -> PASSED');
ok(st['WEB-NOCHK-001'].status === 'PASSED (LOW CONFIDENCE)', 'runner web: TC tanpa check -> PASSED (LOW CONFIDENCE)');
ok(st['WEB-PROD-001'].status === 'FAILED' && st['WEB-PROD-001'].triage.category === 'product' && st['WEB-PROD-001'].failure_category === 'product', 'runner web: assertion gagal -> FAILED [product]');
ok(st['WEB-DEP-001'].status === 'BLOCKED' && st['WEB-DEP-001'].triage.category === 'data', 'runner web: dependency di run ini FAILED -> BLOCKED [data]');
ok(['WEB-SEL-001', 'WEB-SEL-002', 'WEB-SEL-003'].every(id => st[id].status === 'BLOCKED' && st[id].triage.category === 'selector' && st[id].failure_category === 'script'), 'runner web: target tidak ditemukan/ambigu -> BLOCKED [selector], runner lanjut');
ok(st['WEB-SEL-004'].status === 'BLOCKED' && st['WEB-SEL-004'].triage.breaker && !C.some(c => c.tcId === 'WEB-SEL-004'), 'runner web: pemutus beruntun (3x selector di /b) -> TC berikutnya di /b tidak dijalankan');
ok(st['WEB-OTHER-001'].status === 'PASSED', 'runner web: halaman lain tetap dijalankan setelah pemutus aktif');
ok(st['WEB-UIC-001'].status === 'BLOCKED' && st['WEB-UIC-001'].triage.category === 'ui-change-or-defect', 'runner web: target VERIFIED di registry hilang -> [ui-change-or-defect]');
ok(st['WEB-OPT-001'].status === 'PASSED' && /opsional/.test(st['WEB-OPT-001'].notes.join(' ')), 'runner web: langkah opsional gagal dilewati + dicatat');
ok(st['WEB-VIO-001'].status === 'BLOCKED' && st['WEB-VIO-001'].triage.category === 'guard', 'runner web: PLAN_VIOLATION -> BLOCKED [guard]');
ok(st['WEB-SELP-001'].status === 'PASSED' && C.some(c => c.tcId === 'WEB-SELP-001' && c.selector === 'input.nama' && !c.target), 'runner web: target ber-selector dikirim sebagai parameter selector tingkat atas');
ok(st['WEB-PART-001'].status === 'PARTIAL TEST WITH REASON' && /NOT IN SCOPE/.test(st['WEB-PART-001'].notes.join(' ')), 'runner web: mutasi diblokir mode -> PARTIAL; layer DB NOT IN SCOPE dicatat');
ok(st['WEB-BLK-001'].status === 'BLOCKED' && st['WEB-NIS-001'].status === 'NOT IN SCOPE', 'runner web: TC belum siap -> BLOCKED, role lain -> NOT IN SCOPE');
ok(T.counts.selector === 4 && T.counts['ui-change-or-defect'] === 1 && T.counts.product === 1 && T.counts.guard === 1 && T.explore_targets.length === 3 && T.rerun_only.includes('WEB-SEL-004'),
  `triase: kategori terhitung, target eksplorasi unik, run ulang mencakup TC pemutus (${JSON.stringify(T.counts)}, targets ${T.explore_targets.length})`);
ok(/--only/.test(T.rerun_command || '') && fs.existsSync(path.join(rd('20261201_010101'), 'triage.md')), 'triase: triage.md + perintah run ulang --only');
const recorded = JSON.parse(fs.readFileSync(path.join(rd('20261201_010101'), 'run_results.json'), 'utf8')).results;
ok(recorded.length === Object.keys(st).length - 2 && recorded.every(x => x.status) && !recorded.some(x => ['WEB-BLK-001', 'WEB-NIS-001'].includes(x.tcId)), 'runner web: setiap TC plan dicatat lewat qa_record_result; TC blocked/role lain diambil laporan dari plan_snapshot');
const idx = JSON.parse(fs.readFileSync(path.join(F, 'runs', 'index.json'), 'utf8')).runs.find(x => x.run_id === 'run_webdemo_20261201_010101');
ok(idx && idx.triage && idx.triage.selector === 4 && idx.executor === 'web-plan-runner', 'runner web: runs/index.json memuat ringkasan + hitungan triase');
run({}, '20261201_020202', ['--only', 'WEB-OK-001,WEB-SEL-001']); const st2 = res('20261201_020202');
ok(Object.keys(st2).sort().join(',') === 'WEB-OK-001,WEB-SEL-001', 'runner web: --only hanya menjalankan & mencatat TC yang diminta (TC lain tidak ditimpa)');
run({ FAKE_PLAN_REJECT: '1' }, '20261201_030303'); const st3 = res('20261201_030303');
ok(Object.values(st3).filter(x => !['WEB-BLK-001', 'WEB-NIS-001'].includes(x.id)).every(x => x.status === 'BLOCKED' && x.failure_category === 'environment') && !calls('20261201_030303').some(c => c.tool === 'action'),
  'runner web: plan belum disetujui -> tidak ada aksi, semua TC BLOCKED');
const crashPlan = { ...plan, testcases: [tc('WEB-OK-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))]), tc('WEB-CRASH-001', [nav('N', '/a'), click('S1', 'CRASH')]), tc('WEB-AFTER-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))])] };
const cpf = path.join(F, 'plans', 'webcrash.web.owner.plan.json'); fs.writeFileSync(cpf, JSON.stringify(crashPlan));
run({}, '20261201_040404', [], cpf);
const d4 = fs.readdirSync(path.join(F, 'runs')).filter(x => x.includes('INCOMPLETE'));
const st4 = d4.length ? Object.fromEntries(JSON.parse(fs.readFileSync(path.join(F, 'runs', d4[0], 'runner_results.json'), 'utf8')).testcases.map(x => [x.id, x])) : {};
ok(st4['WEB-OK-001']?.status === 'PASSED' && st4['WEB-CRASH-001']?.triage?.category === 'environment' && st4['WEB-AFTER-001']?.status === 'BLOCKED', 'runner web: sesi browser putus -> TC itu [environment], sisa TC BLOCKED, hasil tetap ditulis');
// ---- wave & gate W0 (D-031) ----
const wavePlan = { ...plan, blocked: [], not_in_scope: [], layers: ['ui', 'db'], testcases: [
  tc('WEB-W1-002', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { wave: 'W1', order: 4 }),
  tc('WEB-W0-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { wave: 'W0', order: 1 }),
  tc('WEB-W0-002', [nav('N', '/a'), click('S1', 'Simpan', ck('FAILME'))], { wave: 'W0', order: 2 }),
  tc('WEB-W1-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { wave: 'W1', order: 3, layers_selected_not_run: ['DB'] }),
] };
const wpf = path.join(F, 'plans', 'webwave.web.owner.plan.json'); fs.writeFileSync(wpf, JSON.stringify(wavePlan));
run({}, '20261201_050505', [], wpf); const w1 = res('20261201_050505'); const wr = JSON.parse(fs.readFileSync(path.join(rd('20261201_050505'), 'runner_results.json'), 'utf8'));
ok(wr.testcases.map(x => x.id).join(',') === 'WEB-W0-001,WEB-W0-002,WEB-W1-001,WEB-W1-002', 'runner web: TC diurutkan sesuai order rencana eksekusi');
ok(w1['WEB-W0-002'].status === 'FAILED' && w1['WEB-W1-001'].status === 'BLOCKED' && w1['WEB-W1-001'].triage.category === 'gate' && !calls('20261201_050505').some(c => c.tcId === 'WEB-W1-001'),
  'runner web: smoke W0 FAILED product -> wave berikutnya BLOCKED [gate] tanpa dijalankan');
ok(wr.waves && wr.waves.gate.tripped && wr.waves.gate.failed.join() === 'WEB-W0-002' && wr.waves.per_wave.W1.blocked === 2, 'runner web: ringkasan per wave + hasil gate di runner_results.json');
ok(JSON.parse(fs.readFileSync(path.join(rd('20261201_050505'), 'triage.json'), 'utf8')).counts.gate === 2, 'triase: kategori gate terhitung');
run({}, '20261201_060606', ['--continue-on-gate-fail'], wpf); const w2 = res('20261201_060606');
ok(w2['WEB-W1-002'].status === 'PASSED' && w2['WEB-W1-001'].status === 'PARTIAL TEST WITH REASON' && /Layer DB dipilih/.test(w2['WEB-W1-001'].notes.join(' ')),
  'runner web: --continue-on-gate-fail melanjutkan; layer DB dipilih tapi tidak diverifikasi -> PARTIAL');
run({}, '20261201_070707', ['--wave', 'W1'], wpf); const w3 = res('20261201_070707');
ok(Object.keys(w3).sort().join(',') === 'WEB-W1-001,WEB-W1-002', 'runner web: --wave W1 hanya menjalankan wave itu (tanpa gate)');
// ---- lease akun & pencatatan kuota (CS-32) ----
const resPlan = { ...plan, blocked: [], not_in_scope: [], testcases: [tc('WEB-RES-001', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { resources: 'otp:1@owner; wd:2@owner' }),
  tc('WEB-RES-002', [nav('N', '/b'), click('S1', 'MISSING', ck('ok'))], { resources: 'otp:1@owner' })] };
const rpf = path.join(F, 'plans', 'webres.web.owner.plan.json'); fs.writeFileSync(rpf, JSON.stringify(resPlan));
run({}, '20261201_080808', [], rpf);
const ledger = fs.readFileSync(path.join(F, 'runs', 'resource_usage.jsonl'), 'utf8').trim().split('\n').map(l => JSON.parse(l));
ok(ledger.length === 2 && ledger.every(u => u.account === 'OWNER_1' && u.tc === 'WEB-RES-001' && u.source === 'runner'), 'runner web: kuota TC yang dijalankan dicatat (TC BLOCKED tidak dihitung)');
ok(!fs.existsSync(path.join(P, '.locks', 'OWNER_1.json')), 'runner web: lease akun dilepas di akhir run');
fs.mkdirSync(path.join(P, '.locks'), { recursive: true });
fs.writeFileSync(path.join(P, '.locks', 'OWNER_1.json'), JSON.stringify({ account: 'OWNER_1', owner: 'qa@lain', host: require_os().hostname(), pid: process.pid, feature: 'lain', plan: 'x', since: new Date().toISOString(), ttl_min: 60 }));
run({}, '20261201_090909', [], rpf); const rr = JSON.parse(fs.readFileSync(path.join(rd('20261201_090909'), 'runner_results.json'), 'utf8'));
ok(/sedang dipakai run lain/.test(rr.error || '') && rr.testcases.every(x => x.status === 'BLOCKED'), 'runner web: akun dipegang run lain yang masih hidup -> run berhenti, TC BLOCKED');
fs.rmSync(path.join(P, '.locks'), { recursive: true, force: true });
// ---- langkah manual & mutasi diblokir (persetujuan "Dibatasi") ----
const fin = { mutation: { category: 'financial' } };
const manPlan = { ...plan, feature: 'webman', blocked: [], not_in_scope: [], testcases: [
  tc('WEB-MB-001', [nav('N', '/a'), click('S1', 'PARTIAL', fin), { id: 'S2', tcStep: 2, manual: 'isi OTP dari WhatsApp', action: 'click', target: { text: 'Simpan' } }, click('S3', 'MISSING', ck('FAILME'))], { resources: 'wd:1@owner' }),
  tc('WEB-MAN-001', [nav('N', '/a'), click('S1', 'Simpan', fin), { id: 'S2', tcStep: 2, manual: 'isi OTP dari WhatsApp', action: 'click', target: { text: 'Simpan' }, ...ck('ok') }], { resources: 'otp:1@owner' })] };
manPlan.login = { username: 'input:not([type=password]):visible' };
const mpf = path.join(F, 'plans', 'webman.web.owner.plan.json'); fs.writeFileSync(mpf, JSON.stringify(manPlan));
const before = fs.readFileSync(path.join(F, 'runs', 'resource_usage.jsonl'), 'utf8').trim().split('\n').length;
run({ FAKE_MANUAL_CONFIRM: '1' }, '20261201_101010', [], mpf);
const mres = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_webman_20261201_101010', 'runner_results.json'), 'utf8')).testcases.map(x => [x.id, x]));
ok(mres['WEB-MB-001'].status === 'PARTIAL TEST WITH REASON' && /dilewati: mutasi S1/.test(mres['WEB-MB-001'].notes.join(' ')) && /bergantung|diteruskan/.test(mres['WEB-MB-001'].notes.join(' ')),
  'runner web: mutasi diblokir -> langkah manual dilewati, kegagalan sesudahnya = PARTIAL (bukan FAILED/BLOCKED)');
ok(mres['WEB-MAN-001'].status === 'PASSED' && /MANUAL/.test(mres['WEB-MAN-001'].notes.join(' ')), 'runner web: manual tanpa catatan QA + check sesudahnya -> PASSED (D-048)');
run({ FAKE_MANUAL_CONFIRM: 'OTP masuk terlambat 2 menit' }, '20261201_121212', ['--only', 'WEB-MAN-001'], mpf);
const mN = JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_webman_20261201_121212', 'runner_results.json'), 'utf8')).testcases.find(x => x.id === 'WEB-MAN-001');
ok(mN.status === 'PASSED (LOW CONFIDENCE)' && /Catatan QA/.test(mN.notes.join(' ')), 'runner web: QA memberi catatan di langkah manual -> LOW CONFIDENCE + catatan');
run({ FAKE_MANUAL_CONFIRM: 'gagal OTP tidak terkirim' }, '20261201_131313', ['--only', 'WEB-MAN-001'], mpf);
const mF = JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_webman_20261201_131313', 'runner_results.json'), 'utf8')).testcases.find(x => x.id === 'WEB-MAN-001');
ok(mF.status === 'FAILED' && mF.failure_category === 'product' && /OTP tidak terkirim/.test(mF.notes.join(' ')), 'runner web: QA menjawab "gagal" -> FAILED [product] dengan alasan');
const after = fs.readFileSync(path.join(F, 'runs', 'resource_usage.jsonl'), 'utf8').trim().split('\n').map(l => JSON.parse(l)).slice(before).filter(u => /101010/.test(u.run || ''));
ok(after.length === 1 && after[0].tc === 'WEB-MAN-001', 'runner web: TC yang mutasi pertamanya diblokir tidak memakai kuota');
ok(fs.readFileSync(path.join(F, 'runs', 'run_webman_20261201_101010', 'fake_calls.jsonl'), 'utf8').trim().split('\n').map(l => JSON.parse(l)).some(c => c.tool === 'login' && c.usernameSelector === 'input:not([type=password]):visible'), 'runner web: selector form login dari plan.login diteruskan ke qa_login_role');
run({}, '20261201_111111', ['--only', 'WEB-MAN-001'], mpf);
const mres2 = JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_webman_20261201_111111', 'runner_results.json'), 'utf8')).testcases.find(x => x.id === 'WEB-MAN-001');
ok(mres2.status === 'BLOCKED' && mres2.triage.category === 'environment', 'runner web: langkah manual tanpa terminal interaktif -> BLOCKED [environment], bukan FAILED');
// ---- rantai state (D-049) ----
const chPlan = { ...plan, feature: 'webchain', blocked: [], not_in_scope: [], testcases: [
  tc('WEB-CH-001', [nav('N', '/a'), click('S1', 'Simpan', ck('FAILME'))], { chain: { name: 'S1', pos: 1 } }),
  tc('WEB-CH-002', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))], { chain: { name: 'S1', pos: 2 } }),
  tc('WEB-CH-003', [nav('N', '/a'), click('S1', 'Simpan', ck('ok'))])] };
const chpf = path.join(F, 'plans', 'webchain.web.owner.plan.json'); fs.writeFileSync(chpf, JSON.stringify(chPlan));
run({}, '20261201_141414', [], chpf);
const chr = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(F, 'runs', 'run_webchain_20261201_141414', 'runner_results.json'), 'utf8')).testcases.map(x => [x.id, x]));
ok(chr['WEB-CH-001'].status === 'FAILED' && chr['WEB-CH-002'].status === 'BLOCKED' && /rantai state "S1" terputus/.test(chr['WEB-CH-002'].notes.join(' ')) && chr['WEB-CH-003'].status === 'PASSED',
  'runner web: anggota rantai sebelumnya gagal -> anggota berikutnya BLOCKED [data], TC lain tetap jalan');
fs.rmSync(P, { recursive: true, force: true });
console.log(`\n${pass} PASS, ${failN} FAIL`); process.exit(failN ? 1 : 0);
