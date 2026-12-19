/**
 * E2E "plan sebagai kontrak" dengan Chrome sungguhan + aplikasi tiruan lokal (data sintetis).
 * Butuh Chrome dengan CDP di port 9222 (mis. `chrome --headless=new --remote-debugging-port=9222`) atau Chrome yang bisa
 * diluncurkan guard. Membuat profil sementara E2ECONTRACT di QA_DATA_ROOT sementara (bukan di repo) lalu menghapusnya.
 * Jalankan: node test/e2e_contract.mjs
 */
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os'; import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { signApproval, sha256File, approvalPath, hostSha } from '../src/plan-lock.js';
import { verifyChain } from '../src/audit.js';

const here = path.dirname(fileURLToPath(import.meta.url)); const ROOT = path.resolve(here, '../../..');
const ALIAS = 'E2ECONTRACT'; const PORT = 8765; const BASE = `http://localhost:${PORT}`;
let pass = 0, failN = 0; const ok = (c, m) => { c ? pass++ : failN++; console.log(`${c ? 'PASS' : 'FAIL'}  ${m}`); };
const SECRET_NAME = 'Penerima Uji Satu'; const SECRET_PHONE = '628111222333';

// ---------- aplikasi tiruan ----------
const calls = [];
const page = (title, body, script = '') => `<!doctype html><html><head><title>${title}</title><style>.toast{position:fixed;top:0}</style></head><body>${body}<script>${script}</script></body></html>`;
const toastJs = `function toast(t){const d=document.createElement('div');d.className='toast';d.setAttribute('role','status');d.textContent=t;document.body.appendChild(d);setTimeout(()=>d.remove(),400);}`;
const server = http.createServer((req, res) => {
  const u = new URL(req.url, BASE); let body = ''; req.on('data', c => { body += c; });
  req.on('end', () => {
    const send = (code, html, type = 'text/html') => { res.writeHead(code, { 'content-type': type }); res.end(html); };
    if (u.pathname.startsWith('/api/')) { calls.push(`${req.method} ${u.pathname}`); return send(200, JSON.stringify({ data: { id: `res-${calls.length}` } }), 'application/json'); }
    if (u.pathname === '/login') return send(200, page('Login', `<form onsubmit="event.preventDefault();document.cookie='s=1;path=/';location.href='/app'"><input name="username"><input type="password" name="password"><button type="submit">Masuk</button></form>`));
    if (u.pathname === '/') return send(302, '', 'text/html', res.setHeader('location', '/login'));
    if (u.pathname === '/app') return send(200, page('App', `<h1>Daftar</h1><input placeholder="Cari nama data" oninput="document.querySelectorAll('tbody tr').forEach(r=>r.style.display=r.innerText.includes(this.value)?'':'none')">
      <table><tbody><tr><td>${u.searchParams.get('row') || 'QAAUTO-E2E A'}</td><td><button aria-haspopup="dialog" onclick="document.getElementById('m').hidden=false"></button></td></tr><tr><td>Data Lain</td><td><button aria-haspopup="dialog">x</button></td></tr></tbody></table>
      <div role="dialog" id="m" hidden><a href="/edit">Ubah</a></div>
      <button onclick="fetch('/api/pay',{method:'POST'})">Bayar</button>
      <button onclick="document.getElementById('modal').hidden=false">Buat item</button><div id="modal" hidden><input placeholder="Nama di modal"><button>Selanjutnya</button></div>`));
    if (u.pathname === '/edit') return send(200, page('Edit', `<a href="/app">Kembali</a><input placeholder="Masukkan nama data" value="${u.searchParams.get('name') || 'QAAUTO-E2E A'}"><textarea placeholder="Masukkan catatan"></textarea>
      <button onclick="fetch('/api/items/1',{method:'PUT'}).then(()=>toast('Data berhasil diubah'))">Simpan</button>`,
      `${toastJs};document.querySelector('textarea').addEventListener('input',()=>window.onbeforeunload=e=>{e.preventDefault();e.returnValue='';});`));
    if (u.pathname === '/new') return send(200, page('Baru', `<input placeholder="Masukkan nama data"><label><input type="radio" name="r">Penerima tertentu</label>
      <input placeholder="Masukkan nama penerima"><input type="file" id="f"><button onclick="fetch('/api/items',{method:'POST'}).then(()=>toast('Pesan terkirim'))">Kirim pesan</button>`, toastJs));
    send(404, 'not found');
  });
});
await new Promise(r => server.listen(PORT, r));

