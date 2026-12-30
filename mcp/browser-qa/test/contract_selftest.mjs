/**
 * Self-test "plan sebagai kontrak" (2026-12-01) tanpa Chrome:
 *  audit berantai hash, rujukan data ({{TAG}}/{{secret:}}/{{date:}}), penerima dari .secrets, record plan pengganti TAG,
 *  finansial lewat centang persetujuan, kunci nilai & selector di plan-lock, persetujuan terikat app, langkah opsional.
 * Jalankan: node test/contract_selftest.mjs
 */
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
import { ChainLog, verifyChain, resolveRefs, resolveDate, secretItems, logValue, canon, chainEntry } from '../src/audit.js';
import { MutationGuard } from '../src/guards.js';
import { PlanLock, loadApprovedPlan, signApproval, sha256File, approvalPath, hostSha } from '../src/plan-lock.js';
import { extractId } from '../src/network-guard.js';

let pass = 0, failN = 0; const ok = (c, m) => { c ? pass++ : failN++; console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'qa-contract-'));

// ---- audit berantai ----
const f = path.join(tmp, 'actions.jsonl');
const log = new ChainLog(f); log.append({ a: 1, s: 'Halo 😀 é' }); log.append({ b: [1, { z: 2, y: null }] }); log.append({ c: 'x' });
ok(verifyChain(f).ok && verifyChain(f).chained === 3, 'rantai hash 3 entri valid');
const log2 = new ChainLog(f); log2.append({ d: 4 }); ok(verifyChain(f).ok && verifyChain(f).chained === 4, 'lanjut menulis setelah restart menyambung rantai');
const lines = fs.readFileSync(f, 'utf8').trim().split('\n');
fs.writeFileSync(f, [lines[0], lines[1].replace('"z":2', '"z":3'), ...lines.slice(2)].join('\n') + '\n');
ok(!verifyChain(f).ok && verifyChain(f).brokenAt === 2, 'entri diubah -> rantai putus di baris 2');
fs.writeFileSync(f, [lines[0], ...lines.slice(2)].join('\n') + '\n');
ok(!verifyChain(f).ok, 'entri dihapus -> rantai putus');
ok(canon({ b: 1, a: [2, undefined], c: undefined }) === '{"a":[2,null],"b":1}', 'kanonik: kunci terurut, undefined dibuang');
ok(chainEntry(null, { x: 1 }).prev === 'GENESIS', 'entri pertama prev=GENESIS');

// ---- rujukan data ----
const env = { QA_TEST_RECIPIENTS: '628111111111:Penerima Uji A,628222222222:Penerima Uji B', QA_TEST_RECIPIENT_ALLOWLIST: 'grupQA,628111111111', QA_SAMPLE_CUSTOMER: '628333333333' };
const base = new Date(2026, 10, 30); // 30 Nov 2026
ok(resolveRefs('QAAUTO REC {{TAG}}-S', { tag: 'QAAUTO-1' }).value === 'QAAUTO REC QAAUTO-1-S', '{{TAG}} diresolve');
ok(resolveRefs('{{lit:1}} {{lit:nama}}\n{{lit:2}}', {}).value === '{{1}} {{nama}}\n{{2}}', '{{lit:X}} -> teks literal {{X}} (parameter template WhatsApp)');
const sec = resolveRefs('{{secret:QA_TEST_RECIPIENTS#2.name}}', { env });
ok(sec.value === 'Penerima Uji B' && sec.secret, '{{secret:KEY#2.name}} -> nama item ke-2, ditandai rahasia');
ok(resolveRefs('{{secret:QA_TEST_RECIPIENTS#1.phone}}', { env }).value === '628111111111', '{{secret:KEY#1.phone}} -> nomor');
let threw = false; try { resolveRefs('{{secret:TIDAK_ADA}}', { env }); } catch { threw = true; } ok(threw, 'key .secrets tidak ada -> error (tidak mengetik rujukan mentah)');
ok(resolveDate('+35d|id-long', base) === 'Senin, 4 Januari 2027', '{{date:+35d|id-long}} dari 30 Nov 2026 = Senin, 4 Januari 2027');
ok(resolveDate('+35d|months-ahead', base) === '2', 'months-ahead = 2 klik "bulan berikutnya"');
ok(resolveDate('+35d|months-ahead', new Date(2026, 11, 1)) === '1', 'run 1 Des: months-ahead = 1 (plan tidak terikat bulan)');
ok(resolveDate('+35d', base) === '2027-01-04', 'format iso default');
ok(logValue('{{secret:QA_TEST_RECIPIENTS#1.name}}', 'Penerima Uji A') === '{{secret:QA_TEST_RECIPIENTS#1.name}}', 'log: nilai rahasia ditulis sebagai rujukan');
ok(logValue('Nomor 6281198765432', 'Nomor 6281198765432').includes('******'), 'log: nomor telepon literal disamarkan');
ok(secretItems(env.QA_TEST_RECIPIENTS).length === 2, 'daftar penerima .secrets terbaca');

