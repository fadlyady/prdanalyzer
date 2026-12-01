#!/usr/bin/env node
/**
 * Persetujuan plan oleh USER lewat dialog di komputernya (bukan oleh AI). Satu persetujuan = satu run, untuk satu app.
 *   node scripts/qa_plan_approve.mjs <plan.json>            -> validasi + dialog ringkasan -> <plan>.approval.json (sha256 + HMAC)
 *   node scripts/qa_plan_approve.mjs <plan.json> --verify   -> cek persetujuan masih berlaku
 *
 * Dialog (keputusan user 2026-12-01):
 *   1. Full testing  |  Dibatasi (hanya-baca)  |  Tolak
 *   2. bila plan memuat aksi finansial dan user memilih Full: centang terpisah "izinkan finansial"
 *   3. bila plan memuat kirim/broadcast dan user memilih Full: "izinkan kirim ke penerima data uji (.secrets)"
 * Persetujuan diikat ke alias profil (QA_ACTIVE_PROFILE) + sha host URL target, berlaku QA_PLAN_APPROVAL_TTL_HOURS (24).
 * Plan direvisi setelah pernah disetujui -> dialog menampilkan perbedaannya (snapshot <plan>.approved.json).
 * Kunci HMAC lokal: .secrets/.approval_key (tidak di-commit). Plan berubah = sha berbeda = persetujuan tidak berlaku.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';
import { ApprovalBroker } from '../mcp-server-browser-qa/src/approval.js';
import { validatePlan, sha256File, signApproval, approvalPath, loadApprovedPlan, hostSha, planCases } from '../mcp-server-browser-qa/src/plan-lock.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const { readQaEnv } = createRequire(import.meta.url)('./lib/qa-env.cjs');
export const snapshotPath = planFile => planFile.replace(/\.json$/i, '') + '.approved.json';

/** Perbedaan plan sekarang vs snapshot yang pernah disetujui (per TC/langkah: tambah, hapus, ubah target/nilai/mutasi). */
export function planDiff(prev, cur) {
  if (!prev) return [];
  const idx = p => { const m = new Map(); for (const c of planCases(p)) for (const s of c.steps || []) m.set(`${c.id}/${s.id}`, s); return m; };
  const a = idx(prev); const b = idx(cur); const out = [];
  const pick = s => JSON.stringify({ action: s.action, target: s.target, value: s.value, mutation: s.mutation, optional: s.optional });
  for (const [k, s] of b) { if (!a.has(k)) out.push(`+ ${k} ${s.action} ${JSON.stringify(s.target || {}).slice(0, 50)}`); else if (pick(a.get(k)) !== pick(s)) out.push(`~ ${k} diubah (${s.action} ${JSON.stringify(s.target || {}).slice(0, 40)})`); }
  for (const k of a.keys()) if (!b.has(k)) out.push(`- ${k} dihapus`);
  if (prev.mode !== cur.mode) out.unshift(`~ mode ${prev.mode} -> ${cur.mode}`);
  return out;
}

/** Ringkasan kebutuhan persetujuan dari plan (dipakai dialog & selftest). */
export function planNeeds(plan) {
  const steps = planCases(plan).flatMap(c => (c.steps || []).map(s => ({ c, s })));
  const cat = k => steps.filter(({ s }) => s.mutation && s.mutation.category === k);
  return { financial: cat('financial').length, external: cat('external').length,
    scheduled: steps.filter(({ s }) => s.mutation && s.mutation.lifecycle === 'scheduled').map(({ c, s }) => `${c.id}/${s.id}`),
    teardown: (plan.teardown || []).map(t => t.id) };
}

