#!/usr/bin/env node
/**
 * Mobile Plan Runner — fallback engine skill mobile-qa-execution.
 * Mengeksekusi rencana (JSON) hasil terjemahan test case oleh agent, lewat MCP mobile-qa-guard (protokol MCP sungguhan),
 * menghitung status per TC sesuai SOP, mengarsipkan evidence, dan menyusun laporan DOCX.
 *
 *   node runner/run_plan.mjs <plan.json>
 *
 * Step plan:
 *  {do:"tap"|"type"|"back"|"press_key"|"double_tap"|"scroll"|"wait"|..., target, value, isMutation, desc}
 *  {assert:"visible"|"contains_text"|..., target, expected, timeoutMs, soft, desc}
 *  {anyOf:[<assert>...], soft, desc}           -> lolos jika salah satu PASS
 *  {device:"rotate_landscape"|..., value, desc}
 *  {home:true} | {capture:"nama"} | {remember:{id, as, pattern}}
 *  target tambahan: {position:"app-bar-kanan", nth:-1} -> di-resolve lewat qa_inspect_screen; "${var}" dalam expected/value diganti dari remember.
 *  target {near:"teks", pick:"above"|"self", scrollDir:"down"} -> elemen tepat di atas teks (mis. media di atas caption bubble); scroll bila belum terlihat.
 *  {ifVisible:<target>, then:[...], else:[...]} -> percabangan sederhana (mis. mode pencarian sudah aktif).
 *  settleMs di step aksi -> batas tunggu UI stabil (kecilkan saat video diputar agar screenshot tepat waktu).
 *  {manual:"instruksi"} -> runner berhenti, QA melakukan aksi fisik (mis. memiringkan HP), tekan Enter untuk lanjut.
 *  {do, targets, manualFallback:"instruksi"} -> bila semua target gagal, minta QA melakukan aksi manual lalu coba sekali lagi/diterima.
 *  plan.setup[] (inline:true + {setupRef:id} di testcases untuk menjalankan di tengah urutan TC) -> kasus persiapan data (tidak dihitung di ringkasan); field provides/requires untuk men-skip TC bila data gagal dibuat.
 *  CLI: --udid --apk --install-policy --skip-setup --skip-teardown --tag <TAG> (variabel ${TAG} untuk penanda caption/nama data).
 *  plan.mutationMode: "safe" | "full" | "full_external" (legacy plan.allowMutation:true = "full"). TAG data uji diambil dari MCP
 *  (QA_DATA_TAG_PREFIX-yymmddHHMM) kecuali --tag diberikan. Step boleh memberi mutationType (create|update|delete|state_change|external|financial|session_end|navigation).
 *  target {relativeTo:{id|label}, side:"right"|"left"|"above"|"below", offset?} -> koordinat ber-anchor (boleh untuk mutasi di mode full, evidence sebelum/sesudah otomatis).
 *  plan.teardown[] -> kasus pembersihan data ber-TAG, dijalankan di akhir (juga saat run error) bila mode bukan safe; tidak dihitung di ringkasan.
 *  FASE 2 (batch, keputusan user 2026-12-01): runner tidak mengeksplorasi. Gerbang sebelum run: python3 scripts/qa_plan.py ready <plan>.
 *  CLI tambahan: --only ID,ID (run ulang sebagian; TC lain tidak dicatat) --breaker N (default 3).
 *  Kegagalan diberi kategori triase (scripts/lib/triage.cjs): assertion gagal = product (FAILED); target tidak ditemukan = selector /
 *  ui-change-or-defect (BLOCKED); PLAN_VIOLATION = guard; data/env. Pemutus beruntun: target yang gagal N TC berturut-turut ->
 *  TC lain yang memakai target itu BLOCKED tanpa dijalankan. Hasil triase: <run>/triage.json + triage.md (+ perintah --only).
 *
 * KESEPAKATAN (qa-plan/v1, platform android — scripts/qa_plan.py init|validate, disetujui user: node scripts/qa_plan_approve.mjs):
 *  - Runner hanya menjalankan plan yang DISETUJUI (MCP qa_load_plan memverifikasi sha+HMAC). Plan format lama: qa_plan.py migrate.
 *  - 1 run = 1 role (plan.role, akun plan.account opsional). Data app dibersihkan sekali di awal run, login sekali.
 *  - Mode mutasi = plan.mode (izin diberikan sekali di awal lewat persetujuan plan); mutasi di luar plan diblokir server.
 *  - Setiap langkah punya id; aksi dikirim dengan tcId+stepId. TC di plan.blocked / dependency belum PASSED -> BLOCKED.
 *  - Status: tidak dijalankan/tidak selesai = BLOCKED; dijalankan & tidak sesuai = FAILED; langkah manual = maks. LOW CONFIDENCE;
 *    layer API/DB = NOT IN SCOPE (dicatat, tidak menurunkan status UI).
 */
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { createRequire } from 'node:module';
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { execFileSync } from 'node:child_process';