// ---- policy: penerima dari .secrets, record plan, finansial ----
const g = new MutationGuard(env); g.setMode('full_external', { tag: 'QAAUTO-9' });
ok(!g.evaluateAction('click', '#k', '', false, { text: 'Kirim' }, { screenText: 'Penerima: Penerima Uji B' }).blocked, 'penerima (nama) dari QA_TEST_RECIPIENTS dikenali');
ok(!g.evaluateAction('click', '#k', '', false, { text: 'Kirim' }, { screenText: 'nomor 0822-2222-2222' }).blocked, 'nomor penerima format lokal (08..) dikenali');
ok(g.evaluateAction('click', '#k', '', false, { text: 'Kirim' }, { screenText: 'Penerima: Orang Lain' }).blocked, 'penerima di luar data .secrets -> diblokir');
ok(!g.evaluateAction('click', '#k', '', false, { text: 'Kirim' }, { screenText: 'Form\nPenerima Uji A\n628111111111' }).blocked, 'penerima yang hanya ada di nilai input (ikut screenText) dikenali');
g.setPlanRecords(['QAAUTO REC S1 QAAUTO-9']);
ok(!g.evaluateAction('click', '#s', '', true, { text: 'Simpan' }, { mutationType: 'update', record: 'QAAUTO REC S1 QAAUTO-9', screenText: 'Nama Data\nQAAUTO REC S1 QAAUTO-9', approval: { granted: true } }).blocked, 'update: record plan terlihat di nilai input -> jalan (tanpa jendela TAG)');
ok(g.evaluateAction('click', '#s', '', true, { text: 'Simpan' }, { mutationType: 'update', record: 'QAAUTO REC S1 QAAUTO-9', screenText: 'Data lain', approval: { granted: true } }).blocked, 'update: record plan tidak terlihat -> diblokir');
for (let i = 0; i < 4; i++) g.evaluateAction('click', '#n', '', false, { text: 'Lanjut' });
g.evaluateAction('click', '#gear', '', false, { text: '', ctx: 'QAAUTO REC S1 QAAUTO-9 12 Nov' });
for (let i = 0; i < 3; i++) g.evaluateAction('click', '#n', '', false, { text: 'Lanjut' });
ok(!g.evaluateAction('click', '#s', '', true, { text: 'Simpan' }, { mutationType: 'update', record: 'QAAUTO REC S1 QAAUTO-9', screenText: '', approval: { granted: true } }).blocked, 'update: record terlihat beberapa aksi sebelumnya (baris gear) -> jalan');
ok(g.evaluateAction('click', '#p', '', false, { text: 'Bayar' }).blocked, 'finansial tanpa centang persetujuan -> diblokir');
g.setFinancialApproval(true);
ok(!g.evaluateAction('click', '#p', '', false, { text: 'Bayar' }).blocked, 'finansial dicentang di persetujuan plan -> jalan');

// ---- plan-lock: selector, opsional, persetujuan terikat app ----
const plan = { schema: 'qa-plan/v1', platform: 'web', feature: 'zz', role: 'owner', mode: 'full_external', approval_granularity: 'plan',
  testcases: [{ id: 'WEB-ZZ-002', title: 't', steps: [
    { id: 'S1', action: 'click', target: { selector: '[role="dialog"] button:has-text("Simpan")' }, mutation: { category: 'create' } },
    { id: 'S2', action: 'click', target: { role: 'button', name: 'OK', exact: true }, optional: true },
    { id: 'S3', action: 'fill', target: { placeholder: 'Nama' }, value: '{{secret:QA_TEST_RECIPIENTS#1.name}}', mutation: { category: 'update', record: 'QAAUTO {{TAG}}' } }] }] };
