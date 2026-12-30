/**
 * Kunci plan (Gate 7): eksekusi hanya boleh mengikuti plan yang DISETUJUI user.
 *  - Plan: JSON skema qa-plan/v1 (scripts/qa_plan.py init|validate). Persetujuan: <plan>.approval.json berisi sha256 file
 *    plan + HMAC dengan kunci lokal .secrets/.approval_key (dibuat scripts/qa_plan_approve.mjs lewat dialog user).
 *  - Setiap aksi interaksi wajib menyebut {tcId, stepId}; TC harus dalam scope, step ada, aksi & target cocok,
 *    mutasi harus dideklarasikan, urutan maju. Selain itu PLAN_VIOLATION (diblokir).
 *  - Mengubah plan = sha berubah = persetujuan tidak berlaku.
 *  - Plan sebagai kontrak (2026-12-01):
 *    · kunci nilai: fill/select/upload/press/keyboard yang punya `value` di plan wajib dikirim dengan nilai yang SAMA
 *      (bentuk mentah, mis. "QAAUTO {{TAG}}" / "{{secret:QA_TEST_RECIPIENTS#1.name}}"); beda = PLAN_VIOLATION.
 *    · plan = sumber kategori: mutasi yang hanya "terdeteksi" dari teks tombol tetapi tidak dideklarasikan -> peringatan +
 *      aksi dijalankan tanpa jendela mutasi (network guard membatalkan request). Kecuali kategori keras (financial,
 *      session_end, external) -> tetap PLAN_VIOLATION. `"authority": false` di plan = perilaku lama (selalu pelanggaran).
 *    · persetujuan diikat ke app: alias profil (QA_ACTIVE_PROFILE) + sha host URL target. Beda app = setujui terpisah.
 *    · langkah `optional: true` boleh dilewati (tidak dihitung "tidak dijalankan").
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

export const PLAN_SCHEMA = 'qa-plan/v1';
export const ACTIONS = ['navigate', 'click', 'dblclick', 'fill', 'select', 'check', 'uncheck', 'press', 'keyboard', 'upload', 'hover', 'reload', 'scroll', 'wait_for_selector'];
const RISK = ['navigation', 'create', 'state_change', 'update', 'delete', 'external', 'session_end', 'financial'];
export const MOB_ACTIONS = ['tap', 'long_press', 'double_tap', 'type', 'clear', 'scroll', 'swipe', 'back', 'hide_keyboard', 'press_key', 'wait'];
const MOB_KINDS = ['do', 'assert', 'anyOf', 'ifVisible', 'device', 'home', 'capture', 'remember', 'manual', 'inspect', 'ensureApp'];
/** Semua langkah termasuk cabang then/else (plan android), urut seperti eksekusi. */
export function flatSteps(steps) {
  const out = [];
  for (const s of steps || []) { out.push(s); for (const k of ['then', 'else']) if (Array.isArray(s && s[k])) out.push(...flatSteps(s[k])); }
  return out;
}
const norm = s => String(s || '').toLowerCase().replace(/\s+/g, ' ').trim();
const HARD = ['financial', 'session_end', 'external'];
const VALUE_ACTIONS = ['fill', 'select', 'upload', 'press', 'keyboard'];
export const hostSha = u => { try { return crypto.createHash('sha256').update(new URL(u).hostname.toLowerCase()).digest('hex'); } catch { return null; } };

export const sha256File = f => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const QAE = createRequire(import.meta.url)('../../../scripts/lib/qa-env.cjs');
export const keyPath = root => path.join(QAE.dataRoot(root), QAE.PATHS.secrets, '.approval_key');
export function getKey(root, create = false) {
  const p = keyPath(root);
  if (!fs.existsSync(p)) {
    if (!create) return null;
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, crypto.randomBytes(32).toString('hex'), { mode: 0o600 });
  }
  return fs.readFileSync(p, 'utf8').trim();
}
const canon = o => JSON.stringify(Object.keys(o).sort().reduce((a, k) => (k === 'hmac' ? a : { ...a, [k]: o[k] }), {}));
export const signApproval = (root, approval) => crypto.createHmac('sha256', getKey(root, true)).update(canon(approval)).digest('hex');
export const approvalPath = planFile => planFile.replace(/\.json$/i, '') + '.approval.json';