const here = path.dirname(fileURLToPath(import.meta.url)); const ROOT = path.resolve(here, '../../..'); // mcp/mobile-qa/runner -> root repo
const planPath = process.argv[2]; if (!planPath) { console.log('Usage: node runner/run_plan.mjs <plan.json>'); process.exit(1); }
const plan = JSON.parse(fs.readFileSync(path.resolve(process.cwd(), planPath), 'utf8'));
if (plan.schema !== 'qa-plan/v1' || plan.platform !== 'android') {
  console.log(`Plan ${planPath} bukan qa-plan/v1 android. Plan format lama: python3 scripts/qa_plan.py migrate ${planPath} --testcases <02-testcases.md> --role <role>, lengkapi tcStep, validate, lalu setujui (node scripts/qa_plan_approve.mjs <plan>).`);
  process.exit(1);
}
// Pondasi: plan di projects/<slug>/features/<fitur>/plans/ -> semua evidence & laporan ke fitur itu (MCP ikut lewat QA_WORK_FEATURE).
const QA = createRequire(import.meta.url)(path.join(path.dirname(fileURLToPath(import.meta.url)), '../../..', 'scripts', 'lib', 'qa-env.cjs'));
const VERDICT_LIB = createRequire(import.meta.url)(path.join(path.dirname(fileURLToPath(import.meta.url)), '../../..', 'scripts', 'lib', 'verdict.cjs'));
const PLAN_ABS = path.resolve(process.cwd(), planPath);
const PLAN_FEATURE = QA.featureFromPath(ROOT, PLAN_ABS);
if (PLAN_FEATURE && !process.env.QA_WORK_FEATURE) process.env.QA_WORK_FEATURE = PLAN_FEATURE;
const client = new Client({ name: 'mobile-plan-runner', version: '1.0.0' });
// QA_MOBILE_MCP_SERVER: hanya untuk selftest runner (server tiruan tanpa device)
await client.connect(new StdioClientTransport({ command: 'node', args: [process.env.QA_MOBILE_MCP_SERVER || path.join(here, '../src/index.js')], env: { ...process.env } }));
const call = async (name, args = {}) => { const r = await client.callTool({ name, arguments: args }); return JSON.parse(r.content[0].text); };
const cliArg = (n) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : undefined; };
const vars = { TAG: cliArg('tag') || new Date().toTimeString().slice(0, 5).replace(':', '') }; const sub = v => typeof v === 'string' ? v.replace(/\$\{([\w:.-]+)\}/g, (_, k) => vars[k] ?? '') : v;
const LOC = QA.resolveRunLocation(ROOT, plan.feature, QA.unassignedRunsDir(ROOT, 'android'), PLAN_ABS);
// FASE 2: triase kegagalan, pemutus beruntun per target, run ulang sebagian
const TRIAGE = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'triage.cjs'));
const WG = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'wave_gate.cjs'));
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
const GATE = new WG.WaveGate(plan, { continueOnFail: process.argv.includes('--continue-on-gate-fail'), waves: cliArg('wave') ? cliArg('wave').split(',').map(s => s.trim()).filter(Boolean) : null });
const REG = TRIAGE.loadRegistry(ROOT, 'android');
const ONLY = cliArg('only') ? new Set(cliArg('only').split(',').map(x => x.trim()).filter(Boolean)) : null;
const BREAK_N = Number(cliArg('breaker') ?? process.env.QA_RUNNER_BREAKER ?? 3);
const tkey = t => (t && typeof t === 'object' && !t.position && !t.near ? JSON.stringify(Object.fromEntries(Object.entries(t).filter(([k]) => !k.startsWith('_')).sort())) : null);
const streak = new Map(); const brokenTargets = new Map();
const log = (...a) => console.log(...a);