// ---------- profil sementara (di QA_DATA_ROOT sementara, tidak pernah di repo) ----------
const DROOT = fs.mkdtempSync(path.join(os.tmpdir(), 'qa-e2e-')); process.env.QA_DATA_ROOT = DROOT;
const secDir = path.join(DROOT, '.secrets'); fs.mkdirSync(secDir, { recursive: true });
const secFile = path.join(secDir, `${ALIAS}.env`);
fs.writeFileSync(secFile, [`E2E_BASE_URL_STAGING=${BASE}`, 'USER_OWNER_1=qa-owner', 'PASS_OWNER_1=rahasia-e2e', `QA_TEST_RECIPIENTS=${SECRET_PHONE}:${SECRET_NAME}`,
  'QA_TEST_RECIPIENT_ALLOWLIST=grupQA', 'QA_MUTATION_MAX=full_external', 'QA_REQUIRE_DATA_TAG=delete,update', 'QA_NETWORK_GUARD=enforce', 'QA_NETWORK_GUARD_POST=enforce',
  'QA_APPROVAL_CHANNEL=none', 'QA_LOGIN_SUCCESS_URL_PATTERN=/app'].join('\n'));
const feat = path.join(DROOT, 'projects', ALIAS, 'features', 'e2e-contract'); fs.mkdirSync(path.join(feat, 'plans'), { recursive: true });
const sup = path.join(feat, 'test-data', 'files'); fs.mkdirSync(sup, { recursive: true }); // file uji fitur (qa-paths.json feature.test_files)
const upFile = path.join(sup, 'e2e_contract_neg.csv'); fs.writeFileSync(upFile, '');
const env = { QA_ACTIVE_PROFILE: ALIAS, QA_DATA_ROOT: DROOT };
// CI tanpa layar: QA_CHROME_PATH + QA_CHROME_EXTRA_ARGS="--headless=new --no-sandbox" (guard meluncurkan & menutup Chrome sendiri)

const S = (id, action, target, extra = {}) => ({ id, action, target, ...extra });
const plan = { schema: 'qa-plan/v1', platform: 'web', feature: 'e2e-contract', role: 'owner', mode: 'full_external', approval_granularity: 'plan',
  testcases: [
    { id: 'WEB-E2E-001', title: 'edit record plan', steps: [S('S1', 'navigate', { path: '/app' }), S('S2', 'fill', { placeholder: 'Cari nama data' }, { value: 'QAAUTO-E2E A' }),
      S('S3', 'click', { selector: 'tbody tr:first-child button[aria-haspopup="dialog"]' }), S('S4', 'click', { role: 'link', name: 'Ubah' }, { mutation: { category: 'update', record: 'QAAUTO-E2E A' } }),
      S('S5', 'fill', { placeholder: 'Masukkan catatan' }, { value: 'catatan {{TAG}}' }),
      S('S6', 'click', { role: 'button', name: 'Simpan' }, { mutation: { category: 'update', record: 'QAAUTO-E2E A', lifecycle: 'scheduled' }, check: [{ assert: 'toast_seen', expected: 'Data berhasil diubah' }] }),
      S('S7', 'click', { role: 'link', name: 'Kembali' })] },
    { id: 'WEB-E2E-002', title: 'record lain', steps: [S('S1', 'navigate', { path: '/edit?name=Data%20Lain' }), S('S2', 'click', { role: 'button', name: 'Simpan' }, { mutation: { category: 'update', record: 'QAAUTO-E2E A' } })] },
    { id: 'WEB-E2E-003', title: 'kirim ke penerima .secrets', steps: [S('S1', 'navigate', { path: '/new' }), S('S2', 'fill', { placeholder: 'Masukkan nama penerima' }, { value: '{{secret:QA_TEST_RECIPIENTS#1.name}}' }),
      S('S3', 'upload', { selector: '#f' }, { value: 'e2e_contract_neg.csv' }), S('S4', 'click', { role: 'button', name: 'Kirim pesan' }, { mutation: { category: 'external', lifecycle: 'sent' } })] },
    { id: 'WEB-E2E-004', title: 'kirim ke penerima di luar data', steps: [S('S1', 'navigate', { path: '/new' }), S('S2', 'fill', { placeholder: 'Masukkan nama penerima' }, { value: 'Orang Asing' }),
      S('S3', 'click', { role: 'button', name: 'Kirim pesan' }, { mutation: { category: 'external' } })] },
    { id: 'WEB-E2E-005', title: 'finansial', steps: [S('S1', 'navigate', { path: '/app' }), S('S2', 'click', { role: 'button', name: 'Bayar' }, { mutation: { category: 'financial' } })] },
  ] };