/** Daftar semua "kasus" yang boleh dijalankan: TC + teardown + charter. */
export function planCases(plan) {
  const real = c => c && c.id && !c.charterSlot && !c.setupRef; // penanda urutan (plan android) bukan kasus
  return [...(plan.testcases || []).filter(real).map(c => ({ ...c, kind: 'tc' })), ...(plan.setup || []).filter(real).map(c => ({ ...c, kind: 'setup' })),
    ...(plan.teardown || []).filter(real).map(c => ({ ...c, kind: 'teardown' })), ...(plan.charters || []).filter(real).map(c => ({ ...c, kind: 'charter', steps: c.steps || [] }))];
}

/** Validasi struktural minimal (validasi lengkap + drift sumber: scripts/qa_plan.py validate). */
export function validatePlan(plan) {
  const errs = [];
  if (!plan || plan.schema !== PLAN_SCHEMA) errs.push(`schema harus "${PLAN_SCHEMA}"`);
  if (!['safe', 'ask', 'full', 'full_external'].includes(plan?.mode)) errs.push('mode harus safe|ask|full|full_external');
  if (!['plan', 'tc', 'action'].includes(plan?.approval_granularity)) errs.push('approval_granularity harus plan|tc|action');
  if (!String(plan?.role || '').trim()) errs.push('role wajib (1 run = 1 role)');
  const platform = plan?.platform || 'web';
  if (!['web', 'android'].includes(platform)) errs.push('platform harus web|android');
  if (platform === 'android') {
    const ids = new Set();
    for (const c of planCases(plan || {})) {
      if (ids.has(c.id)) errs.push(`id ganda: ${c.id}`); ids.add(c.id);
      const sids = new Set();
      for (const st of flatSteps(c.steps)) {
        if (!st || !st.id) { errs.push(`${c.id}: langkah tanpa id`); continue; }
        if (sids.has(st.id)) errs.push(`${c.id}: step id ganda ${st.id}`); sids.add(st.id);
        if (!MOB_KINDS.some(k => k in st)) errs.push(`${c.id}/${st.id}: jenis langkah tidak dikenal`);
        if (st.do === 'TODO' || st.assert === 'TODO') errs.push(`${c.id}/${st.id}: langkah belum diisi (TODO)`);
        if (st.do && !MOB_ACTIONS.includes(st.do)) errs.push(`${c.id}/${st.id}: do "${st.do}" tidak valid`);
        if (st.mutation && !RISK.includes(st.mutation.category)) errs.push(`${c.id}/${st.id}: mutation.category tidak valid`);
      }
      if (c.kind === 'tc' && !(c.steps || []).length) errs.push(`${c.id}: tidak ada langkah`);
    }
    return errs;
  }
  const ids = new Set();
  for (const c of planCases(plan || {})) {
    if (!c.id) { errs.push('kasus tanpa id'); continue; }
    if (ids.has(c.id)) errs.push(`id ganda: ${c.id}`); ids.add(c.id);
    if (c.kind === 'charter') { if (!Array.isArray(c.allowed_actions) || !c.allowed_actions.every(a => ACTIONS.includes(a))) errs.push(`${c.id}: allowed_actions tidak valid`); continue; }
    const sids = new Set();
    for (const s of c.steps || []) {
      if (!s.id) errs.push(`${c.id}: langkah tanpa id`); else if (sids.has(s.id)) errs.push(`${c.id}: step id ganda ${s.id}`); else sids.add(s.id);
      if (!ACTIONS.includes(s.action)) errs.push(`${c.id}/${s.id}: action "${s.action}" belum diisi/tidak valid`);
      if (!['reload', 'keyboard', 'scroll', 'navigate'].includes(s.action) && !(s.target && Object.keys(s.target).length)) errs.push(`${c.id}/${s.id}: target kosong`);
      if (s.action === 'navigate' && !(s.target && (s.target.path || s.target.urlVar))) errs.push(`${c.id}/${s.id}: navigate butuh target.path atau target.urlVar`);
      if (s.mutation && !RISK.includes(s.mutation.category)) errs.push(`${c.id}/${s.id}: mutation.category tidak valid`);
    }
    if (c.kind === 'tc' && !(c.steps || []).length) errs.push(`${c.id}: tidak ada langkah`);
  }
  return errs;
}