const box = b => { const m = /\[(\d+),(\d+)\]\[(\d+),(\d+)\]/.exec(b || ''); return m ? { x1: +m[1], y1: +m[2], x2: +m[3], y2: +m[4] } : null; };
const area = b => (b.x2 - b.x1) * (b.y2 - b.y1);
async function resolveNear(t) {
  const key = sub(t.near).toLowerCase();
  for (let i = 0; i <= (t.scrollTries ?? 4); i++) {
    const scr = await call('qa_inspect_screen', { maxElements: 200 });
    const els = scr.elements.map(e => ({ ...e, b: box(e.bounds) })).filter(e => e.b);
    const cap = els.filter(e => (e.label || '').toLowerCase().includes(key)).sort((a, b) => area(a.b) - area(b.b))[0];
    if (cap) {
      if (t.pick === 'self') return { ref: cap.ref, _near: `self "${cap.label}"` };
      const W = Math.max(...els.map(e => e.b.x2)), Hs = Math.max(...els.map(e => e.b.y2));
      const above = els.filter(e => e !== cap && e.b.y2 <= cap.b.y1 + 20 && cap.b.y1 - e.b.y2 < 250 && e.b.x1 < cap.b.x2 && e.b.x2 > cap.b.x1 && area(e.b) < 0.6 * W * Hs)
        .sort((a, b) => b.b.y2 - a.b.y2)[0];
      return above ? { ref: above.ref, _near: `di atas "${cap.label}" ${above.bounds}` } : { ref: cap.ref, _near: `self "${cap.label}" (tidak ada elemen di atasnya)` };
    }
    if (i < (t.scrollTries ?? 4)) await call('qa_execute_action', { action: 'scroll', direction: t.scrollDir || 'down', percent: 0.5 });
  }
  throw new Error(`Teks "${sub(t.near)}" tidak ditemukan setelah scroll`);
}
/** Jawaban QA di langkah manual: Enter = selesai tanpa catatan; teks = catatan (TC maks. LOW); "gagal <alasan>" = tidak sesuai (FAILED). */
function manualAnswer(ans, text) {
  const a = String(ans || '').trim();
  if (/^(gagal|fail|x)\b/i.test(a)) return { ok: false, manualFail: true, detail: `QA menyatakan gagal pada langkah manual "${text}": ${a.replace(/^(gagal|fail|x)\b[:\s]*/i, '') || '-'}` };
  return { ok: true, manual: true, note: a, detail: `manual QA: ${text}${a ? ` (catatan: ${a})` : ''}` };
}
async function askManual(text) {
  if (process.env.QA_MOBILE_MCP_SERVER && process.env.FAKE_MANUAL_CONFIRM) return manualAnswer(process.env.FAKE_MANUAL_CONFIRM === '1' ? '' : process.env.FAKE_MANUAL_CONFIRM, text);
  // Tidak ada QA di terminal = langkah manual tidak dilakukan -> TC tidak selesai dijalankan (BLOCKED), bukan FAILED.
  if (!process.stdin.isTTY) return { ok: false, blocked: true, detail: `butuh aksi manual QA (jalankan runner di terminal interaktif): ${text}` };
  const { createInterface } = await import('node:readline/promises');
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  process.stdout.write('\x07');
  const ac = new AbortController(); const tm = setTimeout(() => ac.abort(), 300000);
  try { const ans = await rl.question(`\n  >>> AKSI MANUAL QA: ${text}\n  >>> Enter = selesai sesuai harapan | ketik catatan bila ada yang janggal | "gagal <alasan>" bila tidak sesuai: `, { signal: ac.signal }); return manualAnswer(ans, text); }
  catch { return { ok: false, blocked: true, detail: `manual QA tidak dikonfirmasi dalam 5 menit: ${text}` }; }
  finally { clearTimeout(tm); rl.close(); }
}
async function resolveTarget(t) {
  if (t && t.near) return resolveNear(t);
  if (!t || !t.position) return t && JSON.parse(sub(JSON.stringify(t)));
  const scr = await call('qa_inspect_screen', { maxElements: 80 });
  const list = scr.elements.filter(e => e.position === t.position);
  const e = list.at(t.nth ?? 0); if (!e) throw new Error(`Elemen posisi ${t.position}[${t.nth ?? 0}] tidak ditemukan`);
  return { ref: e.ref };
}
async function runAssert(s) {
  const r = await call('qa_assert_element', { assertion: s.assert, target: await resolveTarget(s.target), expected: sub(s.expected), timeoutMs: s.timeoutMs || 6000 });
  return { ok: r.result === 'PASS', conf: r.confidence, detail: `${s.assert}${s.expected ? ` "${sub(s.expected)}"` : ''}${s.target ? ' ' + JSON.stringify(s.target) : ''} -> ${r.result} (${r.actual})` };
}
async function runStep(s, tcId, idx) {
  if (s.home) { const r = await call('qa_navigate_home'); return { ok: r.ok, detail: `home (${r.method})` }; }
  if (s.capture) { const r = await call('qa_capture_evidence', { tcId, step: s.capture, status: 'INFO' }); return { ok: true, detail: `capture ${r.screenshot}`, file: r.screenshot }; }
  if (s.remember) {
    const scr = await call('qa_inspect_screen', { maxElements: 80 }); const e = scr.elements.find(x => x.id === s.remember.id);
    if (!e) return { ok: false, detail: `remember: id ${s.remember.id} tidak ada` };
    const m = s.remember.pattern ? new RegExp(s.remember.pattern).exec(e.label || '') : null;
    vars[s.remember.as] = (m ? m[1] : e.label || '').trim(); return { ok: true, detail: `${s.remember.as} = "${vars[s.remember.as]}"` };
  }
  if (s.manual) return askManual(sub(s.manual));
  if (s.ifVisible) {
    // percabangan sederhana: jalankan then[] bila target terlihat, else[] bila tidak
    const v = await runAssert({ assert: 'visible', target: s.ifVisible, timeoutMs: s.timeoutMs || 1500 });
    const branch = v.ok ? (s.then || []) : (s.else || []); const det = [`ifVisible ${JSON.stringify(s.ifVisible)} -> ${v.ok ? 'then' : 'else'}`];
    for (const [k, b] of branch.entries()) { const r = await runStep(b, tcId, `${idx}.${k + 1}`); det.push(`${b.desc || ''} ${r.detail}`); if (!r.ok && !b.soft) return { ok: false, detail: det.join(' | ') }; }
    return { ok: true, conf: v.ok ? 'HIGH' : undefined, detail: det.join(' | ') };
  }
  if (s.device) { const r = await call('qa_device_control', { action: s.device, value: s.value, tcId, stepId: s.id }); if (r.status === 'PLAN_VIOLATION') return { ok: false, blocked: true, detail: `PLAN_VIOLATION: ${r.reason}` }; return { ok: r.status === 'DONE', detail: `${s.device}: ${r.note || r.error}${r.guard ? ' | ' + r.guard : ''}`, guard: r.guard }; }
  if (s.assert) return runAssert(s);
  if (s.anyOf) {
    const det = [];
    for (const a of s.anyOf) { const r = await runAssert({ ...a, timeoutMs: a.timeoutMs || 3000 }); det.push(r.detail); if (r.ok) return { ok: true, conf: r.conf, detail: `anyOf -> ${r.detail}` }; }
    return { ok: false, detail: `anyOf gagal: ${det.join(' || ')}` };
  }
  if (s.ensureApp) {
    // tutup picker/app sistem bila masih terbuka (mis. setelah background), tanpa menekan back bila sudah di app
    const scr = await call('qa_inspect_screen', { maxElements: 5 });
    if (scr.foreground && scr.foreground !== out.init?.app?.package) {
      const r = await call('qa_execute_action', { action: 'back', tcId, stepId: s.id });
      return { ok: r.status === 'DONE', detail: `foreground ${scr.foreground} -> back (${r.status})`, toasts: r.seenToasts };
    }
    return { ok: true, detail: 'sudah di app, tidak perlu back' };
  }
  if (s.inspect) {
    const scr = await call('qa_inspect_screen', { maxElements: 80 });
    const f = path.join(runDirGlobal || ROOT, `${tcId}_${s.inspect}_inspect.json`); fs.writeFileSync(f, JSON.stringify(scr, null, 2));
    return { ok: true, detail: `inspect "${scr.title}" ${scr.interactive} elemen -> ${path.basename(f)}` };
  }
  if (s.do && s.targets) {
    // coba beberapa target berurutan (UI sistem/picker berbeda antar device); berhenti di yang pertama DONE
    const tried = [];
    for (let attempt = 0; attempt < 2; attempt++) {
      for (const t of s.targets) {
        let tgt; try { tgt = await resolveTarget(t); } catch (e) { tried.push(`${JSON.stringify(t)}: ${e.message}`); continue; }
        const near = tgt._near; delete tgt._near;
        const r = await call('qa_execute_action', { action: s.do, target: { ...tgt, scroll: false }, value: sub(s.value), settleMs: s.settleMs, tcId, stepId: s.id });
        if (r.status === 'PLAN_VIOLATION') return { ok: false, blocked: true, detail: `PLAN_VIOLATION: ${r.reason}` };
        if (/PARTIAL/.test(r.status || '')) { if (s.manualFallback) break; return { ok: true, partial: r.reason, detail: `${s.do} -> ${r.status}: ${r.reason}` }; }
        if (r.status === 'DONE') return { ok: true, conf: r.confidence, toasts: r.seenToasts, detail: `${s.do} ${sub(JSON.stringify(t))}${near ? ` (${near})` : ''} -> DONE [${r.tier}/${r.confidence}] fg=${r.foreground}${r.seenToasts?.length ? ' toast=' + r.seenToasts.join('|') : ''}` };
        tried.push(`${JSON.stringify(t)}: ${r.error || r.status}`);
      }
      if (!s.manualFallback || attempt) break;
      const m = await askManual(sub(s.manualFallback)); if (!m.ok) return m;
      if (s.manualCompletes) return { ok: true, manual: true, detail: `target otomatis tidak tersedia -> ${m.detail}` };
    }
    return { ok: false, detail: `semua target gagal: ${tried.join(' || ')}` };
  }
  if (s.do) {
    const tgt0 = await resolveTarget(s.target); if (tgt0) delete tgt0._near;
    const r = await call('qa_execute_action', { action: s.do, target: tgt0, value: sub(s.value), direction: s.direction, settleMs: s.settleMs, tcId, stepId: s.id });
    if (r.status === 'PLAN_VIOLATION') return { ok: false, blocked: true, detail: `PLAN_VIOLATION: ${r.reason}` };
    if (r.status === 'STOPPED_BY_USER') { STOP_BY_USER = true; return { ok: true, partial: r.reason, detail: `${s.do} -> STOPPED_BY_USER: ${r.reason}` }; }
    if (/PARTIAL/.test(r.status || '')) return { ok: true, partial: r.reason, detail: `${s.do} -> ${r.status}: ${r.reason}` };
    return { ok: r.status === 'DONE', conf: r.confidence, guard: r.guard, toasts: r.seenToasts, detail: `${s.do} ${s.target ? JSON.stringify(s.target) : s.value || ''} -> ${r.status}${r.tier ? ` [${r.tier}/${r.confidence}]` : ''}${r.foreground && r.foreground !== out.init?.app?.package ? ` fg=${r.foreground}` : ''}${r.seenToasts?.length ? ' toast=' + r.seenToasts.join('|') : ''}${r.error ? ' ' + r.error : ''}${r.guard ? ' | ' + r.guard : ''}` };
  }
  return { ok: false, blocked: true, detail: 'jenis langkah tidak dikenal runner' };
}
let STOP_BY_USER = false; let PLAN_NOT_APPROVED = false; // user memilih "Hentikan run" di dialog persetujuan
let SESSION_LOST = null;  // sesi Appium/device putus -> TC sisa BLOCKED
async function runCase(tc, kind) {
  const res = { id: tc.id, title: tc.title, priority: tc.priority || null, failure_category: tc.failure_category || null, steps: [], status: null, notes: [] };
  if (tc.skip) { res.status = 'SKIP WITH REASON'; res.notes.push(tc.skip); log(`\n### ${tc.id} — SKIP: ${tc.skip}`); return res; }
  const missing = (tc.requires || []).filter(k => !provided.has(k));
  if (missing.length) { res.status = 'BLOCKED'; res.failure_category = 'data'; res.notes.push(`Tidak dijalankan: data uji belum tersedia (setup gagal): ${missing.join(', ')}`); log(`\n### ${tc.id} — BLOCKED: data ${missing.join(', ')} tidak tersedia`); return res; }
  // Ketergantungan antar run (TC dipecah per role): bagian sebelumnya wajib PASSED di run lain; TAG-nya diteruskan (${TAG:<ID>}).
  for (const dep of tc.depends_on || []) {
    const hit = QA.latestPassed(ROOT, LOC, dep);
    if (!hit) { res.status = 'BLOCKED'; res.failure_category = 'data'; res.notes.push(`Tidak dijalankan: bergantung pada ${dep} yang belum PASSED di run mana pun (jalankan run role-nya dulu).`); log(`\n### ${tc.id} — BLOCKED: ${dep} belum PASSED`); return res; }
    vars[`TAG:${dep}`] = hit.run_tag || ''; res.notes.push(`Data dari ${dep} (run ${hit.run_id}, TAG ${hit.run_tag || '-'})`);
  }
  if (kind === 'tc') {
    const keys = (tc.steps || []).flatMap(x => [tkey(x.target), ...(x.targets || []).map(tkey)]).filter(Boolean);
    const hit = keys.find(k => brokenTargets.has(k));
    if (hit) { res.status = 'BLOCKED'; res.failure_category = 'script'; res.notes.push(`Tidak dijalankan: pemutus beruntun — target ${hit} gagal ${BREAK_N} TC berturut-turut.`);
      res.triage = { category: 'selector', step: '-', target: JSON.parse(hit), page: hit, reason: 'pemutus beruntun', breaker: true }; log(`\n### ${tc.id} — BLOCKED (pemutus beruntun)`); return res; }
  }
  log(`\n### ${tc.id} — ${tc.title}`);
  if (tc.record) await call('qa_screen_recording', { action: 'start', tcId: tc.id });
  let firstFail = null;
  const manualNotes = []; let assertAfterManual = false;
  let failed = false, partial = [], low = false, softFail = [], guards = [], blocked = [], manual = []; const setupLow = []; let lastSetupLowIdx = -1, verifiedAfterSetup = false;
  let mutBlockedAt = null, mutExecuted = false; const mbNotes = [];
  for (const [i, s] of (tc.steps || []).entries()) {
    if (STOP_BY_USER) break;
    // Mutasi sebelumnya diblokir (persetujuan "Dibatasi"/safe): langkah manual sesudahnya tidak diminta ke QA.
    if (mutBlockedAt && s.manual) { mbNotes.push(`Langkah manual "${s.manual}" dilewati: mutasi ${mutBlockedAt} diblokir`); log(`  skip manual (mutasi ${mutBlockedAt} diblokir)`); continue; }
    let r; try { r = await runStep(s, tc.id, i + 1); } catch (e) {
      // Sesi/device putus = TC tidak selesai dijalankan (BLOCKED + run berhenti); error elemen tetap FAILED.
      if (/session|socket|ECONN|not connected|terminated|instrumentation|device offline|closed/i.test(e.message)) { r = { ok: false, blocked: true, env: true, detail: `ERROR sesi/device: ${e.message}` }; SESSION_LOST = e.message; }
      else r = { ok: false, detail: `ERROR ${e.message}` };
    }
    if (mutBlockedAt && !r.ok && !s.soft && !r.env) { partial.push(`langkah "${s.desc || i + 1}" tidak bisa diteruskan karena mutasi ${mutBlockedAt} diblokir (${r.detail})`); log(`  stop ${s.desc || ''} :: bergantung pada mutasi ${mutBlockedAt} yang diblokir`); res.steps.push({ desc: s.desc, ...r }); break; }
    if (r.partial && !mutBlockedAt) mutBlockedAt = s.id || s.desc || `#${i + 1}`;
    else if (r.ok && !r.partial && s.mutation) mutExecuted = true;
    if (r.blocked) { if (!firstFail) firstFail = { s, r }; blocked.push(r.detail); log(`  BLKD ${s.desc || ''} :: ${r.detail}`); res.steps.push({ desc: s.desc, ...r }); break; }
    if (r.manual) { manual.push(s.desc || r.detail); if (r.note) manualNotes.push(`${s.desc || i + 1}: ${r.note}`); assertAfterManual = false; }
    if (s.assert && r.ok && !r.manual) assertAfterManual = true;
    if (s.expectNoGuard && r.guard) { r.ok = false; r.detail += ' [EXPECTATION: aksi ini tidak boleh membuat app keluar]'; }
    const mark = r.ok ? (r.partial ? 'PART' : 'ok  ') : (s.soft ? 'SOFT' : 'FAIL');
    log(`  ${mark} ${s.desc || ''} :: ${r.detail}`); res.steps.push({ desc: s.desc, ...r, soft: s.soft });
    if (r.guard) guards.push(r.guard);
    if (r.partial) partial.push(r.partial);
    if (r.conf === 'LOW') { if (s.setup) { setupLow.push(s.desc || r.detail); lastSetupLowIdx = i; verifiedAfterSetup = false; } else low = true; }
    if (s.assert && r.ok && r.conf === 'HIGH' && lastSetupLowIdx >= 0 && i > lastSetupLowIdx) verifiedAfterSetup = true;
    if (!r.ok && s.soft) { softFail.push(s.desc || r.detail); low = true; }
    if (!r.ok && !s.soft) { if (!firstFail) firstFail = { s, r }; failed = true; if (!s.continueOnFail) break; }
  }
  if (setupLow.length && !verifiedAfterSetup) low = true; // navigasi LOW tanpa bukti HIGH -> tetap LOW
  if (mutBlockedAt) { res.mutation_blocked = mutBlockedAt; res.notes = (res.notes || []).concat(mbNotes); }
  res.mutation_executed = mutExecuted;
  const ev = SESSION_LOST ? {} : await call('qa_capture_evidence', { tcId: tc.id, step: 'final', status: failed ? 'FAILED' : 'END' }).catch(() => ({}));
  res.evidence = [ev.screenshot, ev.logcat].filter(Boolean);
  // Expected [UI] tanpa assertion di plan -> tidak terbukti otomatis
  const uiRows = (tc.expected || []).map((e, k) => [k + 1, e]).filter(([, e]) => !/^\s*\[(API|DB|LOG|NETWORK)/i.test(e)).map(([k]) => k);
  const asserted = new Set((tc.steps || []).filter(x => x.tcExpected != null).map(x => Number(x.tcExpected)));
  const noAssert = uiRows.filter(k => !asserted.has(k));
  if (tc.record) { const v = await call('qa_screen_recording', { action: 'stop' }); if (v.video) res.evidence.push(v.video); }
  if (kind === 'setup') res.status = failed ? 'SETUP GAGAL' : 'SETUP OK';
  else if (kind === 'charter') res.status = failed ? 'FAIL' : (low || softFail.length || guards.length) ? 'OBSERVATION' : 'PASS';
  else if (blocked.length) { res.status = 'BLOCKED'; res.failure_category = SESSION_LOST ? 'environment' : 'script'; }
  // D-048: langkah manual + asersi sesudahnya tanpa catatan QA = PASSED; ada catatan / tanpa asersi sesudahnya = LOW
  else res.status = failed ? 'FAILED' : partial.length ? 'PARTIAL TEST WITH REASON' : (low || (manual.length && (manualNotes.length || !assertAfterManual)) || noAssert.length) ? 'PASSED (LOW CONFIDENCE)' : 'PASSED';
  if (manualNotes.length) res.notes.push(`Catatan QA pada langkah manual: ${manualNotes.join('; ')}`);
  if (res.status === 'FAILED' && !res.failure_category) {
    const why = res.steps.filter(x => !x.ok && !x.soft).map(x => x.detail).join(' ');
    res.suggested_category = /tidak ditemukan|not found|semua target gagal|ERROR/i.test(why) ? 'script' : 'product';
    res.suggestion = res.suggested_category === 'script' ? 'Elemen/locator tidak cocok — cek screenshot & ui-knowledge sebelum dianggap defect.' : 'Assertion gagal setelah langkah dijalankan — cek screenshot/logcat.';
  }
  // Triase (aturan 6.2): assertion = product (FAILED); target tidak ditemukan = selector/ui-change-or-defect (BLOCKED); PLAN_VIOLATION = guard.
  if (kind === 'tc' && firstFail) {
    const { s: fs0, r: fr0 } = firstFail; const det = String(fr0.detail || '');
    const tgt = fs0.target || (fs0.targets || [])[0] || null;
    let cat;
    if (SESSION_LOST) cat = 'environment';
    else if (/PLAN_VIOLATION/.test(det)) cat = 'guard';
    else if (fr0.blocked && /manual/i.test(det)) cat = 'environment';
    else if (fr0.blocked && /jenis langkah tidak dikenal/.test(det)) cat = 'guard';
    else if (fr0.manualFail || fs0.assert || fs0.anyOf) cat = 'product';
    else cat = TRIAGE.classify({ kind: 'action', status: 'FAILED', reason: det, target: tgt }, REG);
    res.triage = { category: cat, step: fs0.id || '-', target: tgt, page: tkey(tgt) || '-', reason: det.slice(0, 300) };
    res.failure_category = TRIAGE.ENUM[cat];
    if (cat !== 'product' && res.status === 'FAILED') { res.status = 'BLOCKED'; res.notes.push(`Tidak selesai di langkah ${res.triage.step} [${cat}] — bukan kegagalan produk; triase setelah run.`); }
    if (cat === 'ui-change-or-defect') res.notes.push('Target ini sebelumnya VERIFIED: cek dulu apakah UI berubah (eksplorasi ulang) atau fitur rusak (defect).');
  }
  if (kind === 'tc') {
    const k = res.triage && tkey(res.triage.target);
    if (k && ['selector', 'ui-change-or-defect'].includes(res.triage.category)) { const n = (streak.get(k) || 0) + 1; streak.set(k, n); if (n >= BREAK_N && BREAK_N > 0) brokenTargets.set(k, n); }
    else if (!res.triage) for (const x of (tc.steps || []).map(y => tkey(y.target)).filter(Boolean)) streak.set(x, 0);
  }
  if (blocked.length) res.notes.push(`Tidak selesai dijalankan: ${blocked.join('; ')}`);
  if (manual.length) res.notes.push(`Langkah dilakukan MANUAL oleh QA (bukan otomatis): ${manual.join('; ')}`);
  if (noAssert.length) res.notes.push(`Expected [UI] baris ${noAssert.join(', ')} tanpa assertion di plan — tidak terbukti otomatis.`);
  if (tc.layers_not_in_scope?.length) res.notes.push(`Layer ${tc.layers_not_in_scope.join('/')}: NOT IN SCOPE run UI mobile.`);
  if (tc.visualReview && res.status === 'PASSED') res.status = 'PASSED (LOW CONFIDENCE)';
  if (tc.visualReview) res.notes.push(`Butuh review visual screenshot/rekaman: ${tc.visualReview}`);
  if (failed) res.notes.push('Gagal: ' + res.steps.filter(x => !x.ok && !x.soft).map(x => x.desc || x.detail).join('; '));
  if (partial.length) res.notes.push('Partial: ' + partial.join('; '));

  if (setupLow.length) res.notes.push(`LOW pada langkah persiapan: ${setupLow.join('; ')} — ${verifiedAfterSetup ? 'hasilnya terverifikasi assertion HIGH (tidak menurunkan status)' : 'TIDAK terverifikasi assertion HIGH'}`);
  const lowSteps = res.steps.filter((x, k) => x.conf === 'LOW' && !(tc.steps[k] || {}).setup).map(x => x.desc).filter(Boolean);
  if (lowSteps.length) res.notes.push('LOW CONFIDENCE: ' + lowSteps.join('; '));
  if (softFail.length) res.notes.push('Perlu verifikasi visual: ' + softFail.join('; '));
  if (guards.length) res.notes.push('Guard: ' + guards.join(' | '));
  log(`  => ${res.status}`);
  return res;
}

const provided = new Set();
const out = { setup: [], teardown: [], policy: null, plan: planPath, startedAt: new Date().toISOString(), init: null, login: null, testcases: [], charters: [] };
let runDir = null; let runDirGlobal = null;
try {
  const cli = (n) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : undefined; };
  out.tag = vars.TAG;
  out.init = await call('qa_init_app', { featureName: plan.feature, udid: cli('udid') || plan.udid, apkFile: cli('apk') || plan.apkFile, installPolicy: cli('install-policy') || plan.installPolicy || 'use_installed' });
  if (out.init.status === 'NEEDS_DECISION') throw new Error(`Butuh keputusan (${out.init.gate}): ${out.init.question} Opsi: ${JSON.stringify(out.init.options)}. Ulangi dengan --apk <file> / --install-policy <install|use_installed>.`);
  if (out.init.status === 'READY_WITH_WARNING') { runDir = path.join(ROOT, out.init.runDir); throw new Error('UI tree app kosong saat start: ' + (out.init.notes || []).join(' | ')); }
  if (out.init.status !== 'READY') throw new Error('init: ' + JSON.stringify(out.init).slice(0, 400));
  log('NOTES ' + (out.init.notes || []).join(' | '));
  if (plan.requireNewerThan && !(out.init.app.versionCode > plan.requireNewerThan)) throw new Error(`Build terpasang ${out.init.app.versionName} (${out.init.app.versionCode}) belum berisi perbaikan (butuh versionCode > ${plan.requireNewerThan}). Taruh APK berisi fix di projects/<slug>/builds/.`);
  runDir = path.join(ROOT, out.init.runDir); runDirGlobal = runDir; log(`READY ${out.init.app.package} ${out.init.app.versionName} | run: ${out.init.runDir}`);
  // Kesepakatan: plan wajib sudah disetujui user (dialog) — server memverifikasi sha+HMAC; mode mutasi mengikuti plan.
  out.plan = await call('qa_load_plan', { planPath: PLAN_ABS });
  if (out.plan.status !== 'PLAN_LOCKED') { PLAN_NOT_APPROVED = true; throw new Error(`Plan tidak bisa dipakai: ${out.plan.reason}`); }
  out.policy = await call('qa_set_mutation_permission');
  if (!cliArg('tag') && (out.policy.dataTag || out.policy.tag)) vars.TAG = out.policy.dataTag || out.policy.tag; out.tag = vars.TAG;
  log(`PLAN ${path.basename(PLAN_ABS)} disetujui ${out.plan.approvedBy} | role ${plan.role} | MODE ${out.policy.mode} | TAG ${vars.TAG}`);
  for (const f of plan.supportFiles || []) { const r = await call('qa_push_support_file', { fileName: f }); log(`PUSH ${f}: ${r.status || r.error}`); }
  const acct = String(plan.account || plan.suffix || '').replace(new RegExp(`^(USER_)?${String(plan.role).toUpperCase()}_`), '');
  out.login = await call('qa_login_role', { role: plan.role, suffix: acct || undefined });
  log(`LOGIN ${out.login.status} (${out.login.credentialKey})`);
  if (out.login.status !== 'PASSED') throw new Error('login role ' + plan.role + ' tidak terverifikasi: ' + (out.login.reason || out.login.error || out.login.status));
  takeLease(out.login.credentialKey);
  const pre = await call('qa_navigate_home');
  if (!pre.ok) throw new Error(`Pre-flight home gagal (${pre.method}): ${pre.reason || 'layar home tidak dikenali'} — run dihentikan agar tidak menghasilkan FAILED palsu.`);
  log(`HOME OK (${pre.method}) "${pre.screen?.title}"`);
  if (process.argv.includes('--skip-setup')) { for (const c of plan.setup || []) if (c.provides) provided.add(c.provides); log(`SETUP dilewati (--skip-setup), TAG=${vars.TAG}`); }
  else for (const c of (plan.setup || []).filter(x => !x.inline)) { const r = await runCase(c, 'setup'); out.setup.push(r); if (r.status === 'SETUP OK' && c.provides) provided.add(c.provides); if (c.after) for (const s of c.after) await runStep(s, c.id, 0).catch(() => {}); }
  log(`\nTAG data uji: ${vars.TAG} (pakai --skip-setup --tag ${vars.TAG} untuk menjalankan ulang TC tanpa merekam/mengirim ulang)`);
  const runSetup = async (c) => {
    for (let a = 0; a <= (c.retries || 0); a++) {
      const r = await runCase(a ? { ...c, id: `${c.id}#${a + 1}` } : c, 'setup'); out.setup.push(r);
      if (r.status === 'SETUP OK') { if (c.provides) provided.add(c.provides); return; }
      if (a < (c.retries || 0)) log(`  ↻ ${c.id} gagal — diulang (percobaan ${a + 2})`);
    }
  };
  for (const tc of WG.sortByOrder(plan.testcases)) { if (STOP_BY_USER || SESSION_LOST) break; if (ONLY && !tc.setupRef && !tc.charterSlot && !ONLY.has(tc.id)) continue; if (ONLY && tc.charterSlot) continue; if (tc.setupRef) { const c = (plan.setup || []).find(x => x.id === tc.setupRef); if (c && !process.argv.includes('--skip-setup')) await runSetup(c); continue; } if (tc.charterSlot) { for (const c of plan.charters || []) out.charters.push(await runCase(c, 'charter')); await call('qa_device_control', { action: 'restore' }); continue; } if (!GATE.selected(tc)) continue; const g = GATE.before(tc) || WG.chainBlock(tc, out.testcases, plan.testcases); if (g) { out.testcases.push(g); continue; } const r = WG.applyLayers(tc, await runCase(tc, 'tc')); GATE.after(tc, r); out.testcases.push(r); }
  if (STOP_BY_USER) throw new Error('Run dihentikan user di dialog persetujuan.');
  if (SESSION_LOST) throw new Error(`Sesi device terputus: ${SESSION_LOST}`);
} catch (e) { out.error = e.message; log('ERROR', e.message); }
finally {
  if (out.init?.status === 'READY' && (plan.teardown || []).length && out.policy && out.policy.mode !== 'safe' && !process.argv.includes('--skip-teardown')) {
    log(`\n--- TEARDOWN data ber-TAG ${vars.TAG} ---`);
    try { await call('qa_navigate_home'); } catch { /* ok */ }
    for (const c of plan.teardown) { try { out.teardown.push(await runCase(c, 'setup')); } catch (e) { out.teardown.push({ id: c.id, status: 'SETUP GAGAL', notes: [e.message] }); } }
  }
  out.close = await call('qa_close_app', { keepAppRunning: true }).catch(e => ({ error: e.message }));
  if (LEASED) LEASE.release(LEASED.pd, LEASED.account);
  await client.close();
}
// ---- laporan ----
// TC yang belum sempat dijalankan karena run terhenti -> BLOCKED (bukan hilang dari laporan)
if (out.error) {
  const done = new Set(out.testcases.map(t => t.id));
  for (const tc of plan.testcases || []) {
    if (tc.setupRef || tc.charterSlot || done.has(tc.id) || (ONLY && !ONLY.has(tc.id)) || !GATE.selected(tc)) continue;
    out.testcases.push({ id: tc.id, title: tc.title || '-', priority: tc.priority || null, status: 'BLOCKED', failure_category: 'environment', steps: [], evidence: [], notes: [`Tidak dijalankan: run terhenti (${out.error})`], triage: { category: 'environment', step: '-', reason: out.error } });
  }
}
// TC belum siap (Status bukan Ready / Blocked by Q-PM) -> BLOCKED; TC role lain -> NOT IN SCOPE run ini (jalankan di run role-nya)
if (!ONLY) for (const b of plan.blocked || []) out.testcases.push({ id: b.id, title: b.title || '-', priority: b.priority || null, status: 'BLOCKED', failure_category: 'data', steps: [], evidence: [], notes: [`Tidak dijalankan: ${b.reason}`] });
if (!ONLY) for (const n of plan.not_in_scope || []) out.testcases.push({ id: n.id, title: n.title || '-', priority: null, status: 'NOT IN SCOPE', steps: [], evidence: [], notes: [`Run role ${plan.role}: ${n.reason}`] });
const cnt = st => out.testcases.filter(t => t.status.startsWith(st)).length;
const total = out.testcases.length, passed = cnt('PASSED'), failedN = cnt('FAILED'), partialN = cnt('PARTIAL'), skipped = cnt('SKIP'), blockedN = cnt('BLOCKED');
const lowN = out.testcases.filter(t => t.status === 'PASSED (LOW CONFIDENCE)').length;
// Verdict dari modul tunggal (standar status-verdict-evidence §3). Charter tidak mengubah verdict TC, tetapi FAIL dicatat.
const VERDICT = VERDICT_LIB.computeVerdict({ results: out.testcases, reviewed: false, restricted: Boolean(out.plan && out.plan.restricted) });
const verdict = VERDICT.verdict;
const charterFails = out.charters.filter(c => /^FAIL/i.test(c.status || '')).map(c => c.id);
const app = out.init?.app || {}; const dev = out.init?.device || {};
const report = {
  feature_name: plan.featureTitle || plan.feature, environment: 'Staging Android',
  base_url: `${app.package} v${app.versionName} (${app.versionCode}) • ${dev.brand} ${dev.model} Android ${dev.release}`,
  timestamp: new Date().toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' }) + ' WIB', testcase_file: plan.testcaseFile,
  evidence_dir: out.init?.runDir || '-', qa_lead: 'Senior QA Engineer (Mobile QA Guard / Appium)',
  summary: { total, passed, failed: failedN, partial: partialN, blocked: blockedN, skipped, passed_low: lowN, not_in_scope: cnt('NOT IN SCOPE'), exploratory: out.charters.length },
  run_role: plan.role, account: out.login?.credentialKey || null, run_tag: vars.TAG || null,
  plan: { file: path.relative(ROOT, PLAN_ABS), sha256: out.plan?.sha256 || null, approved_by: out.plan?.approvedBy || null, mode: out.policy?.mode || null },
  release_recommendation: verdict,
  verdict: VERDICT, review_status: 'DRAFT', restricted: Boolean(out.plan && out.plan.restricted),
  recommendation_reason: `${VERDICT_LIB.verdictSummary(VERDICT)}${charterFails.length ? ` Charter FAIL: ${charterFails.join(', ')}.` : ''} | Rincian run: ${passed} passed (${lowN} LOW CONFIDENCE), ${failedN} failed, ${partialN} partial, ${skipped} skip. Mode mutasi: ${out.policy?.mode || (plan.allowMutation ? 'full' : 'safe')} (TAG ${vars.TAG}; dijalankan ${out.close?.mutationLedger?.executed ?? 0}, diblokir ${out.close?.mutationLedger?.blocked ?? 0}).${out.teardown.length ? ` Teardown: ${out.teardown.map(c => `${c.id}=${c.status}`).join(', ')}.` : (out.close?.mutationLedger?.created?.length ? ` ${out.close.mutationLedger.teardownHint}` : '')} Charter: ${out.charters.map(c => `${c.id}=${c.status}`).join(', ')}.${out.setup.length ? ` Data setup: ${out.setup.map(c => `${c.id}=${c.status}`).join(', ')} (TAG ${vars.TAG}).` : ''}${out.error ? ' Run terhenti: ' + out.error : ''}`,
  roles: { [plan.role]: out.testcases.map(t => ({ id: t.id, title: t.title, priority: t.priority || null, role: plan.role, failure_category: t.failure_category || null, triage: t.triage ? t.triage.category : null, suggested_category: t.suggested_category, suggestion: t.suggestion, action: t.steps.filter(s => s.desc).map(s => s.desc).join(' > ').slice(0, 300), status: t.status, notes: t.notes.join(' | ') || '-' })) },
  exploratory_scenarios: out.charters.map(c => ({ charter: c.title, action: c.steps.filter(s => s.desc).map(s => s.desc).join(' > ').slice(0, 250), observed: c.notes.join(' | ') || c.steps.map(s => s.detail).join(' | ').slice(0, 300), verdict: c.status })),
  evidence_files: [...out.testcases, ...out.charters].flatMap(t => (t.evidence || []).map(f => ({ filename: path.basename(f), scenario: t.id, timestamp: '-' }))),
};
const dir = runDir || (() => { const d = path.join(LOC.runsDir, `run_${plan.feature}_INCOMPLETE_${Date.now()}`); fs.mkdirSync(d, { recursive: true }); return d; })();
fs.writeFileSync(path.join(dir, 'run_results.json'), JSON.stringify(out, null, 2));
const TRI = TRIAGE.writeTriage(dir, { results: out.testcases, platform: 'android', planFile: PLAN_ABS, root: ROOT, registryUsed: REG.length });
report.triage = TRI.counts; if (ONLY) report.only = [...ONLY];
report.waves = GATE.summary(out.testcases); out.waves = report.waves;
if (LEASED) { const n = LEASE.recordUsage(path.dirname(path.dirname(PLAN_ABS)), out.testcases, plan.testcases, { account: LEASED.account, role: plan.role, runId: path.basename(dir) }); if (n) log(`Pemakaian kuota dicatat: ${n} baris -> runs/resource_usage.jsonl`); }
if (report.waves && report.waves.gate.tripped) log(`\nGATE W0 GAGAL: ${report.waves.gate.failed.join(', ')}${report.waves.gate.continued ? ' (dilanjutkan)' : ' — wave berikutnya BLOCKED'}`);
fs.writeFileSync(path.join(dir, 'report_data.json'), JSON.stringify(report, null, 2));
const ts = path.basename(dir).match(/\d{8}_\d{6}$/)?.[0] || Date.now();
fs.mkdirSync(LOC.reportsDir, { recursive: true });
const docx = path.join(LOC.reportsDir, LOC.featureDir ? QA.prefixedName(LOC.featureDir, `Report_${ts}.docx`) : `Report_${plan.feature}_${ts}.docx`);
try { execFileSync('python3', [path.join(ROOT, 'agents/skills/browser-qa-execution/scripts/generate_docx_report.py'), path.join(dir, 'report_data.json'), docx], { stdio: 'ignore' }); log(`\nLaporan: ${path.relative(ROOT, docx)}`); }
catch { log('\nDOCX belum dibuat (python-docx tidak tersedia?). report_data.json tersimpan; laporan bisa dibuat ulang.'); }
// ---- perbarui UI knowledge per app (hanya package app yang diuji; picker OS ke runner-skill/mobile-execution/system-knowledge/) ----
if (runDir && out.init?.app?.package && !process.env.QA_MOBILE_MCP_SERVER) {
  try {
    execFileSync('python3', [path.join(ROOT, 'agents/skills/mobile-qa-execution/scripts/update_ui_knowledge.py'), '--run', runDir, '--package', out.init.app.package], { stdio: 'ignore' });
    log(`Knowledge UI diperbarui: projects/<slug>/knowledge/mobile/${out.init.app.package}/ui-knowledge.md`);
    const al = QA.activeProfile(ROOT).alias;
    if (al) { execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_selectors.py'), 'sync-mobile', '--alias', al], { stdio: 'ignore' }); log('Registry selector mobile disinkronkan (sync-mobile).'); }
  } catch { log('Knowledge UI belum diperbarui (jalankan manual update_ui_knowledge.py --run <folder run>).'); }
}
try {
  QA.registerRun(ROOT, LOC, { run_id: path.basename(dir), type: 'mobile', role: plan.role, run_tag: vars.TAG || null, path: dir, plan: path.relative(ROOT, PLAN_ABS), status: out.error ? 'INCOMPLETE' : 'COMPLETED', finished_at: new Date().toISOString(), verdict, summary: { total, passed, failed: failedN, partial: partialN, blocked: blockedN, skipped }, triage: TRI.counts, only: ONLY ? [...ONLY] : undefined, report: path.relative(ROOT, docx) });
} catch (e) { log('runs/index.json belum diperbarui: ' + e.message); }
log(`\n================ ${out.error ? 'RUN TIDAK SELESAI — ' : ''}${verdict} | ${passed}/${total} passed (${lowN} LOW), ${failedN} failed, ${partialN} partial, ${blockedN} blocked, ${skipped} skip ================`);
log(`Triase: ${Object.entries(TRI.counts).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join(', ') || 'tidak ada kegagalan'} -> ${path.relative(ROOT, path.join(dir, 'triage.md'))}`);
if (TRI.rerun_command) log(`Setelah eksplorasi ulang target di triage.md: ${TRI.rerun_command}`);
log(`Evidence & hasil: ${path.relative(ROOT, dir)}`);
process.exit(0);