const pf = path.join(feat, 'plans', 'e2e.web.plan.json');
function approve(extra = {}) {
  fs.writeFileSync(pf, JSON.stringify(plan, null, 2));
  const a = { plan_file: path.relative(ROOT, pf), plan_sha256: sha256File(pf), decision: 'approved', approved_by: 'e2e', approved_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 3600e3).toISOString(), channel: 'test', alias: ALIAS, url_var: 'E2E_BASE_URL_STAGING', base_host_sha: hostSha(BASE), allow_external: true, ...extra };
  a.hmac = signApproval(ROOT, a); fs.writeFileSync(approvalPath(pf), JSON.stringify(a));
}

const client = new Client({ name: 'e2e', version: '1' });
await client.connect(new StdioClientTransport({ command: 'node', args: [path.join(here, '../src/index.js')], env: { ...process.env, ...env } }));
const call = async (n, a = {}) => { const r = await client.callTool({ name: n, arguments: a }); let o; try { o = JSON.parse(r.content[0].text); } catch { o = { raw: r.content[0].text }; } if (process.env.E2E_DEBUG) console.log('  >', n, JSON.stringify(a).slice(0, 90), '=>', JSON.stringify(o).slice(0, 260)); return o; };
let runDir;
// Chrome yang ditutup guard butuh waktu melepas port/profil; tunggu sebelum run berikutnya (hanya untuk tes beruntun).
const settle = async () => { for (let i = 0; i < 40; i++) { try { await fetch('http://localhost:9222/json/version', { signal: AbortSignal.timeout(500) }); } catch { break; } await new Promise(r => setTimeout(r, 250)); } await new Promise(r => setTimeout(r, 1500)); };
const close = async () => { const r = await call('qa_close_browser'); await settle(); return r; };
try {
  await settle();
  // ---- Probe di safe mode (tanpa plan): buka modal "Buat item" sebagai navigation, request mutasi tetap dibatalkan ----
  ok((await call('qa_init_browser', { urlVar: 'E2E_BASE_URL_STAGING', featureName: 'e2e-contract' })).status === 'READY', 'init browser');
  ok((await call('qa_login_role', { role: 'owner' })).status === 'LOGIN_OK', 'login owner');
  await call('qa_navigate', { path: '/app' });
  const op = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Buat item' }, mutationType: 'navigation' });
  ok(op.status === 'DONE', 'safe mode: tombol "Buat item" dibuka sebagai navigasi (probe)');
  const pr = await call('qa_probe_targets', { page: 'app', targets: [{ key: 'm.nama', target: { placeholder: 'Nama di modal' } }, { key: 'm.next', target: { role: 'button', name: 'Selanjutnya' } }, { key: 'm.none', target: { text: 'Tidak Ada' } }] });
  ok(pr.summary && pr.summary.unique === 2 && pr.summary.notFound === 1, 'qa_probe_targets: 2 unik, 1 tidak ada');
  const before = calls.length;
  const pay0 = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Bayar' }, mutationType: 'navigation' });
  ok(pay0.actionBlocked && calls.length === before, 'safe mode: Bayar tetap diblokir walau diklaim navigation');
  await close();

  // ---- Plan Dibatasi ----
  approve({ restricted: true });
  await call('qa_init_browser', { urlVar: 'E2E_BASE_URL_STAGING', featureName: 'e2e-contract' }); await call('qa_login_role', { role: 'owner' });
  const lr = await call('qa_load_plan', { planPath: path.relative(ROOT, pf) });
  ok(lr.status === 'PLAN_LOCKED' && lr.restricted && lr.mode === 'safe', 'persetujuan Dibatasi -> run hanya-baca');
  await call('qa_navigate', { path: '/app', tcId: 'WEB-E2E-005', stepId: 'S1' });
  const c0 = calls.length; const rp = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Bayar' }, tcId: 'WEB-E2E-005', stepId: 'S2' });
  ok(rp.status === 'PARTIAL TEST WITH REASON' && calls.length === c0, 'Dibatasi: langkah mutasi -> PARTIAL, tidak ada request');
  await close();

  // ---- Plan Full ----
  approve({ restricted: false, allow_financial: false });
  await call('qa_init_browser', { urlVar: 'E2E_BASE_URL_STAGING', featureName: 'e2e-contract' }); await call('qa_login_role', { role: 'owner' });
  const lp = await call('qa_load_plan', { planPath: path.relative(ROOT, pf) });
  ok(lp.status === 'PLAN_LOCKED' && lp.mode === 'full_external' && lp.records === 1, 'persetujuan Full dimuat (record plan terdaftar)');
  const T = 'WEB-E2E-001';
  await call('qa_navigate', { path: '/app', tcId: T, stepId: 'S1' });
  const v1 = await call('qa_execute_action', { action: 'fill', target: { placeholder: 'Cari nama data' }, value: 'Data Lain', tcId: T, stepId: 'S2' });
  ok(v1.status === 'PLAN_VIOLATION', 'nilai fill berbeda dari plan -> PLAN_VIOLATION');
  ok((await call('qa_execute_action', { action: 'fill', target: { placeholder: 'Cari nama data' }, value: 'QAAUTO-E2E A', tcId: T, stepId: 'S2' })).status === 'DONE', 'nilai sesuai plan -> jalan');
  ok((await call('qa_execute_action', { action: 'click', target: { selector: 'tbody tr:first-child button[aria-haspopup="dialog"]' }, tcId: T, stepId: 'S3' })).status === 'DONE', 'selector lewat target.selector diterima');
  ok((await call('qa_execute_action', { action: 'click', target: { role: 'link', name: 'Ubah' }, tcId: T, stepId: 'S4' })).status === 'DONE', 'Ubah (update) pada record plan -> jalan');
  ok((await call('qa_execute_action', { action: 'fill', target: { placeholder: 'Masukkan catatan' }, value: 'catatan {{TAG}}', tcId: T, stepId: 'S5' })).status === 'DONE', 'isi catatan dengan {{TAG}}');
  const sv = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Simpan' }, tcId: T, stepId: 'S6' });
  ok(sv.status === 'DONE' && (sv.mutationRequests || []).some(x => /PUT \/api\/items\/1 -> 200/.test(x)), 'Simpan (deklarasi update) jalan; request + status tercatat');
  const ts = await call('qa_assert_element', { assertionType: 'toast_seen', expectedValue: 'Data berhasil diubah', tcId: T, stepId: 'S6' });
  ok(ts.status === 'PASSED' && ts.inPlan === true, 'toast singkat (400 ms) tetap terbaca; assertion tercatat sesuai plan');
  const back = await call('qa_execute_action', { action: 'click', target: { role: 'link', name: 'Kembali' }, tcId: T, stepId: 'S7' });
  ok(back.status === 'DONE' && /\/app/.test(back.path || ''), 'dialog beforeunload diterima, keluar form tanpa macet');
  await call('qa_record_result', { tcId: T, status: 'PASSED' });

  await call('qa_navigate', { path: '/edit?name=Data%20Lain', tcId: 'WEB-E2E-002', stepId: 'S1' });
  const c2 = calls.length; const ro = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Simpan' }, tcId: 'WEB-E2E-002', stepId: 'S2' });
  ok(ro.actionBlocked && calls.length === c2, 'update pada record yang TIDAK disebut plan -> diblokir walau Full');

  await call('qa_navigate', { path: '/new', tcId: 'WEB-E2E-003', stepId: 'S1' });
  ok((await call('qa_execute_action', { action: 'fill', target: { placeholder: 'Masukkan nama penerima' }, value: '{{secret:QA_TEST_RECIPIENTS#1.name}}', tcId: 'WEB-E2E-003', stepId: 'S2' })).status === 'DONE', 'nilai rahasia diisi lewat rujukan (AI tidak melihat nilainya)');
  const upl = await call('qa_execute_action', { action: 'upload', selector: '#f', value: 'e2e_contract_neg.csv', tcId: 'WEB-E2E-003', stepId: 'S3' });
  ok(upl.status === 'DONE' && (upl.planWarnings || []).some(w => w.code === 'CATEGORY_MISMATCH'), 'upload tanpa deklarasi mutasi -> jalan dengan peringatan (bukan PLAN_VIOLATION)');
  const c3 = calls.length; const snd = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Kirim pesan' }, tcId: 'WEB-E2E-003', stepId: 'S4' });
  ok(snd.status === 'DONE' && calls.length === c3 + 1, 'kirim ke penerima yang hanya ada di nilai input & tercatat di .secrets -> jalan');

  await call('qa_navigate', { path: '/new', tcId: 'WEB-E2E-004', stepId: 'S1' });
  await call('qa_execute_action', { action: 'fill', target: { placeholder: 'Masukkan nama penerima' }, value: 'Orang Asing', tcId: 'WEB-E2E-004', stepId: 'S2' });
  const c4 = calls.length; const sx = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Kirim pesan' }, tcId: 'WEB-E2E-004', stepId: 'S3' });
  ok(sx.actionBlocked && calls.length === c4, 'kirim ke penerima di luar data .secrets -> diblokir');

  await call('qa_navigate', { path: '/app', tcId: 'WEB-E2E-005', stepId: 'S1' });
  const c5 = calls.length; const fp = await call('qa_execute_action', { action: 'click', target: { role: 'button', name: 'Bayar' }, tcId: 'WEB-E2E-005', stepId: 'S2' });
  ok(fp.actionBlocked && calls.length === c5, 'Bayar tanpa centang finansial -> diblokir walau Full');
  const cl = await close(); runDir = path.join(ROOT, cl.runDir);

  // ---- Audit ----
  ok(verifyChain(path.join(runDir, 'actions.jsonl')).ok && verifyChain(path.join(runDir, 'mutation_ledger.jsonl')).ok, 'log audit berantai utuh');
  const inv = JSON.parse(fs.readFileSync(path.join(runDir, 'data_inventory.json'), 'utf8'));
  ok(inv.items.some(x => x.record === 'QAAUTO-E2E A' && (x.resource_ids || []).length && x.lifecycle === 'scheduled'), 'data_inventory: record, ID resource, siklus hidup');
  ok(inv.summary.scheduled_pending_teardown === 1, 'data terjadwal tanpa teardown terhitung tertunda');
  ok(fs.existsSync(path.join(runDir, 'approval.json')) && !JSON.parse(fs.readFileSync(path.join(runDir, 'approval.json'), 'utf8')).hmac, 'approval.json tersimpan (tanpa hmac)');
  const allText = fs.readdirSync(runDir).filter(f => !f.endsWith('.png')).map(f => fs.readFileSync(path.join(runDir, f), 'utf8')).join('\n');
  const leak = fs.readdirSync(runDir).filter(f => !f.endsWith('.png')).filter(f => { const t = fs.readFileSync(path.join(runDir, f), 'utf8'); return t.includes(SECRET_NAME) || t.includes(SECRET_PHONE) || t.includes('rahasia-e2e'); });
  if (leak.length && process.env.E2E_DEBUG) for (const f of leak) { const t = fs.readFileSync(path.join(runDir, f), 'utf8'); const i = Math.max(t.indexOf(SECRET_NAME), t.indexOf(SECRET_PHONE)); console.log('  LEAK', f, t.slice(Math.max(0, i - 200), i + 60)); }
  ok(!leak.length, `tidak ada nilai .secrets di file run${leak.length ? ` (bocor di: ${leak.join(', ')})` : ''}`);
  const out1 = execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_mcp_report.py'), runDir], { encoding: 'utf8', env: { ...process.env, ...env } }).trim();
  ok(/log audit utuh/.test(out1), `laporan: ${out1.split('|').slice(0, 3).join('|')}`);
  const lf = path.join(runDir, 'mutation_ledger.jsonl'); const ll = fs.readFileSync(lf, 'utf8').split('\n');
  ll[1] = ll[1].replace('"status":"', '"status":"X'); fs.writeFileSync(lf, ll.join('\n'));
  const out2 = execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_mcp_report.py'), runDir], { encoding: 'utf8', env: { ...process.env, ...env } }).trim();
  ok(/INVALID/.test(out2) && /RUSAK/.test(out2), 'baris ledger diubah manual -> laporan INVALID');

  // ---- Plan berubah setelah disetujui ----
  plan.testcases[0].steps[1].value = 'lain'; fs.writeFileSync(pf, JSON.stringify(plan, null, 2));
  await call('qa_init_browser', { urlVar: 'E2E_BASE_URL_STAGING', featureName: 'e2e-contract' });
  ok((await call('qa_load_plan', { planPath: path.relative(ROOT, pf) })).status === 'PLAN_REJECTED', 'plan diubah setelah disetujui -> ditolak');
  await close();
} catch (e) { failN++; console.log('FAIL  error', e.stack); }
finally {
  await client.close().catch(() => {}); server.close();
  fs.rmSync(DROOT, { recursive: true, force: true });
}
console.log(`\n${pass} PASS, ${failN} FAIL`); process.exit(failN ? 1 : 0);