export function loadApprovedPlan(root, planFile, env = {}) {
  const abs = path.resolve(root, planFile);
  if (!fs.existsSync(abs)) return { ok: false, reason: `Plan tidak ditemukan: ${planFile}` };
  let plan; try { plan = JSON.parse(fs.readFileSync(abs, 'utf8')); } catch (e) { return { ok: false, reason: `Plan bukan JSON valid: ${e.message}` }; }
  const errs = validatePlan(plan); if (errs.length) return { ok: false, reason: `Plan tidak valid: ${errs.slice(0, 8).join('; ')}` };
  const ap = approvalPath(abs);
  if (!fs.existsSync(ap)) return { ok: false, reason: 'Plan belum disetujui user. Jalankan: node scripts/qa_plan_approve.mjs <plan> (dialog persetujuan di komputer user).' };
  let approval; try { approval = JSON.parse(fs.readFileSync(ap, 'utf8')); } catch { return { ok: false, reason: 'File persetujuan rusak.' }; }
  const key = getKey(root);
  if (!key) return { ok: false, reason: 'Kunci persetujuan lokal tidak ada (.secrets/.approval_key) — setujui ulang plan.' };
  if (signApproval(root, approval) !== approval.hmac) return { ok: false, reason: 'Tanda tangan persetujuan tidak cocok (file persetujuan diubah/dipalsukan) — setujui ulang plan.' };
  const sha = sha256File(abs);
  if (approval.plan_sha256 !== sha) return { ok: false, reason: 'Plan berubah setelah disetujui (sha256 berbeda) — setujui ulang plan.' };
  if (approval.expires_at && Date.parse(approval.expires_at) < Date.now()) return { ok: false, reason: `Persetujuan plan kedaluwarsa (${approval.expires_at}) — setujui ulang.` };
  if (approval.decision !== 'approved') return { ok: false, reason: 'Plan tidak berstatus disetujui.' };
  // Persetujuan berlaku untuk SATU app (keputusan user 2026-12-01): alias profil + host target harus sama.
  if (approval.alias && env.QA_ACTIVE_PROFILE && approval.alias !== env.QA_ACTIVE_PROFILE)
    return { ok: false, reason: `Persetujuan ini untuk app ${approval.alias}, profil aktif ${env.QA_ACTIVE_PROFILE}. Beda app = persetujuan terpisah.` };
  if (approval.base_host_sha) {
    const cur = hostSha(env[approval.url_var || 'E2E_BASE_URL_STAGING'] || '');
    if (cur && cur !== approval.base_host_sha) return { ok: false, reason: `Host ${approval.url_var || 'E2E_BASE_URL_STAGING'} berubah sejak plan disetujui — setujui ulang.` };
  }
  return { ok: true, plan, approval, sha, file: abs };
}

export class PlanLock {
  constructor({ plan, approval, sha, file }) {
    this.plan = plan; this.approval = approval; this.sha = sha; this.file = file;
    this.cases = new Map(planCases(plan).map(c => [c.id, c]));
    this.progress = new Map(); // id -> {last, executed:Set, blocked:Set, violations:[]}
    this.violations = []; this.warnings = []; this.approvedScopes = new Set();
  }
  get mode() { return this.approval && this.approval.restricted ? 'safe' : this.plan.mode; }
  get authority() { return this.plan.authority !== false; }
  /** Record (mentah, sebelum resolve) yang disebut plan untuk update/delete/ubah status. */
  records() { return [...new Set(planCases(this.plan).flatMap(c => (c.steps || []).map(s => s.mutation && s.mutation.record).filter(Boolean)))]; }
  get granularity() { return this.plan.approval_granularity; }
  p(id) { if (!this.progress.has(id)) this.progress.set(id, { last: -1, executed: new Set(), blocked: new Set() }); return this.progress.get(id); }
  violation(v) { const rec = { t: new Date().toISOString(), ...v }; this.violations.push(rec); return { ok: false, status: 'PLAN_VIOLATION', ...rec }; }

  /**
   * @param q {tcId, stepId, action, el:{text,hint,tag,role}, selector, target, path, detectedCategory}
   */
  get platform() { return this.plan.platform || 'web'; }
  get role() { return String(this.plan.role || '').toLowerCase(); }
  steps(c) { return this.platform === 'android' ? flatSteps(c.steps) : (c.steps || []); }