/** Rekaman persetujuan dari keputusan dialog. */
export function buildApproval({ planFile, plan, sum = {}, env = {}, choice, allowFinancial = false, allowExternal = false, channel, approvedBy, ttlHours = 24, now = new Date() }) {
  const urlVar = plan.url_var || 'E2E_BASE_URL_STAGING';
  const needs = planNeeds(plan);
  return {
    plan_file: path.relative(ROOT, planFile), plan_sha256: sha256File(planFile), decision: 'approved',
    approved_by: approvedBy, approved_at: now.toISOString(), expires_at: new Date(now.getTime() + ttlHours * 3600e3).toISOString(), channel,
    alias: env.QA_ACTIVE_PROFILE || null, url_var: urlVar, base_host_sha: hostSha(env[urlVar] || '') || null,
    restricted: choice === 'approve_restricted', allow_financial: choice === 'approve_full' && needs.financial > 0 && allowFinancial,
    allow_external: choice === 'approve_full' && (needs.external === 0 || allowExternal),
    mode: plan.mode, granularity: plan.approval_granularity, platform: plan.platform || 'web', role: plan.role,
    scope: sum.testcases || (plan.testcases || []).map(c => c.id), mutations: sum.mutations_by_category || {}, untagged_allowed: sum.existing_data_changes || [],
    scheduled_data: needs.scheduled, teardown: needs.teardown,
  };
}