const pl = new PlanLock({ plan, approval: { approved_by: 'u' }, sha: 'x', file: '/tmp/zz.plan.json' });
ok(pl.check({ tcId: 'WEB-ZZ-002', stepId: 'S1', action: 'click', target: { selector: '[role="dialog"] button:has-text("Simpan")' } }).ok, 'selector lewat target.selector diterima (penyebab PLAN_VIOLATION 27 & 30 Nov)');
ok(pl.check({ tcId: 'WEB-ZZ-002', stepId: 'S1', action: 'click', selector: '[role="dialog"] button:has-text("Simpan")' }).ok, 'selector lewat parameter selector diterima');
ok(!pl.check({ tcId: 'WEB-ZZ-002', stepId: 'S1', action: 'click', selector: 'button:has-text("Simpan")' }).ok, 'selector berbeda -> violation');
pl.mark('WEB-ZZ-002', 'S1', 'executed');
ok(pl.check({ tcId: 'WEB-ZZ-002', stepId: 'S3', action: 'fill', target: { placeholder: 'Nama' }, value: '{{secret:QA_TEST_RECIPIENTS#1.name}}' }).ok, 'nilai rujukan rahasia dicocokkan dalam bentuk mentah');
ok(!pl.check({ tcId: 'WEB-ZZ-002', stepId: 'S3', action: 'fill', target: { placeholder: 'Nama' }, value: 'Penerima Uji A' }).ok, 'nilai literal pengganti rujukan -> violation (data di luar plan)');
pl.mark('WEB-ZZ-002', 'S3', 'executed');
const cf = pl.conformance().cases[0];
ok(cf.notExecuted.length === 0 && cf.optionalSkipped.includes('S2'), 'langkah opsional yang dilewati tidak dihitung "tidak dijalankan"');
ok(pl.records().includes('QAAUTO {{TAG}}'), 'record plan terbaca dari mutation.record');

// persetujuan terikat app
const root = path.join(tmp, 'root'); fs.mkdirSync(path.join(root, 'plans'), { recursive: true });
const pf = path.join(root, 'plans', 'zz.plan.json'); fs.writeFileSync(pf, JSON.stringify(plan));
const appr = { plan_file: 'plans/zz.plan.json', plan_sha256: sha256File(pf), decision: 'approved', approved_by: 'u', approved_at: new Date().toISOString(),
  expires_at: new Date(Date.now() + 3600e3).toISOString(), alias: 'APP_A', url_var: 'E2E_BASE_URL_STAGING', base_host_sha: hostSha('https://stag.example.com/x') };
appr.hmac = signApproval(root, appr); fs.writeFileSync(approvalPath(pf), JSON.stringify(appr));
ok(loadApprovedPlan(root, pf, { QA_ACTIVE_PROFILE: 'APP_A', E2E_BASE_URL_STAGING: 'https://stag.example.com' }).ok, 'persetujuan berlaku untuk app yang sama');
ok(!loadApprovedPlan(root, pf, { QA_ACTIVE_PROFILE: 'APP_B', E2E_BASE_URL_STAGING: 'https://stag.example.com' }).ok, 'beda app (alias) -> persetujuan tidak berlaku');
ok(!loadApprovedPlan(root, pf, { QA_ACTIVE_PROFILE: 'APP_A', E2E_BASE_URL_STAGING: 'https://lain.example.com' }).ok, 'host target berubah -> persetujuan tidak berlaku');
const tampered = { ...appr, restricted: true }; fs.writeFileSync(approvalPath(pf), JSON.stringify(tampered));
ok(!loadApprovedPlan(root, pf, { QA_ACTIVE_PROFILE: 'APP_A', E2E_BASE_URL_STAGING: 'https://stag.example.com' }).ok, 'file persetujuan diubah tanpa tanda tangan ulang -> ditolak');
const restricted = { ...appr, restricted: true }; restricted.hmac = signApproval(root, { ...restricted, hmac: undefined });
fs.writeFileSync(approvalPath(pf), JSON.stringify(restricted));
const lr = loadApprovedPlan(root, pf, { QA_ACTIVE_PROFILE: 'APP_A', E2E_BASE_URL_STAGING: 'https://stag.example.com' });
ok(lr.ok && new PlanLock(lr).mode === 'safe', 'user memilih Dibatasi -> mode efektif safe (hanya-baca)');

// ---- network: ID resource ----
ok(extractId('{"data":{"id":"bc-123","name":"x"}}') === 'bc-123' && extractId('{"id":7}') === '7' && extractId('[1,2]') === null, 'ID resource dari respons JSON');

fs.rmSync(tmp, { recursive: true, force: true });
console.log(`\n${pass} PASS, ${failN} FAIL`); process.exit(failN ? 1 : 0);
