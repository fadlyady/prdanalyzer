/**
 * Self-test browser-qa-guard tanpa Chrome: (1) protokol MCP (tools, policy, domain reject sebelum launch)
 * (2) MutationGuard browser (klasifikasi selector + teks elemen, link navigasi, TAG, external, finansial)
 * (3) DomainGuard (allowlist .env, deny production, target tidak auto-allow).
 * Jalankan: npm run selftest
 */
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { MutationGuard, DomainGuard, classify } from '../src/guards.js';
import { ApprovalBroker } from '../src/approval.js';
import { PlanLock, validatePlan } from '../src/plan-lock.js';

const here = path.dirname(fileURLToPath(import.meta.url));
let pass = 0, failN = 0; const ok = (c, m) => { c ? pass++ : failN++; console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); };

// ---- 1. MCP protocol ----
const client = new Client({ name: 'selftest', version: '1.0.0' });
await client.connect(new StdioClientTransport({ command: 'node', args: [path.join(here, '../src/index.js')] }));
const { tools } = await client.listTools(); ok(tools.length === 19, `listTools = ${tools.length} tools`);
const raw = async (name, args = {}) => (await client.callTool({ name, arguments: args }));
const call = async (name, args = {}) => JSON.parse((await raw(name, args)).content[0].text);
ok((await call('qa_set_mutation_permission')).status === 'CURRENT_POLICY', 'tanpa argumen -> baca policy');
const p0 = await call('qa_set_mutation_permission', { allow_mutation: false }); ok(p0.mode === 'safe' && p0.legacyMode === 'SAFE_MODE_ACTIVE', 'legacy allow_mutation=false -> safe');
const rj = await raw('qa_init_browser', { targetUrl: 'https://example-production-host.invalid/', autoLaunch: false });
ok(rj.isError && /DOMAIN_GUARD_REJECT/.test(rj.content[0].text), 'init ke host di luar allowlist ditolak sebelum launch');
ok((await call('qa_get_mutation_ledger')).executed === 0, 'ledger kosong');
const up = await call('qa_set_mutation_permission', { mode: 'full' }); ok(up.status === 'PLAN_REQUIRED' && up.mode === 'safe', 'AI menaikkan mode ke full tanpa plan disetujui -> PLAN_REQUIRED, tetap safe');
const up2 = await call('qa_set_mutation_permission', { allow_mutation: true, confirmed_by: 'user bilang ya' }); ok(up2.status === 'PLAN_REQUIRED', 'confirmed_by teks dari AI bukan persetujuan sah (izin = persetujuan plan)');
const lp = await raw('qa_load_plan', { planPath: 'tidak-ada.plan.json' }); ok(lp.isError && /PLAN_REJECTED/.test(lp.content[0].text), 'plan tidak ada/tidak disetujui -> ditolak');
ok((await call('qa_plan_status')).status === 'NO_PLAN', 'status plan tanpa plan');
await client.close();

// ---- 2. MutationGuard browser ----
const g = new MutationGuard({});
ok(g.evaluateAction('click', '#btn-delete', '', false, { text: 'Hapus' }).blocked, 'safe: klik Hapus diblokir');
ok(!g.evaluateAction('fill', 'input[name=name]', 'Tambah produk baru').blocked, 'safe: fill dengan kata "Tambah" bukan mutasi');
ok(g.evaluateAction('click', '#x', '', false, { text: 'Simpan' }).blocked, 'safe: teks elemen "Simpan" terdeteksi walau selector netral');
ok(!g.evaluateAction('click', 'a.sidebar', '', false, { text: 'Kirim broadcast', isLink: true }).blocked, 'link navigasi "Kirim broadcast" bukan mutasi');
ok(g.evaluateAction('press', 'input#q', 'Enter', false, { inForm: true }).blocked, 'safe: Enter di dalam form = submit diblokir');
ok(!g.evaluateAction('press', 'input#q', 'Tab', false, { inForm: true }).blocked, 'Tab bukan mutasi');
g.setPermission(true, 'selftest', { tag: 'QAAUTO-B1' });
ok(g.mode === 'full', 'legacy true -> full');
ok(!g.evaluateAction('click', '#add', '', false, { text: 'Tambah' }).blocked, 'full: create jalan');
ok(g.evaluateAction('click', '#del', '', false, { text: 'Hapus', ctx: 'Label Prioritas  Hapus' }).blocked, 'full: hapus baris tanpa TAG diblokir');
ok(!g.evaluateAction('click', '#del', '', false, { text: 'Hapus', ctx: 'QAAUTO-B1 label  Hapus' }).blocked, 'full: hapus baris ber-TAG jalan');
ok(g.evaluateAction('click', '#send', '', false, { text: 'Kirim' }).blocked, 'full: kirim (external) diblokir');
ok(g.evaluateAction('click', '#pay', '', false, { text: 'Top Up' }).blocked, 'full: top up (finansial) diblokir');
ok(g.evaluateAction('click', '#x', '', false, { text: 'Keluar' }).blocked, 'logout tanpa penanda diblokir');
ok(classify('btn-hapus-pesan').category === 'delete' && classify('Edit balasan cepat').category === 'update', 'klasifikasi kategori');