async function main() {
  const arg = process.argv[2];
  if (!arg) { console.log('Pemakaian: node scripts/qa_plan_approve.mjs <plan.json> [--verify]'); process.exit(1); }
  const planFile = path.resolve(process.cwd(), arg);
  const env = readQaEnv(ROOT);

  if (process.argv.includes('--verify')) {
    const r = loadApprovedPlan(ROOT, planFile, env);
    console.log(r.ok ? `BERLAKU — app ${r.approval.alias || '-'}, disetujui ${r.approval.approved_by} ${r.approval.approved_at} (s.d. ${r.approval.expires_at}), ${r.approval.restricted ? 'DIBATASI (hanya-baca)' : 'full'}, sha ${r.sha.slice(0, 12)}` : `TIDAK BERLAKU — ${r.reason}`);
    process.exit(r.ok ? 0 : 1);
  }

  const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
  const errs = validatePlan(plan);
  let pyOut = '';
  try { pyOut = execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_plan.py'), 'validate', planFile], { encoding: 'utf8' }); }
  catch (e) { pyOut = String(e.stdout || ''); errs.push(...pyOut.split('\n').filter(l => l.startsWith('ERROR')).map(l => l.slice(7))); }
  if (errs.length) { console.error(`Plan tidak valid — perbaiki dulu:\n- ${[...new Set(errs)].join('\n- ')}`); process.exit(1); }
  const warnings = pyOut.split('\n').filter(l => l.startsWith('PERINGATAN')).map(l => l.slice(12));

  let sum = {};
  try { sum = JSON.parse(execFileSync('python3', [path.join(ROOT, 'scripts', 'qa_plan.py'), 'summary', planFile], { encoding: 'utf8' })); } catch { sum = {}; }
  const muts = sum.mutations_by_category || {}; const untagged = sum.existing_data_changes || [];
  const needs = planNeeds(plan);
  let prev = null; try { prev = JSON.parse(fs.readFileSync(snapshotPath(planFile), 'utf8')); } catch { /* belum pernah disetujui */ }
  const diff = planDiff(prev, plan);
  const short = (arr, n = 8) => arr.length > n ? [...arr.slice(0, n), `… (+${arr.length - n} lagi)`] : arr;
  const lines = [
    `App: ${env.QA_ACTIVE_PROFILE || '-'}   Fitur: ${plan.feature}   Plan: ${path.basename(planFile)}   Platform: ${plan.platform || 'web'}`,
    `Role: ${plan.role}${plan.account ? ` (akun ${plan.account})` : ''} — 1 run = 1 role. Persetujuan berlaku 1 run, ${Number(env.QA_PLAN_APPROVAL_TTL_HOURS || 24)} jam, hanya untuk app ini.`,
    `Scope: ${(sum.testcases || []).length} TC; ${(sum.blocked || []).length} BLOCKED; ${(sum.not_in_scope || []).length} NOT IN SCOPE.`,
    `Mutasi tertulis di plan: ${Object.entries(muts).map(([k, v]) => `${k}=${v}`).join(', ') || 'tidak ada'}`,
    ...short((sum.mutations || []).map(m => `  • ${m.case}/${m.step} [${m.category}] ${m.desc}${m.existing_data ? ` — DATA YANG SUDAH ADA: ${m.existing_data}` : ''}`)),
    untagged.length ? `Data yang sudah ada & akan diubah/dihapus (tertulis di skenario): ${untagged.length}` : 'Ubah/hapus hanya pada record yang disebut plan / data ber-TAG run ini.',
    ...(needs.external ? [`TIDAK BISA DIBATALKAN: ${needs.external} langkah kirim/broadcast ke penerima data uji (.secrets).`] : []),
    ...(needs.financial ? [`TIDAK BISA DIBATALKAN: ${needs.financial} langkah finansial (butuh centang terpisah).`] : []),
    ...(needs.scheduled.length ? [`Data terjadwal dibuat: ${needs.scheduled.length}; teardown (nonaktifkan) di plan: ${needs.teardown.length ? needs.teardown.join(', ') : 'TIDAK ADA'}`] : []),
    ...(sum.setup || []).length ? [`Setup data: ${(sum.setup || []).map(x => `${x.id}`).join(', ')}`] : [],
    ...(diff.length ? [`PERUBAHAN sejak persetujuan terakhir (${diff.length}):`, ...short(diff, 6).map(d => `  ${d}`)] : []),
    ...warnings.slice(0, 3).map(w => `Peringatan: ${w}`),
    'Langkah, target, dan nilai data di luar plan diblokir (PLAN_VIOLATION). Plan berubah = persetujuan batal.',
    'Pilih "Dibatasi" untuk menjalankan hanya-baca (tanpa create/update/delete).',
  ];
  console.log(lines.join('\n'));
  const broker = new ApprovalBroker(env);
  const dec = await broker.request({ kind: 'plan', title: `Persetujuan plan uji — ${env.QA_ACTIVE_PROFILE || ''} ${plan.feature}`, lines, options: ['approve_full', 'approve_restricted', 'reject'] });
  if (!['approve_full', 'approve_restricted'].includes(dec.decision)) { console.error(`\nPlan TIDAK disetujui: ${dec.reason || dec.decision}`); process.exit(2); }
  let allowFinancial = false; let allowExternal = false;
  if (dec.decision === 'approve_full' && needs.financial) {
    const f = await broker.request({ kind: 'plan', title: 'Aksi finansial', lines: [`Plan memuat ${needs.financial} langkah finansial (top up/bayar/potong saldo).`, 'Izinkan untuk run ini?'], options: ['deny_financial', 'allow_financial'] });
    allowFinancial = f.decision === 'allow_financial';
  }
  if (dec.decision === 'approve_full' && needs.external) {
    const x = await broker.request({ kind: 'plan', title: 'Kirim pesan ke pihak luar', lines: [`Plan memuat ${needs.external} langkah kirim/broadcast.`, 'Penerima hanya yang tercatat di data uji .secrets profil ini; selain itu tetap diblokir guard.', 'Izinkan pengiriman untuk run ini?'], options: ['allow_external', 'deny_external'] });
    allowExternal = x.decision === 'allow_external';
  }
  const ttl = Number(env.QA_PLAN_APPROVAL_TTL_HOURS || 24);
  const approval = buildApproval({ planFile, plan, sum, env, choice: dec.decision, allowFinancial, allowExternal, channel: dec.channel,
    approvedBy: env.QA_REVIEWER_NAME || os.userInfo().username, ttlHours: ttl });
  approval.hmac = signApproval(ROOT, approval);
  fs.writeFileSync(approvalPath(planFile), JSON.stringify(approval, null, 2));
  fs.writeFileSync(snapshotPath(planFile), JSON.stringify(plan, null, 2));
  console.log(`\nDISETUJUI (${approval.restricted ? 'DIBATASI — hanya-baca' : `FULL${approval.allow_financial ? ' + finansial' : ''}${needs.external ? (approval.allow_external ? ' + kirim ke penerima data uji' : ' tanpa kirim') : ''}`}) via ${dec.channel} — ${path.relative(ROOT, approvalPath(planFile))} (app ${approval.alias || '-'}, berlaku ${ttl} jam).`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) await main();
