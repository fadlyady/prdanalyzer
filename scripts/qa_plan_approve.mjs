#!/usr/bin/env node
/**
 * Persetujuan plan oleh USER lewat dialog di komputernya (bukan oleh AI).
 *   node scripts/qa_plan_approve.mjs <plan.json>            -> validasi + dialog ringkasan -> <plan>.approval.json (sha256 + HMAC)
 *   node scripts/qa_plan_approve.mjs <plan.json> --verify   -> cek persetujuan masih berlaku
 * Kunci HMAC lokal: .secrets/.approval_key (tidak di-commit). Plan berubah = sha berbeda = persetujuan tidak berlaku.
 * QA_PLAN_APPROVAL_TTL_HOURS (default 24), QA_REVIEWER_NAME (nama reviewer D7; default user OS).
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { ApprovalBroker } from '../mcp-server-browser-qa/src/approval.js';
import { validatePlan, sha256File, signApproval, approvalPath, loadApprovedPlan, planCases } from '../mcp-server-browser-qa/src/plan-lock.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const { readQaEnv } = createRequire(import.meta.url)('./lib/qa-env.cjs');
const arg = process.argv[2];
if (!arg) { console.log('Pemakaian: node scripts/qa_plan_approve.mjs <plan.json> [--verify]'); process.exit(1); }
const planFile = path.resolve(process.cwd(), arg);
const env = readQaEnv(ROOT);

if (process.argv.includes('--verify')) {
  const r = loadApprovedPlan(ROOT, planFile, env);
  console.log(r.ok ? `BERLAKU — disetujui ${r.approval.approved_by} ${r.approval.approved_at} (s.d. ${r.approval.expires_at}), sha ${r.sha.slice(0, 12)}` : `TIDAK BERLAKU — ${r.reason}`);
  process.exit(r.ok ? 0 : 1);
}

const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
const errs = validatePlan(plan);
let pyOut = '';
try { pyOut = execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_plan.py'), 'validate', planFile], { encoding: 'utf8' }); }
catch (e) { pyOut = String(e.stdout || ''); errs.push(...pyOut.split('\n').filter(l => l.startsWith('ERROR')).map(l => l.slice(7))); }
if (errs.length) { console.error(`Plan tidak valid — perbaiki dulu:\n- ${[...new Set(errs)].join('\n- ')}`); process.exit(1); }
const warnings = pyOut.split('\n').filter(l => l.startsWith('PERINGATAN')).map(l => l.slice(12));

const muts = {}; const untagged = [];
for (const c of planCases(plan)) for (const s of c.steps || []) if (s.mutation && s.mutation.category !== 'navigation') { muts[s.mutation.category] = (muts[s.mutation.category] || 0) + 1; if (s.mutation.allowUntagged) untagged.push(`${c.id}/${s.id}`); }
const lines = [
  `Fitur: ${plan.feature}   Plan: ${path.basename(planFile)}`,
  `Mode: ${plan.mode}   Persetujuan mutasi: ${plan.approval_granularity === 'plan' ? 'sekali untuk seluruh plan' : plan.approval_granularity === 'tc' ? 'per TC saat dijalankan' : 'per aksi'}${plan.mode !== 'ask' ? ' (mode bukan ask: mutasi yang dideklarasikan langsung jalan)' : ''}`,
  `Scope: ${(plan.testcases || []).length} TC, ${(plan.teardown || []).length} teardown, ${(plan.charters || []).length} charter`,
  `Mutasi dideklarasikan: ${Object.entries(muts).map(([k, v]) => `${k}=${v}`).join(', ') || 'tidak ada'}`,
  untagged.length ? `DATA TANPA TAG diizinkan pada: ${untagged.join(', ')}` : 'Edit/hapus hanya pada data ber-TAG.',
  ...warnings.slice(0, 5).map(w => `Peringatan: ${w}`),
  'Aksi di luar plan akan diblokir (PLAN_VIOLATION). Plan berubah = persetujuan batal.',
];
console.log(lines.join('\n'));
const broker = new ApprovalBroker(env);
const dec = await broker.request({ kind: 'plan', title: `Persetujuan plan uji — ${plan.feature}`, lines, options: ['approve', 'reject'] });
if (!dec.approved) { console.error(`\nPlan TIDAK disetujui: ${dec.reason || dec.decision}`); process.exit(2); }
const ttl = Number(env.QA_PLAN_APPROVAL_TTL_HOURS || 24);
const approval = {
  plan_file: path.relative(ROOT, planFile), plan_sha256: sha256File(planFile), decision: 'approved',
  approved_by: env.QA_REVIEWER_NAME || os.userInfo().username, approved_at: new Date().toISOString(),
  expires_at: new Date(Date.now() + ttl * 3600e3).toISOString(), channel: dec.channel, mode: plan.mode, granularity: plan.approval_granularity,
  scope: (plan.testcases || []).map(c => c.id), mutations: muts, untagged_allowed: untagged,
};
approval.hmac = signApproval(ROOT, approval);
fs.writeFileSync(approvalPath(planFile), JSON.stringify(approval, null, 2));
console.log(`\nDISETUJUI via ${dec.channel} — ${path.relative(ROOT, approvalPath(planFile))} (berlaku ${ttl} jam).`);