// ---- 2b. Celah lama yang kini tertutup ----
const s0 = new MutationGuard({});
ok(s0.evaluateAction('click', '[data-testid="row-3-action-2"]', '', false, { text: '', hint: 'Hapus baris icon trash' }).blocked, 'safe: tombol ikon hapus (aria-label/kelas ikon) diblokir');
ok(s0.evaluateAction('click', 'text=Simpan', '', false, { text: 'Simpan' }, { mutationType: 'navigation' }).blocked, 'safe: "Simpan" + mutationType navigation tanpa izin -> tetap diblokir');
ok(!s0.evaluateAction('click', 'text=Tambah', '', false, { text: 'Tambah' }, { mutationType: 'navigation', allowNavigationOverride: true }).blocked, 'navigation override sah (plan/network guard) -> tombol pembuka form jalan');
ok(s0.evaluateAction('select', '#status-row-3', 'Nonaktif', false, { text: '', inRow: true }).blocked, 'safe: select status di baris tabel diblokir');
ok(!s0.evaluateAction('select', '#filter-status', 'Inactive', false, { text: '', inRow: false }).blocked, 'safe: select filter di toolbar tetap boleh (baca saja)');
ok(s0.evaluateAction('press', 'tr.selected', 'Delete', false, { text: 'Contoh A', editable: false }).blocked, 'safe: tombol Delete di luar field diblokir');
ok(!s0.evaluateAction('press', 'input#q', 'Backspace', false, { text: '', editable: true }).blocked, 'Backspace di dalam field bukan mutasi');
ok(s0.evaluateAction('click', '#cta', '', false, { text: 'Hapus permanen seluruh data pelanggan yang dipilih dari sistem sekarang', tag: 'button', role: 'button' }).blocked, 'safe: tombol berteks panjang tetap diklasifikasi');
ok(s0.evaluateAction('check', '#sw', '', false, { text: '', role: 'switch' }).blocked, 'safe: toggle switch = ubah status diblokir');
ok(!s0.evaluateAction('check', '#row-cb', '', false, { text: '', inRow: true }).blocked, 'centang checkbox baris (pilih) bukan mutasi');
// ---- 2c. Mode ask + persetujuan ----
const ga = new MutationGuard({}); ga.setMode('ask', { tag: 'QAAUTO-AB' });
const r1 = ga.evaluateAction('click', '#x', '', false, { text: 'Simpan' }); ok(r1.blocked && r1.approvalRequired, 'ask: Simpan menunggu persetujuan');
ok(!ga.evaluateAction('click', '#x', '', false, { text: 'Simpan' }, { approval: { granted: true } }).blocked, 'ask: setelah disetujui -> jalan');
ok(ga.evaluateAction('click', '#pay', '', false, { text: 'Bayar' }, { approval: { granted: true } }).blocked, 'ask: finansial tidak bisa disetujui');
const fake = d => ({ name: 'fake', available: () => ({ ok: true }), ask: async () => ({ choice: d }) });
ok((await new ApprovalBroker({}, fake('approve')).request({ kind: 'action', options: ['approve', 'reject'] })).approved, 'broker: user setuju -> approved');
ok(!(await new ApprovalBroker({}, fake('reject')).request({ kind: 'action', options: ['approve', 'reject'] })).approved, 'broker: user tolak -> ditolak');
ok(!(await new ApprovalBroker({}, { name: 't', available: () => ({ ok: true }), ask: async () => ({ timeout: true }) }).request({ kind: 'x' })).approved, 'broker: timeout -> ditolak');
ok(!(await new ApprovalBroker({}, fake('approve_untagged')).request({ kind: 'action', options: ['approve', 'reject'] })).approved, 'broker: pilihan di luar opsi -> ditolak');
// ---- 2d. Kunci plan ----
const plan = { schema: 'qa-plan/v1', platform: 'web', feature: 'zz', role: 'owner', mode: 'ask', approval_granularity: 'tc',
  testcases: [{ id: 'WEB-ZZ-001', title: 't', priority: 'P1', steps: [
    { id: 'S1', action: 'navigate', target: { path: '/pelanggan' } },
    { id: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Contoh A' },
    { id: 'S3', action: 'click', target: { role: 'button', name: 'Simpan' }, mutation: { category: 'create' } }] }],
  charters: [{ id: 'CH-1', title: 'escape', allowed_actions: ['keyboard', 'click'] }] };
ok(validatePlan(plan).length === 0, 'plan contoh valid');
ok(validatePlan({ ...plan, testcases: [{ id: 'A', steps: [{ id: 'S1', action: 'TODO' }] }] }).length > 0, 'plan dengan action TODO ditolak validasi');
const pl = new PlanLock({ plan, approval: { approved_by: 'u' }, sha: 'x', file: '/tmp/zz.plan.json' });
ok(!pl.check({ tcId: 'WEB-ZZ-999', stepId: 'S1', action: 'click' }).ok, 'plan: TC di luar plan -> PLAN_VIOLATION');
ok(pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S1', action: 'navigate', path: '/pelanggan' }).ok, 'plan: navigate sesuai plan');
pl.mark('WEB-ZZ-001', 'S1', 'executed');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'click', el: { placeholder: 'Cari nama' } }).ok, 'plan: aksi berbeda dari plan -> violation');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', el: { text: 'Kolom lain', placeholder: 'Email' } }).ok, 'plan: target berbeda -> violation');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Data lain' }).ok, 'plan: nilai fill berbeda dari plan -> violation (kunci nilai)');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' } }).ok, 'plan: fill tanpa nilai padahal plan mengunci nilai -> violation');
ok(pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Contoh A' }).ok, 'plan: fill target & nilai sesuai');
const und = pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Contoh A', detectedCategory: 'delete' });
ok(und.ok && und.undeclaredDetected === 'delete' && und.warnings.some(w => w.code === 'CATEGORY_MISMATCH'), 'plan (otoritas): terbaca delete tapi tidak dideklarasikan -> peringatan, jalan tanpa jendela mutasi');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Contoh A', detectedCategory: 'external' }).ok, 'plan: kategori keras (external) tidak dideklarasikan -> violation');
const plOld = new PlanLock({ plan: { ...plan, authority: false }, approval: { approved_by: 'u' }, sha: 'x', file: '/tmp/zz.plan.json' });
ok(!plOld.check({ tcId: 'WEB-ZZ-001', stepId: 'S2', action: 'fill', target: { placeholder: 'Cari nama' }, value: 'Contoh A', detectedCategory: 'delete' }).ok, 'plan authority:false -> perilaku lama (violation)');
ok(pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S3', action: 'click', el: { text: 'Simpan' }, detectedCategory: 'create' }).ok, 'plan: mutasi yang dideklarasikan -> lolos (lanjut persetujuan)');
const hi = pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S3', action: 'click', el: { text: 'Hapus Simpan' }, detectedCategory: 'delete' });
ok(hi.ok && hi.warnings.length, 'plan (otoritas): terbaca lebih berisiko dari deklarasi (bukan kategori keras) -> peringatan, kategori plan dipakai');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S3', action: 'click', el: { text: 'Bayar Simpan' }, detectedCategory: 'financial' }).ok, 'plan: terbaca finansial padahal deklarasi create -> violation');
pl.mark('WEB-ZZ-001', 'S3', 'executed');
ok(!pl.check({ tcId: 'WEB-ZZ-001', stepId: 'S1', action: 'navigate', path: '/pelanggan' }).ok, 'plan: urutan mundur -> violation');
ok(!pl.check({ tcId: 'CH-1', action: 'click', detectedCategory: 'create' }).ok, 'plan: charter tidak boleh memutasi');
ok(pl.conformance().violationCount >= 6 && pl.conformance().valid === false, 'conformance mencatat pelanggaran');

// ---- 3. DomainGuard ----
const d = new DomainGuard({ E2E_BASE_URL_STAGING: 'https://stag-dashboard.example.com', QA_STAGING_HOSTS: 'staging.example.com', QA_PROD_HOSTS_DENY: 'dashboard.example.com,*.prod.example.com' });
ok(d.check('https://stag-dashboard.example.com/inbox').ok, 'host dari E2E_BASE_URL_STAGING diizinkan');
ok(d.check('https://api.staging.example.com').ok, 'subdomain staging diizinkan');
ok(!d.check('https://dashboard.example.com').ok, 'host production (deny) ditolak');
ok(!d.check('https://x.prod.example.com').ok, 'wildcard deny ditolak');
d.setTargetUrl('https://evil.example.com'); ok(!d.isUrlAllowed('https://evil.example.com'), 'target URL tidak auto-masuk allowlist');
ok(!new DomainGuard({}).check('https://stag.example.com').ok, 'allowlist kosong -> tolak dengan instruksi konfigurasi');

console.log(`\n${pass} PASS, ${failN} FAIL`); process.exit(failN ? 1 : 0);