  check(q) {
    const c = this.cases.get(q.tcId);
    if (!q.tcId || !c) return this.violation({ tcId: q.tcId || null, stepId: q.stepId || null, reason: `TC "${q.tcId || '-'}" tidak ada di plan yang disetujui — aksi di luar plan diblokir.` });
    if (this.platform === 'android') return this.checkMobile(c, q);
    if (c.kind === 'charter') {
      if (!c.allowed_actions.includes(q.action)) return this.violation({ tcId: q.tcId, reason: `Aksi ${q.action} tidak diizinkan pada charter ${q.tcId}.` });
      if (q.detectedCategory && q.detectedCategory !== 'navigation') return this.violation({ tcId: q.tcId, reason: `Charter tidak boleh memutasi data (terdeteksi ${q.detectedCategory}).` });
      return { ok: true, kind: 'charter', step: null };
    }
    const steps = c.steps || []; const idx = steps.findIndex(s => s.id === q.stepId);
    if (idx < 0) return this.violation({ tcId: q.tcId, stepId: q.stepId || null, reason: `Langkah "${q.stepId || '-'}" tidak ada di ${q.tcId}.` });
    const s = steps[idx]; const pr = this.p(q.tcId);
    if (idx < pr.last) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Urutan mundur: ${q.stepId} setelah ${steps[pr.last].id} (ulang TC = jalankan ulang run).` });
    if (s.action !== q.action) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Aksi ${q.action} berbeda dari plan (${s.action}).` });
    if (!this.targetMatches(s, q)) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Target berbeda dari plan (plan: ${JSON.stringify(s.target).slice(0, 120)}; aktual: ${String((q.el && (q.el.text || q.el.hint)) || q.selector || (q.target && q.target.selector) || q.path || '-').slice(0, 80)}).` });
    const warnings = [];
    if (VALUE_ACTIONS.includes(s.action)) {
      if (s.value !== undefined && s.value !== null) {
        if (q.value === undefined || String(q.value) !== String(s.value))
          return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Nilai berbeda dari plan untuk ${s.action} (data di luar kesepakatan tidak boleh dipakai).` });
      } else if (['fill', 'select', 'upload'].includes(s.action)) warnings.push({ code: 'VALUE_UNLOCKED', reason: `Langkah ${s.id} tidak punya value di plan — nilai tidak dikunci (plan lama).` });
    }
    const declared = s.mutation && s.mutation.category;
    let undeclaredDetected = null;
    if (q.detectedCategory && q.detectedCategory !== 'navigation') {
      const hard = HARD.includes(q.detectedCategory);
      if (!declared) {
        if (!this.authority || hard) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Mutasi ${q.detectedCategory} terdeteksi tetapi tidak dideklarasikan di plan.` });
        undeclaredDetected = q.detectedCategory;
        warnings.push({ code: 'CATEGORY_MISMATCH', reason: `Teks elemen terbaca ${q.detectedCategory}, plan tidak mendeklarasikan mutasi: dijalankan tanpa jendela mutasi (request mutasi dibatalkan network guard).` });
      } else if (RISK.indexOf(q.detectedCategory) > RISK.indexOf(declared)) {
        if (!this.authority || hard) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Mutasi terdeteksi ${q.detectedCategory} lebih berisiko dari deklarasi plan (${declared}).` });
        warnings.push({ code: 'CATEGORY_MISMATCH', reason: `Teks elemen terbaca ${q.detectedCategory}, plan mendeklarasikan ${declared}: kategori plan dipakai.` });
      }
    }
    if (warnings.length) (this.warnings = this.warnings || []).push(...warnings.map(w => ({ t: new Date().toISOString(), tcId: q.tcId, stepId: q.stepId, ...w })));
    return { ok: true, kind: c.kind, step: s, index: idx, declared: declared || null, undeclaredDetected, warnings };
  }

  /** q: {tcId, stepId, action ('tap'|... atau 'device:<aksi>'|'push:<file>'), el:{id,label}, detectedCategory} */
  checkMobile(c, q) {
    const steps = this.steps(c); const idx = steps.findIndex(s => s.id === q.stepId);
    if (idx < 0) return this.violation({ tcId: q.tcId, stepId: q.stepId || null, reason: `Langkah "${q.stepId || '-'}" tidak ada di ${q.tcId}.` });
    const s = steps[idx]; const pr = this.p(q.tcId);
    if (idx < pr.last && !(c.kind === 'charter')) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Urutan mundur: ${q.stepId} setelah ${steps[pr.last].id}.` });
    if (String(q.action).startsWith('device:')) {
      if (`device:${s.device}` !== q.action) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Aksi device ${q.action.slice(7)} berbeda dari plan (${s.device || 'bukan langkah device'}).` });
    } else if (s.do !== q.action && !(q.action === 'type' && s.do === 'clear')) {
      return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Aksi ${q.action} berbeda dari plan (${s.do || Object.keys(s).find(k => MOB_KINDS.includes(k))}).` });
    }
    if (!String(q.action).startsWith('device:') && !this.mobileTargetMatches(s, q)) {
      return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Target berbeda dari plan (plan: ${JSON.stringify(s.target || s.targets).slice(0, 120)}; aktual: id=${q.el?.id || '-'} label=${String(q.el?.label || '-').slice(0, 60)}).` });
    }
    const declared = s.mutation && s.mutation.category;
    if (q.detectedCategory && q.detectedCategory !== 'navigation') {
      if (!declared) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Mutasi ${q.detectedCategory} terdeteksi tetapi tidak dideklarasikan di plan.` });
      if (RISK.indexOf(q.detectedCategory) > RISK.indexOf(declared)) return this.violation({ tcId: q.tcId, stepId: q.stepId, reason: `Mutasi terdeteksi ${q.detectedCategory} lebih berisiko dari deklarasi plan (${declared}).` });
    }
    return { ok: true, kind: c.kind, step: s, index: idx, declared: declared ? s.mutation : null };
  }

  mobileTargetMatches(s, q) {
    const cands = [s.target, ...(s.targets || [])].filter(t => t && Object.keys(t).length);
    if (!cands.length) return true; // back/scroll/wait tanpa target
    const id = String(q.el?.id || '').replace(/^.*:id\//, ''); const label = norm(q.el?.label || '');
    return cands.some(t => {
      if (t.ref || t.position || t.near || t.relativeTo || t.xy || t.type) return true; // di-resolve saat run (bukti before/after untuk anchored)
      if (t.id) { const want = String(t.id).replace(/^.*:id\//, ''); return want.endsWith('*') ? id.startsWith(want.slice(0, -1)) : id === want; }
      if (t.idContains) return id.includes(String(t.idContains));
      if (t.label) return label === norm(t.label) || label.includes(norm(t.label));
      if (t.contains) return label.includes(norm(t.contains));
      if (t.hint) return true;
      return false;
    });
  }

  targetMatches(s, q) {
    const t = s.target || {};
    if (s.action === 'navigate') {
      if (t.urlVar && q.urlVar) return t.urlVar === q.urlVar;
      return Boolean(t.path) && norm(q.path || '').replace(/\/$/, '') === norm(t.path).replace(/\/$/, '');
    }
    if (['reload', 'keyboard', 'scroll'].includes(s.action) && !Object.keys(t).length) return true;
    const qt = q.target || {};
    const qsel = q.selector || qt.selector; // selector boleh dikirim di parameter selector atau target.selector
    if (t.selector && qsel && t.selector === qsel) return true;
    if (t.selector) return false;
    for (const k of ['testId', 'name', 'text', 'label', 'placeholder']) if (t[k] && qt[k] && norm(t[k]) === norm(qt[k])) return true;
    const actual = norm(`${q.el?.text || ''} ${q.el?.hint || ''} ${q.el?.placeholder || ''}`);
    const want = [t.text, t.name, t.label, t.placeholder, t.testId].filter(Boolean).map(norm);
    return want.length > 0 && actual.length > 0 && want.some(w => actual.includes(w) || (w.length > 3 && w.includes(actual)));
  }

  mark(tcId, stepId, outcome) {
    const c = this.cases.get(tcId); if (!c || (c.kind === 'charter' && this.platform === 'web')) return;
    const idx = this.steps(c).findIndex(s => s.id === stepId); if (idx < 0) return;
    const pr = this.p(tcId); pr.last = Math.max(pr.last, idx);
    (outcome === 'executed' ? pr.executed : pr.blocked).add(stepId);
  }

  conformance() {
    const cases = [];
    for (const c of planCases(this.plan)) {
      if (c.kind === 'charter' && this.platform === 'web') { cases.push({ id: c.id, kind: c.kind }); continue; }
      const pr = this.progress.get(c.id) || { executed: new Set(), blocked: new Set() };
      const steps = this.steps(c).filter(s => this.platform !== 'android' || s.do || s.device);
      const planned = steps.map(s => s.id); const optional = new Set(steps.filter(s => s.optional).map(s => s.id));
      cases.push({ id: c.id, kind: c.kind, planned: planned.length, executed: pr.executed.size, blocked: pr.blocked.size,
        notExecuted: planned.filter(x => !pr.executed.has(x) && !pr.blocked.has(x) && !optional.has(x)),
        optionalSkipped: planned.filter(x => optional.has(x) && !pr.executed.has(x) && !pr.blocked.has(x)) });
    }
    return { plan: path.basename(this.file), plan_sha256: this.sha, platform: this.platform, role: this.role, approved_by: this.approval.approved_by, approved_at: this.approval.approved_at,
      mode: this.mode, restricted: Boolean(this.approval.restricted), authority: this.authority, alias: this.approval.alias || null,
      granularity: this.granularity, violations: this.violations, violationCount: this.violations.length, warnings: this.warnings || [],
      valid: this.violations.length === 0, cases };
  }
}
