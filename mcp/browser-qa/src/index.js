#!/usr/bin/env node

/**
 * Browser QA Guard MCP Server
 * Model Context Protocol (MCP) Server for deterministic, secure QA browser automation.
 *  Gate 2  Tab/Domain Guard            Gate 3  Zero-Leak Credential Vault (+ verifikasi login)
 *  Gate 4  Mutation Policy safe | ask | full | full_external (policy.js) + network guard (network-guard.js)
 *          + persetujuan MANUSIA untuk menaikkan mode / mutasi di mode ask (approval.js)
 *  Gate 5  Evidence: screenshot, actions.jsonl, run_results.json, mutation ledger (recorder.js)
 *  Gate 6  RBAC Session Reset          Gate 7  Kunci plan: hanya langkah plan yang disetujui (plan-lock.js)
 *  Audit   Log berantai hash, nilai data (disamarkan/rujukan), respons mutasi + ID resource, data_inventory.json (audit.js)
 */

import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

import { MutationGuard, DomainGuard, CredentialVault } from './guards.js';
import { BrowserManager } from './browser-manager.js';
import { ApprovalBroker, describeAction } from './approval.js';
import { NetworkGuard } from './network-guard.js';
import { loadApprovedPlan, PlanLock } from './plan-lock.js';
import { RunRecorder, STATUSES, FAILURE_CATEGORIES } from './recorder.js';
import { resolveRefs, resolveTarget, logValue, maskText as maskAudit, verifyChain } from './audit.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WORKSPACE_ROOT = path.resolve(__dirname, '../../../'); // mcp/browser-qa/src -> root repo

const credentialVault = new CredentialVault(WORKSPACE_ROOT);
const mutationGuard = new MutationGuard(credentialVault.readRawEnv());
const domainGuard = new DomainGuard(credentialVault.readRawEnv());
const broker = new ApprovalBroker(credentialVault.readRawEnv());
const netGuard = new NetworkGuard(credentialVault.readRawEnv());
const recorder = new RunRecorder();
const browserManager = new BrowserManager({ cdpPort: 9222 });
// Setiap sesi terisolasi baru (per akun) langsung dipasangi network guard
browserManager.onNewContext = (ctx) => { netGuard.attach(ctx, () => mutationGuard.mode); hookContext(ctx); };
let planLock = null;
let runBase = new Date(); // tanggal acuan rujukan {{date:...}} (dicatat di run_meta.date_base)
let lastActionT0 = 0;
let lastTcId = null;

// ---- Dialog browser & toast (fase 3) ----
// beforeunload/alert -> diterima (meninggalkan form yang belum disimpan tidak memutasi data); confirm/prompt -> DITOLAK
// (konfirmasi native bisa berarti "hapus?"), dicatat. Toast direkam lewat MutationObserver agar toast singkat tetap terbaca.
const TOAST_SCRIPT = `(() => { if (window.__qaToastHook) return; window.__qaToastHook = true; window.__qaToasts = [];
  const sel = '[role=alert],[role=status],.toast,[class*=toast],[class*=Toast],[class*=snackbar],.ant-message,[data-sonner-toast],[class*=notification]';
  const grab = el => { const t = (el.innerText || '').trim(); if (t && t.length < 400 && !window.__qaToasts.some(x => x.text === t && Date.now() - x.t < 3000)) window.__qaToasts.push({ t: Date.now(), text: t }); if (window.__qaToasts.length > 200) window.__qaToasts.shift(); };
  const scan = root => { try { if (root.matches && root.matches(sel)) grab(root); root.querySelectorAll && root.querySelectorAll(sel).forEach(grab); } catch (e) {} };
  const start = () => { scan(document.body || document.documentElement); new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && scan(n)))).observe(document.documentElement, { childList: true, subtree: true }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start(); })();`;
function hookPage(p) {
  if (!p || p.__qaHooked) return; p.__qaHooked = true;
  p.on('dialog', async d => {
    const type = d.type(); const accept = type === 'beforeunload' || type === 'alert';
    recorder.action({ tool: 'dialog', type, message: maskAudit(d.message()).slice(0, 160), decision: accept ? 'accepted' : 'dismissed' });
    try { accept ? await d.accept() : await d.dismiss(); } catch { /* */ }
  });
  p.evaluate(TOAST_SCRIPT).catch(() => {});
}
function hookContext(ctx) {
  try { ctx.addInitScript(TOAST_SCRIPT).catch(() => {}); ctx.pages().forEach(hookPage); ctx.on('page', hookPage); } catch { /* */ }
}
async function toastsSince(page, t0) {
  try { return (await page.evaluate(() => window.__qaToasts || [])).filter(x => x.t >= t0 - 250).map(x => maskAudit(x.text).slice(0, 200)); } catch { return []; }
}
const refCtx = () => ({ tag: mutationGuard.tag, env: credentialVault.readRawEnv(), base: runBase });
/** Resolve rujukan ({{TAG}}, {{secret:..}}, {{date:..}}) di value/target/selector. Nilai rahasia tidak pernah dikembalikan ke AI. */
function resolveArgs(args) {
  const ctx = refCtx();
  const v = resolveRefs(args.value, ctx);
  const t = resolveTarget(args.target, ctx);
  const sel = resolveRefs(args.selector, ctx);
  return { value: v.value, target: t.target, selector: sel.value, secret: v.secret || t.secret || sel.secret, refs: [...v.refs, ...t.refs, ...sel.refs] };
}
/** Teks layar + nilai field yang terlihat (bukan password) — untuk verifikasi penerima & record. Tidak dikirim ke AI/log. */
async function screenWithInputs(page) {
  return page.evaluate(() => {
    const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const vals = [...document.querySelectorAll('input:not([type=password]):not([type=hidden]),textarea,select')].filter(vis)
      .map(el => (el.tagName === 'SELECT' ? (el.selectedOptions[0] || {}).text || '' : el.value || '')).filter(Boolean);
    return `${(document.body?.innerText || '').slice(0, 20000)}\n${vals.join('\n').slice(0, 5000)}`;
  }).catch(() => '');
}
const approvedScopes = new Set(); // TC yang mutasinya disetujui user lewat pilihan "semua mutasi TC ini" (tanpa plan)

const reloadPolicy = () => {
  const env = credentialVault.readRawEnv();
  mutationGuard.reload(env); domainGuard.reload(env); broker.reload(env); netGuard.reload(env);
  return env;
};
const rel = p => (p ? path.relative(WORKSPACE_ROOT, p) : p);
const ensureRun = (featureName) => {
  if (featureName || !browserManager.evidenceDir) browserManager.setEvidenceDirectory(featureName || 'browser', WORKSPACE_ROOT);
  mutationGuard.setLedgerFile(path.join(browserManager.evidenceDir, 'mutation_ledger.jsonl'));
  recorder.setDir(browserManager.evidenceDir);
  return rel(mutationGuard.ledgerFile);
};
const json = (obj, isError = false) => ({ ...(isError ? { isError: true } : {}), content: [{ type: 'text', text: JSON.stringify(obj, null, 2) }] });
const maskText = maskAudit;
const urlInfo = (u) => { try { const x = new URL(u); return { path: x.pathname + (x.search ? '?…' : ''), host: x.hostname.length > 6 ? `${x.hostname.slice(0, 4)}***` : '***' }; } catch { return { path: String(u || '').slice(0, 60), host: null }; } };
const needPage = () => {
  if (!browserManager.activePage || browserManager.activePage.isClosed()) throw new Error('Browser page belum aktif. Panggil qa_init_browser terlebih dahulu.');
  return browserManager.activePage;
};
const baseUrl = (env) => domainGuard.targetUrl || env.E2E_BASE_URL_STAGING || env.BASE_URL_STAGING || '';

/** Info elemen untuk Gate 4 & kunci plan. */
async function elementInfo(locator) {
  try {
    return await locator.evaluate((el) => {
      const txt = (el.innerText || (el.type === 'password' ? '' : el.value) || el.getAttribute('aria-label') || el.getAttribute('title') || '').trim();
      const box = el.closest('tr,li,[role=row],[role=listitem],[role=dialog],dialog,.modal,[class*=modal],[class*=drawer],article,form');
      const a = el.closest('a[href]'); const href = a ? a.getAttribute('href') || '' : '';
      const icon = el.querySelector('svg[data-icon],svg[aria-label],i[class],[class*=icon]');
      const hint = [el.getAttribute('aria-label'), el.getAttribute('title'), el.getAttribute('data-testid'), el.getAttribute('data-test-id'), el.id,
        typeof el.className === 'string' ? el.className : '', icon && (icon.getAttribute('data-icon') || icon.getAttribute('aria-label') || icon.getAttribute('class'))]
        .filter(Boolean).join(' ').replace(/[-_]/g, ' ').slice(0, 200);
      const tag = el.tagName.toLowerCase();
      const role = el.getAttribute('role') || (tag === 'button' ? 'button' : tag === 'a' ? 'link' : tag === 'select' ? 'combobox' : '');
      return {
        text: txt.slice(0, 200), ctx: box ? (box.innerText || '').slice(0, 2000) : '', isLink: Boolean(a) && !/^(#|javascript:)/i.test(href) && !el.closest('button'),
        inForm: Boolean(el.closest('form')), tag, role, inRow: Boolean(el.closest('tr,[role=row],li,[role=listitem]')),
        editable: /^(input|textarea|select)$/.test(tag) || el.isContentEditable, hint, placeholder: el.getAttribute('placeholder') || '',
      };
    }, null, { timeout: 3000 });
  } catch { return {}; }
}

/** Locator dari selector CSS/Playwright atau target semantik {ref|testId|role+name|label|placeholder|text|selector}. */
function buildLocator(page, { selector, target }) {
  const t = target || {};
  const exact = Boolean(t.exact);
  if (t.ref) return page.locator(`[data-qa-ref="${String(t.ref).replace(/"/g, '')}"]`);
  if (t.testId) return page.locator(`[data-testid="${t.testId}"], [data-test-id="${t.testId}"], [data-test="${t.testId}"]`);
  if (t.role) return page.getByRole(t.role, t.name ? { name: t.name, exact } : {});
  if (t.label) return page.getByLabel(t.label, { exact });
  if (t.placeholder) return page.getByPlaceholder(t.placeholder, { exact });
  if (t.text) return page.getByText(t.text, { exact });
  if (t.selector) return page.locator(t.selector);
  if (selector) return page.locator(selector);
  return null;
}

/** Resolve tepat satu elemen terlihat; ambigu -> tidak ditebak (akurasi). */
async function resolveOne(page, args, timeout = 8000) {
  const loc = buildLocator(page, args);
  if (!loc) return { ok: false, status: 'FAILED', reason: 'selector/target kosong.' };
  await loc.first().waitFor({ state: 'attached', timeout }).catch(() => {});
  const n = await loc.count().catch(() => 0);
  if (!n) return { ok: false, status: 'FAILED', reason: 'Elemen tidak ditemukan di halaman.' };
  if (Number.isInteger(args.index)) return { ok: true, locator: loc.nth(args.index), count: n };
  const visible = [];
  for (let i = 0; i < Math.min(n, 25); i++) if (await loc.nth(i).isVisible().catch(() => false)) visible.push(i);
  if (visible.length === 1) return { ok: true, locator: loc.nth(visible[0]), count: n };
  if (!visible.length) return n === 1 ? { ok: true, locator: loc.nth(0), count: n, hidden: true } : { ok: false, status: 'FAILED', reason: `Elemen ditemukan (${n}) tetapi tidak terlihat.` };
  const candidates = [];
  for (const i of visible.slice(0, 6)) candidates.push({ index: i, text: maskText(((await loc.nth(i).innerText().catch(() => '')) || '').slice(0, 60)) });
  return { ok: false, status: 'AMBIGUOUS', reason: `${visible.length} elemen terlihat cocok — perjelas target (role+name/testId) atau kirim index.`, candidates };
}

async function snap(tcId, stepId, suffix) {
  if (!tcId) return null;
  if (!browserManager.evidenceDir) ensureRun();
  return rel(await browserManager.captureScreenshot(`${tcId}_${stepId || 'step'}_${suffix}`).catch(() => null));
}

/** Persetujuan manusia untuk aksi yang menunggu approval (mode ask). */
async function obtainApproval({ tcId, stepId, action, guard, el, page, value, declared }) {
  if (planLock && declared) {
    const allowUntagged = Boolean(declared.allowUntagged);
    if (planLock.granularity === 'plan') return { approved: true, decision: 'plan', channel: 'plan-approval', allowUntagged };
    if (planLock.granularity === 'tc' && planLock.approvedScopes.has(tcId)) return { approved: true, decision: 'plan-tc', channel: 'plan-approval-tc', allowUntagged };
    if (planLock.granularity === 'tc') {
      const c = planLock.cases.get(tcId);
      const muts = (c.steps || []).filter(s => s.mutation && s.mutation.category !== 'navigation').map(s => `- ${s.id}: ${s.action} ${JSON.stringify(s.target).slice(0, 60)} [${s.mutation.category}${s.mutation.allowUntagged ? ', TANPA TAG' : ''}]`);
      const dec = await broker.request({ kind: 'tc', title: `Persetujuan mutasi TC ${tcId}`, options: ['approve_scope', 'reject', 'stop'],
        lines: [`Plan: ${path.basename(planLock.file)} (mode ask, per-TC)`, `TC ${tcId} akan menjalankan mutasi berikut:`, ...muts, `TAG run: ${mutationGuard.tag}`] });
      if (dec.approved) planLock.approvedScopes.add(tcId);
      return { ...dec, allowUntagged: dec.approved && allowUntagged };
    }
  }
  if (!planLock && tcId && approvedScopes.has(tcId) && !guard.untagged) return { approved: true, decision: 'scope', channel: 'scope-tc', allowUntagged: false };
  const untaggedOk = guard.untagged && (!planLock || (declared && declared.allowUntagged));
  const options = guard.untagged ? (untaggedOk ? ['approve_untagged', 'reject', 'stop'] : ['reject', 'stop']) : (planLock ? ['approve', 'reject', 'stop'] : ['approve', 'approve_scope', 'reject', 'stop']);
  const dec = await broker.request({ kind: 'action', title: `Persetujuan mutasi — ${tcId || 'tanpa TC'}`, options,
    lines: describeAction({ tcId, step: stepId, action, category: guard.category, elementText: el.editable ? (el.placeholder || el.hint) : (el.text || el.hint), contextText: el.ctx, url: page.url(), tag: mutationGuard.tag, untagged: guard.untagged, value }) });
  if (dec.decision === 'approve_scope' && tcId) approvedScopes.add(tcId);
  return dec;
}

const server = new Server({ name: 'browser-qa-guard', version: '2.0.0' }, { capabilities: { tools: {} } });

const TARGET_SCHEMA = {
  type: 'object',
  description: 'Target semantik (lebih akurat dari CSS). Prioritas: ref (dari qa_snapshot) > testId > role(+name) > label > placeholder > text > selector. exact:true untuk cocok persis.',
  properties: { ref: { type: 'string' }, testId: { type: 'string' }, role: { type: 'string' }, name: { type: 'string' }, label: { type: 'string' }, placeholder: { type: 'string' }, text: { type: 'string' }, selector: { type: 'string' }, exact: { type: 'boolean' } },
};

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    { name: 'qa_check_browser_state', description: 'Gate 2: Memeriksa apakah Chrome CDP aktif pada port 9222 dan mendaftar tab terbuka (path saja, host disamarkan) untuk mencegah tab hijacking.', inputSchema: { type: 'object', properties: {} } },
    {
      name: 'qa_init_browser',
      description: 'Gate 2: Meluncurkan Chrome (jika belum aktif) / menyambung ke tab. Pakai urlVar (nama variabel di file rahasia profil, mis. E2E_BASE_URL_STAGING) agar AI tidak perlu tahu host asli. Domain allowlist dari .env; host QA_PROD_HOSTS_DENY selalu ditolak. Memasang network guard. Respons memuat kebijakan mutasi & status saluran persetujuan untuk ditampilkan ke user.',
      inputSchema: { type: 'object', properties: {
        urlVar: { type: 'string', description: 'Nama variabel URL di file rahasia profil (disarankan)' },
        targetUrl: { type: 'string', description: 'URL target staging (legacy; host akan terlihat oleh AI)' },
        autoLaunch: { type: 'boolean', default: true }, selectedTabId: { type: 'string', description: '(diabaikan) tab yang ada tidak dipakai — selalu sesi terisolasi' },
        cleanExtraTabs: { type: 'boolean', default: false, description: 'Tutup tab tambahan di sesi milik server ini (tab user/run lain tidak disentuh)' },
        featureName: { type: 'string', description: 'Nama fitur (folder run evidence)' } } },
    },
    { name: 'qa_list_available_roles', description: 'Gate 3: Daftar role di file rahasia profil dengan username tersamar & password tidak pernah ditampilkan. hasAmbiguity=true -> tanya user suffix mana.', inputSchema: { type: 'object', properties: {} } },
    {
      name: 'qa_set_mutation_permission',
      description: 'Gate 4: safe = read-only; ask = setiap mutasi menunggu persetujuan user; full = create/update/delete nyata (update/delete hanya data ber-TAG); full_external = full + kirim/broadcast ke QA_TEST_RECIPIENT_ALLOWLIST. MENAIKKAN mode memunculkan dialog persetujuan di komputer user (AI tidak bisa menyetujui sendiri; tanpa dialog = ditolak). Menurunkan mode selalu boleh. Saat plan terkunci, mode mengikuti plan.',
      inputSchema: { type: 'object', properties: {
        mode: { type: 'string', enum: ['safe', 'ask', 'full', 'full_external'] }, allow_mutation: { type: 'boolean', description: 'Legacy: true = full, false = safe' },
        data_tag: { type: 'string' }, featureName: { type: 'string' }, confirmed_by: { type: 'string', description: 'Catatan saja — persetujuan sah hanya dari dialog' } } },
    },
    { name: 'qa_get_mutation_ledger', description: 'Gate 5: Ringkasan mutasi (dijalankan/diblokir/disetujui), network guard, dan petunjuk teardown data ber-TAG.', inputSchema: { type: 'object', properties: {} } },
    {
      name: 'qa_login_role',
      description: 'Gate 3: Autofill & submit login tanpa membocorkan password, lalu MEMVERIFIKASI login (QA_LOGIN_SUCCESS_SELECTOR / QA_LOGIN_SUCCESS_URL_PATTERN di profil, atau heuristik: field password hilang & URL bukan /login). Role ambigu tanpa suffix -> NEEDS_DECISION.',
      inputSchema: { type: 'object', properties: { role: { type: 'string' }, suffix: { type: 'string' }, usernameSelector: { type: 'string' }, passwordSelector: { type: 'string' }, submitSelector: { type: 'string' } }, required: ['role'] },
    },
    {
      name: 'qa_navigate',
      description: 'Navigasi ke path relatif (dari base URL staging), urlVar, atau URL absolut — dicek domain guard. Saat plan terkunci wajib tcId+stepId langkah navigate di plan.',
      inputSchema: { type: 'object', properties: { path: { type: 'string' }, urlVar: { type: 'string' }, url: { type: 'string' }, tcId: { type: 'string' }, stepId: { type: 'string' } } },
    },
    {
      name: 'qa_snapshot',
      description: 'Membaca halaman tanpa menebak: judul, path, heading, dialog, toast, elemen interaktif (ref, role, nama, placeholder, testId, dalam baris?), dan contoh teks (email/telepon disamarkan). Gunakan ref sebagai target {ref} di aksi/assert.',
      inputSchema: { type: 'object', properties: { scopeSelector: { type: 'string' }, maxItems: { type: 'number', default: 80 }, includeText: { type: 'boolean', default: true } } },
    },
    { name: 'qa_read_text', description: 'Membaca teks elemen/halaman (disamarkan) untuk dibandingkan dengan expected.', inputSchema: { type: 'object', properties: { selector: { type: 'string' }, target: TARGET_SCHEMA, maxChars: { type: 'number', default: 2000 } } } },
    {
      name: 'qa_execute_action',
      description: 'Gate 4/7: Aksi UI dengan guard mutasi (teks/ikon/konteks baris + network guard) dan kunci plan. Saat plan terkunci: target dan value wajib SAMA dengan plan (bentuk mentah, termasuk rujukan {{TAG}} / {{secret:KEY}} / {{date:+35d|id-long}} — guard yang me-resolve, nilai rahasia tidak pernah tampil); selector boleh di parameter selector atau target.selector. Elemen ambigu tidak ditebak (AMBIGUOUS). Respons memuat request mutasi (status + ID resource), toast, console error & request gagal selama aksi.',
      inputSchema: { type: 'object', properties: {
        action: { type: 'string', enum: ['click', 'dblclick', 'fill', 'select', 'check', 'uncheck', 'press', 'keyboard', 'upload', 'hover', 'reload', 'scroll', 'wait_for_selector'] },
        selector: { type: 'string', description: 'Selector CSS/Playwright (role=button[name="Simpan"], text=..., [data-testid=...])' },
        target: TARGET_SCHEMA, index: { type: 'number', description: 'Pilih kandidat ke-n bila AMBIGUOUS (dari candidates)' },
        value: { type: 'string', description: 'fill/select: nilai; press/keyboard: tombol (Enter, Escape, Delete); upload: nama file di test-data/files fitur atau runner-skill/testcase-support/fixtures/; scroll: up|down' },
        isMutation: { type: 'boolean', default: false },
        mutationType: { type: 'string', enum: ['create', 'update', 'delete', 'state_change', 'external', 'financial', 'session_end', 'navigation'], description: 'Hanya menaikkan risiko. "navigation" (menurunkan create) hanya sah bila dideklarasikan plan; tanpa plan, network guard membatalkan request mutasi apa pun selama aksi.' },
        tcId: { type: 'string' }, stepId: { type: 'string' }, step: { type: 'string', description: 'Legacy alias stepId' } }, required: ['action'] },
    },
    {
      name: 'qa_assert_element',
      description: 'Gate 5: Verifikasi UI terstruktur (PASSED/FAILED + nilai aktual; tidak melempar error). Tipe: visible, hidden/not_visible, contains_text, text_visible (teks di mana saja), text_not_visible, value_equals, attribute_equals (attribute=nama), count_equals, enabled, disabled, url_contains, toast_seen (toast sejak aksi terakhir, walau sudah hilang). expectedValue/target boleh memuat {{TAG}}, {{secret:KEY}}, {{date:..}}. Screenshot otomatis saat FAILED bila tcId diisi; isi tcId+stepId agar tercatat apakah assertion tertulis di plan.',
      inputSchema: { type: 'object', properties: {
        assertionType: { type: 'string', enum: ['visible', 'hidden', 'not_visible', 'contains_text', 'text_visible', 'text_not_visible', 'value_equals', 'attribute_equals', 'count_equals', 'enabled', 'disabled', 'url_contains', 'toast_seen'] },
        selector: { type: 'string' }, target: TARGET_SCHEMA, expectedValue: { type: 'string' }, attribute: { type: 'string' },
        timeoutMs: { type: 'number', default: 5000 }, tcId: { type: 'string' }, stepId: { type: 'string' } }, required: ['assertionType'] },
    },
    {
      name: 'qa_capture_evidence',
      description: 'Gate 5: Screenshot bukti ke folder run fitur (projects/<slug>/features/<fitur>/runs/run_.../).',
      inputSchema: { type: 'object', properties: { featureName: { type: 'string' }, tcId: { type: 'string' }, stepName: { type: 'string' },
        status: { type: 'string', enum: [...STATUSES, 'END'] }, fullPage: { type: 'boolean', default: false } }, required: ['tcId', 'stepName', 'status'] },
    },
    {
      name: 'qa_record_result',
      description: 'Gate 5: Catat hasil akhir per TC ke run_results.json (bahan laporan & verdict). Status standar: PASSED, PASSED (LOW CONFIDENCE), PARTIAL TEST WITH REASON, FAILED (+failure_category product|script|environment|data), BLOCKED, NOT IN SCOPE, SKIP WITH REASON. Saat plan terkunci, TC harus ada di plan.',
      inputSchema: { type: 'object', properties: { tcId: { type: 'string' }, title: { type: 'string' }, priority: { type: 'string' }, status: { type: 'string', enum: STATUSES },
        failure_category: { type: 'string', enum: FAILURE_CATEGORIES }, layers: { type: 'object', description: '{ui:"PASSED", api:"NOT IN SCOPE", db:"NOT IN SCOPE"}' },
        notes: { type: 'string' }, evidence: { type: 'array', items: { type: 'string' } } }, required: ['tcId', 'status'] },
    },
    { name: 'qa_get_page_signals', description: 'Console error, request gagal (4xx/5xx), dan keputusan network guard (path saja) — bahan failure_category.', inputSchema: { type: 'object', properties: { sinceMs: { type: 'number', description: 'Hanya sinyal N ms terakhir' } } } },
    {
      name: 'qa_load_plan',
      description: 'Gate 7: Memuat plan yang sudah DISETUJUI user (node scripts/qa_plan_approve.mjs). Memverifikasi sha256 & tanda tangan; sejak itu hanya langkah plan yang boleh dijalankan (PLAN_VIOLATION bila di luar plan) dan mode mutasi mengikuti plan.',
      inputSchema: { type: 'object', properties: { planPath: { type: 'string' }, featureName: { type: 'string' } }, required: ['planPath'] },
    },
    { name: 'qa_plan_status', description: 'Gate 7: Kepatuhan plan sejauh ini (langkah direncanakan/dijalankan/diblokir/pelanggaran).', inputSchema: { type: 'object', properties: {} } },
    {
      name: 'qa_probe_targets',
      description: 'Readiness (read-only): cek banyak target sekaligus di halaman aktif — jumlah elemen cocok & terlihat per target, tanpa klik. Untuk membuka modal/form di balik tombol "Buat…" saat safe mode pakai qa_execute_action mutationType "navigation" (network guard membatalkan request mutasi). Hasil ditulis ke probe_results.json (bahan qa_selectors.py harvest-probe).',
      inputSchema: { type: 'object', properties: { page: { type: 'string', description: 'Label halaman/kunci registry (mis. form_page)' },
        targets: { type: 'array', items: { type: 'object', properties: { key: { type: 'string' }, selector: { type: 'string' }, target: TARGET_SCHEMA } } } }, required: ['targets'] },
    },
    { name: 'qa_reset_session', description: 'Gate 6: Buang sesi aktif dan buka sesi terisolasi kosong baru (mode, TAG, dan kunci plan dipertahankan). Berganti role cukup qa_login_role (sesi terpisah per akun).', inputSchema: { type: 'object', properties: {} } },
    { name: 'qa_close_browser', description: 'Post-flight: tulis plan_conformance.json, network_signals.json, ringkasan ledger; reset izin mutasi ke safe; tutup semua sesi terisolasi milik server (login tidak tertinggal); Chrome ditutup bila diluncurkan server ini atau sudah idle — tab lain yang berisi halaman (aplikasi/run lain) tidak disentuh.', inputSchema: { type: 'object', properties: {} } },
  ],
}));

const H = {};

H.qa_check_browser_state = async () => {
  const isAlive = await browserManager.isCdpAlive();
  const tabs = isAlive ? await browserManager.getOpenTabs() : [];
  reloadPolicy();
  return json({ cdpActive: isAlive, tabs: tabs.map(t => ({ id: t.id, title: maskText(t.title).slice(0, 60), ...urlInfo(t.url), staging: domainGuard.check(t.url).ok })),
    approvalChannel: broker.status(), message: isAlive ? 'Tab yang ada TIDAK dipakai (bisa milik aplikasi/run lain): qa_init_browser membuka sesi terisolasi sendiri, dan qa_login_role membuka sesi terisolasi per akun.' : 'Chrome belum aktif; qa_init_browser akan meluncurkannya.' });
};

H.qa_init_browser = async (args) => {
  const env = reloadPolicy();
  const { autoLaunch = true, selectedTabId, cleanExtraTabs = false, featureName } = args;
  const targetUrl = args.urlVar ? env[args.urlVar] : args.targetUrl;
  if (!targetUrl) return json({ status: 'NEEDS_DECISION', reason: args.urlVar ? `Variabel ${args.urlVar} tidak ada di file rahasia profil.` : 'Isi urlVar (disarankan) atau targetUrl.',
    urlVars: Object.keys(env).filter(k => /URL/.test(k) && /^https?:/.test(env[k] || '')) }, true);
  const dg = domainGuard.check(targetUrl);
  if (!dg.ok) return json({ status: 'DOMAIN_GUARD_REJECT', target: urlInfo(targetUrl), reason: dg.reason }, true);
  domainGuard.setTargetUrl(targetUrl);
  if (autoLaunch) await browserManager.launchChrome(targetUrl);
  const conn = await browserManager.connect(targetUrl, selectedTabId);
  if (cleanExtraTabs) await browserManager.cleanExtraTabs();
  if (featureName) ensureRun(featureName);
  recorder.meta({ executor: 'browser-qa-guard', alias: env.QA_ACTIVE_PROFILE || null, environment: env.E2E_ENV || 'staging', feature: featureName || browserManager.evidenceFeature || null, started_at: new Date().toISOString(), mutation_mode: mutationGuard.mode, network_guard: netGuard.mode });
  return json({ status: 'READY', ...urlInfo(conn.currentUrl), pageTitle: maskText(conn.title), domainCheck: { ok: domainGuard.check(conn.currentUrl || targetUrl).ok },
    mutationPolicy: mutationGuard.summary(), networkGuard: netGuard.summary(), approvalChannel: broker.status(), planLocked: Boolean(planLock),
    session: { isolated: true, note: conn.tabIdIgnored ? 'selectedTabId diabaikan: tab yang ada tidak dipakai.' : 'Sesi terisolasi (tanpa cookie/login sebelumnya). Login per akun lewat qa_login_role (sesi terpisah per akun).' },
    message: 'Browser siap. Tampilkan mutationPolicy & approvalChannel ke user sebelum eksekusi.' });
};

H.qa_list_available_roles = async () => json({ availableRoles: credentialVault.listAvailableRoles(), notice: 'Password tidak pernah ditampilkan ke AI.' });

H.qa_set_mutation_permission = async (args) => {
  const { mode, allow_mutation, data_tag, featureName } = args;
  reloadPolicy();
  if (!mode && typeof allow_mutation !== 'boolean') return json({ status: 'CURRENT_POLICY', ...mutationGuard.summary(), approvalChannel: broker.status(), planLocked: Boolean(planLock), networkGuard: netGuard.summary() });
  const target = mode || (allow_mutation ? 'full' : 'safe');
  if (!planLock && target !== 'safe' && reloadPolicy().QA_ALLOW_MODE_WITHOUT_PLAN !== 'true') {
    return json({ status: 'PLAN_REQUIRED', requestedMode: target, reason: 'Izin mutasi diberikan sekali di awal lewat persetujuan plan (daftar mutasi per TC). Buat plan: python3 scripts/qa_plan.py init <02-testcases.md> --platform web --role <role> --mode full, setujui (node scripts/qa_plan_approve.mjs), lalu qa_load_plan.', ...mutationGuard.summary() });
  }
  if (planLock && target !== 'safe') return json({ status: 'PLAN_LOCKED', reason: `Plan terkunci (${path.basename(planLock.file)}): mode mengikuti plan (${planLock.mode}). Ubah lewat plan baru + persetujuan ulang.`, ...mutationGuard.summary() }, true);
  if (target !== 'safe' && browserManager.activePage) {
    const dg = domainGuard.check(browserManager.activePage.url());
    if (!dg.ok) return json({ status: 'DOMAIN_GUARD_REJECT', reason: `Mode ${target} ditolak: halaman aktif bukan staging. ${dg.reason}` }, true);
  }
  if (mutationGuard.needsApprovalFor(target)) {
    const dec = await broker.request({ kind: 'mode', title: 'Persetujuan mode mutasi (browser)', options: ['approve', 'reject'],
      lines: [`Agent meminta menaikkan mode mutasi: ${mutationGuard.mode} -> ${target}.`, `Batas atas .env: ${mutationGuard.maxMode}.`,
        target === 'ask' ? 'ask: setiap aksi mutasi akan ditanyakan lagi sebelum dijalankan.' : `${target}: create/update/delete/ubah status dijalankan nyata di staging tanpa ditanya per aksi (update/delete hanya data ber-TAG; finansial tetap diblokir).`,
        `Fitur: ${featureName || browserManager.evidenceFeature || '-'}`] });
    if (featureName || browserManager.evidenceDir) ensureRun(featureName);
    mutationGuard.record({ status: dec.approved ? 'APPROVED' : 'REJECTED', category: 'policy', target, channel: dec.channel, reason: dec.reason });
    if (!dec.approved) return json({ status: 'APPROVAL_REJECTED', requestedMode: target, reason: dec.reason || 'Ditolak user.', channel: dec.channel, ...mutationGuard.summary() });
  }
  let res;
  try { res = mutationGuard.setMode(target, { actor: target === 'safe' ? 'agent (menurunkan)' : 'user (dialog)', tag: data_tag }); }
  catch (e) { return json({ status: 'ERROR', error: e.message, ...mutationGuard.summary() }, true); }
  const ledger = (res.mode !== 'safe' || featureName) ? ensureRun(featureName) : null;
  mutationGuard.record({ status: 'POLICY', category: 'policy', target: res.mode });
  recorder.meta({ mutation_mode: res.mode, data_tag: res.dataTag });
  return json({ status: 'POLICY_UPDATED', ...res, ledgerFile: ledger });
};

H.qa_get_mutation_ledger = async () => json({ ...mutationGuard.ledgerSummary(), ledgerFile: rel(mutationGuard.ledgerFile), networkGuard: netGuard.summary(), planLocked: Boolean(planLock) });

H.qa_login_role = async (args) => {
  const { role, suffix, usernameSelector, passwordSelector, submitSelector } = args;
  const env = reloadPolicy();
  const roles = credentialVault.listAvailableRoles().find(r => r.role === String(role).toLowerCase());
  if (!suffix && roles && roles.hasAmbiguity) return json({ status: 'NEEDS_DECISION', role, reason: `Role ${role} punya ${roles.count} kredensial — tanyakan user lalu panggil ulang dengan suffix.`, options: roles.options.map(o => ({ suffix: o.suffix, maskedUsername: o.maskedUsername })) });
  const creds = credentialVault.getCredentialsForRole(role, suffix);
  if (!creds || !creds.username) return json({ status: 'MISSING_CREDENTIAL', reason: `Kredensial role "${role}"${suffix ? ` (suffix ${suffix})` : ''} tidak ada di file rahasia profil.` }, true);
  // 1 run = 1 role (keputusan user): sesi terisolasi untuk satu akun; role/akun lain = run baru.
  const sessionKey = `${String(role).toLowerCase()}:${creds.key}`;
  if (planLock && planLock.role && String(role).toLowerCase() !== planLock.role) {
    return json({ status: 'PLAN_VIOLATION', reason: `Plan ini untuk role ${planLock.role}; login role ${role} di luar plan (1 run = 1 role).` }, true);
  }
  const loggedIn = [...browserManager.sessions.entries()].find(([, v]) => v.loggedIn && !v.page.isClosed());
  if (loggedIn && loggedIn[0] !== sessionKey) {
    return json({ status: 'ONE_ROLE_PER_RUN', reason: `Run ini sudah login sebagai ${loggedIn[1].role} (${loggedIn[1].account}). 1 run = 1 role: qa_close_browser lalu mulai run baru untuk role ${role}.` }, true);
  }
  if (loggedIn) {
    await browserManager.openSession(sessionKey);
    return json({ status: 'LOGIN_OK', verified: true, reused: true, role, keyUsed: creds.key, sessionKey, ...urlInfo(browserManager.activePage.url()), note: 'Sudah login dengan akun ini di run ini.' });
  }
  if (!browserManager.browser) return json({ status: 'ERROR', reason: 'Browser belum siap — panggil qa_init_browser dulu.' }, true);
  await browserManager.openSession(sessionKey, { fresh: true });
  const page = needPage();
  const base = baseUrl(env);
  if (base) await page.goto(base, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
  const uSel = usernameSelector || 'input[type="email"], input[name="username"], input[name="email"], input[id="username"], input[id="email"], input[autocomplete="username"]';
  const pSel = passwordSelector || 'input[type="password"], input[name="password"], input[id="password"]';
  const sSel = submitSelector || 'button[type="submit"], button:has-text("Login"), button:has-text("Masuk"), button:has-text("Sign in"), input[type="submit"]';
  try { await page.waitForSelector(uSel, { timeout: 10000 }); }
  catch { return json({ status: 'LOGIN_FAILED', verified: true, sessionKey, reason: 'Form login tidak muncul di sesi baru (sesi selalu kosong): aplikasi login otomatis atau form berbeda — akun yang aktif tidak bisa dipastikan. Isi usernameSelector bila form berbeda; TC terkait BLOCKED.', ...urlInfo(page.url()) }); }
  netGuard.allowWindow(15000, 'login');
  // Form login SPA bisa di-render ulang (hydration) setelah field pertama diisi → isian hilang.
  // Tunggu halaman tenang, isi, lalu verifikasi nilai; isi ulang bila hilang (maks 3x).
  await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
  for (let i = 0; i < 3; i++) {
    await page.locator(uSel).first().fill(creds.username);
    await page.locator(pSel).first().fill(creds.password);
    await page.waitForTimeout(300);
    const uOk = (await page.locator(uSel).first().inputValue().catch(() => '')) === creds.username;
    const pOk = (await page.locator(pSel).first().inputValue().catch(() => '')) === creds.password;
    if (uOk && pOk) break;
    await page.waitForTimeout(700);
  }
  await page.locator(sSel).first().click({ timeout: 10000 });
  await page.waitForLoadState('domcontentloaded', { timeout: 10000 }).catch(() => {});
  let ok = false; const deadline = Date.now() + 12000;
  while (Date.now() < deadline) {
    if (env.QA_LOGIN_SUCCESS_SELECTOR) ok = await page.locator(env.QA_LOGIN_SUCCESS_SELECTOR).first().isVisible().catch(() => false);
    else if (env.QA_LOGIN_SUCCESS_URL_PATTERN) ok = new RegExp(env.QA_LOGIN_SUCCESS_URL_PATTERN).test(page.url());
    else ok = !/\/(login|signin|sign-in|auth)\b/i.test(new URL(page.url()).pathname) && !(await page.locator('input[type="password"]:visible').count().catch(() => 0));
    if (ok) break;
    await page.waitForTimeout(500);
  }
  netGuard.closeWindows();
  const errText = ok ? '' : await page.locator('[role="alert"], .error, [class*="error"], .ant-message, .toast').first().innerText({ timeout: 1000 }).catch(() => '');
  recorder.action({ tool: 'login', role, key: creds.key, status: ok ? 'LOGIN_OK' : 'LOGIN_FAILED' });
  if (ok) { const ss = browserManager.currentSession; ss.loggedIn = true; ss.account = creds.key; ss.role = String(role).toLowerCase(); }
  return json({ status: ok ? 'LOGIN_OK' : 'LOGIN_FAILED', verified: true, role, keyUsed: creds.key, sessionKey, username: creds.username.slice(0, 2) + '***', ...urlInfo(page.url()),
    reason: ok ? undefined : `Masih di halaman login / indikator sukses tidak muncul${errText ? ` (pesan: ${maskText(errText).slice(0, 100)})` : ''}. Status TC terkait: BLOCKED (environment/data).` });
};

H.qa_navigate = async (args) => {
  const env = reloadPolicy(); const page = needPage();
  const { tcId } = args; const stepId = args.stepId;
  let url = args.url || (args.urlVar ? env[args.urlVar] : null);
  if (!url && args.path) { try { url = new URL(args.path, baseUrl(env)).toString(); } catch { url = null; } }
  if (!url) return json({ status: 'FAILED', reason: 'Isi path (relatif base URL staging), urlVar, atau url.' });
  if (planLock) {
    const pc = planLock.check({ tcId, stepId, action: 'navigate', path: args.path || urlInfo(url).path, urlVar: args.urlVar });
    if (!pc.ok) { ensureRun(); mutationGuard.record({ status: 'PLAN_VIOLATION', category: 'plan', tcId, step: stepId, reason: pc.reason }); recorder.action({ tool: 'navigate', tcId, stepId, status: 'PLAN_VIOLATION', reason: pc.reason }); return json(pc); }
  }
  const dg = domainGuard.check(url);
  if (!dg.ok) { recorder.action({ tool: 'navigate', tcId, stepId, status: 'DOMAIN_GUARD_REJECT' }); return json({ status: 'DOMAIN_GUARD_REJECT', target: urlInfo(url), reason: dg.reason }); }
  mutationGuard.clearRecentContext(); if (tcId) lastTcId = tcId;
  const t0 = Date.now();
  let error = null;
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(e => { error = e.message.split('\n')[0]; });
  const after = domainGuard.check(page.url());
  if (!after.ok && mutationGuard.mode !== 'safe') { const prev = mutationGuard.mode; mutationGuard.setMode('safe', { actor: 'domain-guard' }); mutationGuard.record({ status: 'DOMAIN_VIOLATION', category: 'domain', target: urlInfo(page.url()).path, tcId, step: stepId, previousMode: prev }); }
  if (planLock) planLock.mark(tcId, stepId, error ? 'blocked' : 'executed');
  recorder.action({ tool: 'navigate', tcId, stepId, path: urlInfo(page.url()).path, status: error ? 'FAILED' : 'DONE', error });
  const sig = netGuard.signals(t0);
  return json({ status: error ? 'FAILED' : 'DONE', ...urlInfo(page.url()), title: maskText(await page.title().catch(() => '')), error, domainOk: after.ok,
    failedResponses: sig.failedResponses.map(f => `${f.method} ${f.path} -> ${f.status}`).slice(0, 8), consoleErrors: sig.consoleErrors.map(c => maskText(c.text).slice(0, 160)).slice(0, 5) });
};

H.qa_snapshot = async ({ scopeSelector, maxItems = 80, includeText = true } = {}) => {
  const page = needPage();
  const data = await page.evaluate(({ scopeSelector, maxItems, includeText }) => {
    const root = scopeSelector ? document.querySelector(scopeSelector) : document.body;
    if (!root) return { error: `scopeSelector ${scopeSelector} tidak ditemukan` };
    const vis = el => { const r = el.getBoundingClientRect(); const st = getComputedStyle(el); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'; };
    const items = []; let n = window.__qaRefBase || 0;
    const sel = 'a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], [role=tab], [role=menuitem], [role=checkbox], [role=switch], [role=option], [role=combobox], [contenteditable=true], [onclick]';
    for (const el of root.querySelectorAll(sel)) {
      if (!vis(el)) continue;
      if (items.length >= maxItems) break;
      let ref = el.getAttribute('data-qa-ref');
      if (!ref) { ref = String(++n); el.setAttribute('data-qa-ref', ref); }
      const tag = el.tagName.toLowerCase();
      const lbl = el.id ? document.querySelector(`label[for="${CSS.escape(el.id)}"]`) : null;
      items.push({ ref, role: el.getAttribute('role') || (tag === 'a' ? 'link' : tag === 'select' ? 'combobox' : tag === 'input' ? (el.type === 'checkbox' ? 'checkbox' : el.type === 'radio' ? 'radio' : 'textbox') : tag),
        name: (el.getAttribute('aria-label') || el.innerText || (el.type === 'password' ? '' : el.value) || el.getAttribute('title') || (lbl && lbl.innerText) || '').trim().replace(/\s+/g, ' ').slice(0, 80),
        placeholder: el.getAttribute('placeholder') || undefined, testId: el.getAttribute('data-testid') || el.getAttribute('data-test-id') || undefined,
        type: tag === 'input' ? el.type : undefined, inRow: Boolean(el.closest('tr,[role=row],li,[role=listitem]')) || undefined,
        disabled: el.disabled || el.getAttribute('aria-disabled') === 'true' || undefined, checked: (el.type === 'checkbox' || el.getAttribute('role') === 'switch') ? Boolean(el.checked ?? el.getAttribute('aria-checked') === 'true') : undefined });
    }
    window.__qaRefBase = n;
    const headings = [...root.querySelectorAll('h1,h2,h3,[role=heading]')].filter(vis).map(h => h.innerText.trim()).filter(Boolean).slice(0, 15);
    const dialogs = [...document.querySelectorAll('[role=dialog],dialog[open],.modal.show,[class*=modal][class*=open]')].filter(vis).map(d => d.innerText.trim().slice(0, 300));
    const toasts = [...document.querySelectorAll('[role=alert],[role=status],.toast,[class*=toast],[class*=snackbar],.ant-message')].filter(vis).map(d => d.innerText.trim().slice(0, 200)).filter(Boolean);
    return { title: document.title, headings, dialogs, toasts, interactive: items, text: includeText ? (root.innerText || '').replace(/\n{2,}/g, '\n').slice(0, 3000) : undefined };
  }, { scopeSelector, maxItems, includeText });
  if (data.error) return json({ status: 'FAILED', reason: data.error });
  const m = JSON.parse(maskText(JSON.stringify(data)));
  recorder.action({ tool: 'snapshot', path: urlInfo(page.url()).path, items: m.interactive.length });
  return json({ status: 'OK', ...urlInfo(page.url()), ...m, hint: 'Pakai target {ref:"<ref>"} atau {role, name}. Ref berlaku sampai halaman dirender ulang; ambil snapshot lagi setelah navigasi.' });
};

H.qa_read_text = async (args) => {
  const page = needPage(); const max = args.maxChars || 2000;
  if (!args.selector && !args.target) return json({ status: 'OK', text: maskText(((await page.locator('body').innerText().catch(() => '')) || '').slice(0, max)) });
  const r = await resolveOne(page, args, 5000);
  if (!r.ok) return json({ status: r.status, reason: r.reason, candidates: r.candidates });
  const isPwd = (await r.locator.getAttribute('type').catch(() => null)) === 'password';
  return json({ status: 'OK', text: isPwd ? '[password tersembunyi]' : maskText(((await r.locator.innerText().catch(() => '')) || (await r.locator.inputValue().catch(() => '')) || '').slice(0, max)) });
};

H.qa_execute_action = async (args) => {
  reloadPolicy();
  const page = needPage();
  const { action, isMutation = false, tcId } = args;
  const stepId = args.stepId || args.step;
  let R;
  try { R = resolveArgs(args); }
  catch (e) { recorder.action({ tool: 'action', action, tcId, stepId, status: 'FAILED', reason: e.message }); return json({ status: 'FAILED', action, reason: e.message }); }
  const value = R.value;
  const rArgs = { ...args, value, target: R.target, selector: R.selector };
  const logVal = logValue(args.value, value);
  const noTarget = ['keyboard', 'reload', 'scroll'].includes(action) && !args.selector && !args.target;
  const t0 = Date.now(); lastActionT0 = t0;
  let locator = null; let el = {};
  if (!noTarget) {
    const r = await resolveOne(page, rArgs, action === 'wait_for_selector' ? 10000 : 8000);
    if (!r.ok) {
      const ev = await snap(tcId, stepId, r.status === 'AMBIGUOUS' ? 'ambiguous' : 'not_found');
      recorder.action({ tool: 'action', action, tcId, stepId, target: args.target, selector: args.selector, value: logVal, status: r.status, reason: r.reason });
      return json({ status: r.status, action, reason: r.reason, candidates: r.candidates, evidence: ev, ...urlInfo(page.url()) });
    }
    locator = r.locator; el = await elementInfo(locator);
  }

  // Label elemen untuk log: field isian -> placeholder/hint (nilai field bisa data rahasia, tidak dilog)
  const elLabel = maskText(((['fill', 'select', 'upload'].includes(action) || el.editable) ? (el.placeholder || el.hint || '') : (el.text || el.hint || '')) || R.selector || '').slice(0, 80);
  if (tcId && tcId !== lastTcId) { mutationGuard.clearRecentContext(); lastTcId = tcId; }
  // Kunci plan: dicek sebelum apa pun dijalankan (bentuk MENTAH target/value dibandingkan dengan plan)
  const screenText = ['click', 'dblclick', 'press', 'check', 'uncheck', 'select'].includes(action) ? await screenWithInputs(page) : '';
  let planCheck = null;
  if (planLock) {
    const probe = new mutationGuard.constructor(mutationGuard.env); // klasifikasi saja (mode safe tetap mengembalikan kategori), tanpa efek ke state guard
    const detected = probe.evaluateAction(action, R.selector || '', value, isMutation, el, { mutationType: args.mutationType, screenText }).category || null;
    planCheck = planLock.check({ tcId, stepId, action, el, selector: args.selector, target: args.target, value: args.value, detectedCategory: detected });
    if (!planCheck.ok) {
      ensureRun();
      const ev = await snap(tcId, stepId, 'plan_violation');
      mutationGuard.record({ status: 'PLAN_VIOLATION', category: 'plan', action, target: elLabel, value: logVal, tcId, step: stepId, reason: planCheck.reason, evidence: ev });
      recorder.action({ tool: 'action', action, tcId, stepId, target: args.target, selector: args.selector, value: logVal, status: 'PLAN_VIOLATION', reason: planCheck.reason });
      return json({ ...planCheck, actionBlocked: true, evidence: ev });
    }
    for (const w of planCheck.warnings || []) { ensureRun(); mutationGuard.record({ status: 'WARNING', category: 'plan', code: w.code, tcId, step: stepId, reason: w.reason }); }
  }
  const declared = planCheck && planCheck.step && planCheck.step.mutation ? planCheck.step.mutation : null;
  const declaredMut = declared && declared.category !== 'navigation' ? declared : null;
  let record = null;
  if (declaredMut && declaredMut.record) { try { record = resolveRefs(declaredMut.record, refCtx()).value; } catch (e) { return json({ status: 'FAILED', action, reason: `Record plan tidak bisa diresolve: ${e.message}` }); } }
  const preApproval = (planLock && declaredMut && planLock.mode !== 'ask') ? { granted: true, allowUntagged: Boolean(declaredMut.allowUntagged), channel: 'plan-approval' } : null;
  const undeclared = Boolean(planCheck && planCheck.undeclaredDetected);
  const evalOpts = { mutationType: declared ? declared.category : args.mutationType, screenText, approval: preApproval, record,
    allowNavigationOverride: Boolean(declared && declared.category === 'navigation') || (!planLock && netGuard.mode === 'enforce') };
  const explicit = isMutation || Boolean(declaredMut);
  // Plan sebagai kontrak: kategori yang hanya terbaca dari teks tetapi tidak dideklarasikan -> bukan mutasi; request mutasi dibatalkan.
  let guard = undeclared ? { blocked: false, destructive: false } : mutationGuard.evaluateAction(action, R.selector || '', value, explicit, el, evalOpts);
  const navClaim = undeclared || (args.mutationType === 'navigation' && !declared && !guard.destructive);

  // Persetujuan manusia (mode ask, termasuk plan mode ask)
  let decision = preApproval ? { approved: true, decision: 'plan', channel: 'plan-approval' } : null;
  if (guard.approvalRequired) {
    decision = await obtainApproval({ tcId, stepId, action, guard, el, page, value: R.secret ? '[data rahasia]' : value, declared: declaredMut });
    ensureRun();
    mutationGuard.record({ status: decision.approved ? 'APPROVED' : 'REJECTED', category: guard.category, target: elLabel, tcId, step: stepId, decision: decision.decision, channel: decision.channel, reason: decision.reason });
    if (decision.approved) guard = mutationGuard.evaluateAction(action, R.selector || '', value, explicit, el, { ...evalOpts, approval: { granted: true, allowUntagged: Boolean(decision.allowUntagged), channel: decision.channel } });
    else guard = { ...guard, blocked: true, status: decision.decision === 'stop' ? 'STOPPED_BY_USER' : 'PARTIAL TEST WITH REASON', reason: decision.decision === 'stop' ? 'User menghentikan run di dialog persetujuan.' : `Mutasi tidak disetujui user (${decision.reason || decision.decision}).` };
  }
  const pageDomain = domainGuard.check(page.url());
  if (!guard.blocked && guard.destructive && !pageDomain.ok) Object.assign(guard, { blocked: true, status: 'PARTIAL TEST WITH REASON', reason: `Mutasi diblokir: halaman aktif bukan staging. ${pageDomain.reason}` });
  if (guard.category || planLock) ensureRun();
  if (guard.blocked) {
    const ev = await snap(tcId, stepId, 'partial_mutation');
    mutationGuard.record({ status: 'BLOCKED', category: guard.category, keyword: guard.keyword, action, target: elLabel, value: logVal, tcId, step: stepId, url: urlInfo(page.url()).path, reason: guard.reason });
    if (planLock) planLock.mark(tcId, stepId, 'blocked');
    recorder.action({ tool: 'action', action, tcId, stepId, target: args.target, selector: args.selector, value: logVal, status: guard.status, category: guard.category, reason: guard.reason });
    return json({ status: guard.status, actionBlocked: true, category: guard.category, reason: guard.reason, evidence: ev });
  }

  // Jendela network guard
  if (guard.destructive) netGuard.allowWindow(undefined, `${tcId || '-'}:${stepId || '-'} ${guard.category}`);
  else if (navClaim) netGuard.strictWindow(6000, `${tcId || '-'}:${stepId || '-'} ${undeclared ? 'tidak dideklarasikan sebagai mutasi di plan' : 'diklaim navigation'}`);
  else netGuard.closeWindows();

  let error = null;
  try {
    switch (action) {
      case 'click': await locator.click({ timeout: 10000 }); break;
      case 'dblclick': await locator.dblclick({ timeout: 10000 }); break;
      case 'fill': await locator.fill(value ?? '', { timeout: 10000 }); break;
      case 'select': await locator.selectOption(value ?? '', { timeout: 10000 }); break;
      case 'check': await locator.check({ timeout: 10000 }); break;
      case 'uncheck': await locator.uncheck({ timeout: 10000 }); break;
      case 'hover': await locator.hover({ timeout: 10000 }); break;
      case 'press': await locator.press(value || 'Enter', { timeout: 10000 }); break;
      // Deret angka (PIN/OTP per-kotak, mis. {{secret:PIN_OWNER_1}} atau "0000") diketik per karakter; selain itu = satu tombol.
      case 'keyboard': { const kv = value || 'Escape'; if (/^[0-9]{2,12}$/.test(kv)) await page.keyboard.type(kv, { delay: 80 }); else await page.keyboard.press(kv); break; }
      case 'reload': await page.reload({ waitUntil: 'domcontentloaded', timeout: 30000 }); break;
      case 'scroll': if (locator) await locator.scrollIntoViewIfNeeded({ timeout: 10000 }); else await page.mouse.wheel(0, /up/i.test(value || '') ? -800 : 800); break;
      case 'wait_for_selector': await locator.waitFor({ state: 'visible', timeout: 10000 }); break;
      case 'upload': {
        // file uji: test-data/files fitur -> runner-skill/testcase-support/fixtures (scripts/lib/qa-paths.json)
        const QAP = createRequire(import.meta.url)(path.join(WORKSPACE_ROOT, 'scripts', 'lib', 'qa-env.cjs'));
        const f = value ? QAP.findSupportFile(WORKSPACE_ROOT, browserManager.featureDir || QAP.activeFeatureDir(WORKSPACE_ROOT), value) : null;
        if (!f) throw new Error(`File upload "${value}" tidak ada di ${QAP.supportDirs(WORKSPACE_ROOT, browserManager.featureDir).map(rel).join(' / ')}/`);
        await locator.setInputFiles(f, { timeout: 10000 }); break;
      }
      default: throw new Error(`Aksi tidak dikenali: ${action}`);
    }
  } catch (e) { error = maskText(e.message.split('\n')[0]); }
  await page.waitForLoadState('domcontentloaded', { timeout: 5000 }).catch(() => {});
  await page.waitForTimeout(600);

  const signals = netGuard.signals(t0);
  const requests = (signals.mutationResponses || []).map(m => ({ method: m.method, path: m.path, status: m.status, resourceId: m.resourceId }));
  if (guard.destructive && !error) {
    mutationGuard.record({ status: 'EXECUTED', category: guard.category, keyword: guard.keyword, action, target: elLabel, value: logVal, record: record ? logValue(declaredMut.record, record) : undefined, tcId, step: stepId, url: urlInfo(page.url()).path, recipient: guard.recipient, tagEvidence: guard.tagEvidence, approved: guard.approved, requests });
    inventoryOnMutation({ tcId, stepId, category: guard.category, declared: declaredMut, record, logVal, requests });
  }
  const blockedReqs = signals.networkGuard.filter(e => e.decision === 'BLOCKED');
  const navViolations = navClaim ? blockedReqs : [];
  if (navViolations.length) mutationGuard.record({ status: undeclared ? 'UNDECLARED_MUTATION_BLOCKED' : 'NAV_CLAIM_VIOLATION', category: 'network', tcId, step: stepId, reason: `${undeclared ? 'Aksi tidak dideklarasikan sebagai mutasi di plan' : 'Aksi diklaim navigation'} tetapi mengirim request mutasi (${navViolations.map(e => `${e.method} ${e.path}`).join(', ')}) — dibatalkan network guard.` });

  // Pasca-aksi: keluar staging -> paksa safe
  const after = domainGuard.check(page.url());
  let domainViolation;
  if (!after.ok) {
    const prev = mutationGuard.mode;
    if (prev !== 'safe') mutationGuard.setMode('safe', { actor: 'domain-guard' });
    domainViolation = { ...urlInfo(page.url()), reason: after.reason, mutationModeForcedTo: 'safe', previousMode: prev };
    mutationGuard.record({ status: 'DOMAIN_VIOLATION', category: 'domain', target: urlInfo(page.url()).path, tcId, step: stepId, reason: after.reason });
  }
  let evidence = null;
  if (error) evidence = await snap(tcId, stepId, 'action_error');
  if (planLock) planLock.mark(tcId, stepId, error ? 'blocked' : 'executed');
  const toasts = await toastsSince(page, t0);
  recorder.action({ tool: 'action', action, tcId, stepId, element: elLabel, target: args.target, selector: args.selector, value: logVal,
    mutation: guard.destructive ? guard.category : undefined, record: record ? logValue(declaredMut.record, record) : undefined, approved: decision ? decision.decision : undefined,
    planWarnings: planCheck && planCheck.warnings && planCheck.warnings.length ? planCheck.warnings.map(w => w.code) : undefined, requests: requests.length ? requests : undefined,
    toasts: toasts.length ? toasts : undefined, status: error ? 'FAILED' : 'DONE', error });
  return json({
    status: error ? 'FAILED' : (domainViolation ? 'DONE_WITH_DOMAIN_WARNING' : 'DONE'), action, executed: !error, error, evidence,
    mutation: guard.destructive ? { category: guard.category, mode: guard.mode, tag: guard.tag, approved: guard.approved, record: record ? logValue(declaredMut.record, record) : undefined } : undefined,
    planWarnings: planCheck && planCheck.warnings && planCheck.warnings.length ? planCheck.warnings : undefined,
    networkGuardBlocked: blockedReqs.map(e => `${e.method} ${e.path}`),
    navClaimViolation: navViolations.length ? (undeclared ? 'Request mutasi dibatalkan: langkah ini tidak dideklarasikan sebagai mutasi di plan.' : 'Request mutasi dibatalkan: aksi bukan navigasi murni. Tandai sebagai mutasi atau deklarasikan di plan.') : undefined,
    mutationRequests: requests.length ? requests.map(q => `${q.method} ${q.path} -> ${q.status}${q.resourceId ? ` (id ${q.resourceId})` : ''}`) : undefined,
    toasts: toasts.length ? toasts : undefined,
    failedResponses: signals.failedResponses.map(f => `${f.method} ${f.path} -> ${f.status}`).slice(0, 8), consoleErrors: signals.consoleErrors.map(c => maskText(c.text).slice(0, 160)).slice(0, 5),
    domainViolation, ...urlInfo(page.url()),
  });
};

/** Inventaris data (data_inventory.json): satu item per record/langkah yang dibuat/diubah/dihapus/terkirim + status teardown. */
function inventoryOnMutation({ tcId, stepId, category, declared, record, logVal, requests }) {
  const c = planLock ? planLock.cases.get(tcId) : null;
  const recLog = record ? logValue(declared && declared.record, record) : null;
  const key = recLog || `${tcId}/${stepId}`;
  const now = new Date().toISOString();
  const ids = requests.map(r => r.resourceId).filter(Boolean);
  const isTeardown = c && c.kind === 'teardown';
  const patch = { history: [{ t: now, tcId, step: stepId, category, requests: requests.map(r => `${r.method} ${r.path} -> ${r.status}`) }] };
  if (isTeardown) patch.teardown = (declared && declared.teardown) || (category === 'delete' ? 'dihapus' : category === 'state_change' ? 'nonaktif' : 'dijalankan');
  else {
    Object.assign(patch, { record: recLog || undefined, tcId, step: stepId, category, value: logVal, tag: mutationGuard.tag, created_at: now });
    if (declared && declared.lifecycle) patch.lifecycle = declared.lifecycle;
    if (declared && declared.keep) patch.teardown = 'keep';
  }
  if (ids.length) patch.resource_ids = ids;
  recorder.inventoryUpsert(key, patch);
}

H.qa_assert_element = async (rawArgs) => {
  const page = needPage();
  const { assertionType, attribute, timeoutMs = 5000, tcId } = rawArgs;
  const stepId = rawArgs.stepId;
  let R;
  try { R = resolveArgs({ value: rawArgs.expectedValue ?? '', target: rawArgs.target, selector: rawArgs.selector }); }
  catch (e) { return json({ status: 'FAILED', assertionType, reason: e.message }); }
  const args = { ...rawArgs, target: R.target, selector: R.selector };
  const expectedValue = R.value ?? '';
  const expLog = R.secret ? String(rawArgs.expectedValue) : maskText(expectedValue).slice(0, 80);
  let passed = false; let actual = null; let reason;
  const norm = s => String(s ?? '').replace(/\s+/g, ' ').trim();
  try {
    if (assertionType === 'url_contains') { actual = urlInfo(page.url()).path; passed = page.url().includes(expectedValue); }
    else if (assertionType === 'toast_seen') {
      // Toast singkat direkam sejak aksi terakhir (MutationObserver) — tidak bergantung pada toast masih tampil saat assert.
      const deadline = Date.now() + timeoutMs; let seen = [];
      while (Date.now() < deadline) { seen = await toastsSince(page, lastActionT0 || 0); if (seen.some(x => x.toLowerCase().includes(String(expectedValue).toLowerCase()))) break; await page.waitForTimeout(250); }
      passed = seen.some(x => x.toLowerCase().includes(String(expectedValue).toLowerCase())); actual = seen.length ? seen.slice(-3).join(' | ') : 'tidak ada toast sejak aksi terakhir';
    }
    else if (assertionType === 'text_visible' || assertionType === 'text_not_visible') {
      const loc = page.getByText(expectedValue, { exact: false });
      if (assertionType === 'text_visible') { passed = await loc.first().waitFor({ state: 'visible', timeout: timeoutMs }).then(() => true).catch(() => false); actual = passed ? 'tampil' : 'tidak tampil'; }
      else { await page.waitForTimeout(Math.min(timeoutMs, 1500)); let vis = false; const n = await loc.count(); for (let i = 0; i < Math.min(n, 10); i++) if (await loc.nth(i).isVisible().catch(() => false)) { vis = true; break; } passed = !vis; actual = vis ? 'masih tampil' : 'tidak tampil'; }
    } else {
      const loc = buildLocator(page, args);
      if (!loc) throw new Error('selector/target kosong');
      if (assertionType === 'visible') { passed = await loc.first().waitFor({ state: 'visible', timeout: timeoutMs }).then(() => true).catch(() => false); actual = passed ? 'terlihat' : `tidak terlihat (${await loc.count()} elemen cocok)`; }
      else if (assertionType === 'hidden' || assertionType === 'not_visible') { passed = await loc.first().waitFor({ state: 'hidden', timeout: timeoutMs }).then(() => true).catch(() => false); actual = passed ? 'tidak terlihat' : 'masih terlihat'; }
      else if (assertionType === 'count_equals') { await page.waitForTimeout(300); actual = String(await loc.count()); passed = actual === String(expectedValue); }
      else {
        const ok = await loc.first().waitFor({ state: 'attached', timeout: timeoutMs }).then(() => true).catch(() => false);
        if (!ok) { actual = 'elemen tidak ditemukan'; passed = false; }
        else if (assertionType === 'contains_text') { actual = norm((await loc.first().innerText().catch(() => '')) || (await loc.first().textContent())); passed = actual.toLowerCase().includes(norm(expectedValue).toLowerCase()); }
        else if (assertionType === 'value_equals') { actual = await loc.first().inputValue().catch(() => null); passed = actual === expectedValue; if ((await loc.first().getAttribute('type').catch(() => null)) === 'password') actual = actual ? '[password tersembunyi]' : ''; }
        else if (assertionType === 'attribute_equals') { if (!attribute) throw new Error('attribute wajib untuk attribute_equals'); actual = await loc.first().getAttribute(attribute); passed = actual === expectedValue; }
        else if (assertionType === 'enabled') { passed = await loc.first().isEnabled(); actual = passed ? 'enabled' : 'disabled'; }
        else if (assertionType === 'disabled') { passed = await loc.first().isDisabled(); actual = passed ? 'disabled' : 'enabled'; }
        else throw new Error(`Assertion type tidak didukung: ${assertionType}`);
      }
    }
  } catch (e) { passed = false; reason = e.message.split('\n')[0]; }
  const evidence = !passed ? await snap(tcId, stepId, 'assert_failed') : null;
  // Assertion = bacaan, bukan mutasi: tidak diblokir, tetapi dicatat apakah tertulis di plan (check langkah itu).
  let inPlan;
  if (planLock && tcId && stepId) {
    const st = (planLock.cases.get(tcId)?.steps || []).find(x => x.id === stepId);
    inPlan = Boolean(st && (st.check || []).some(c => c.assert === assertionType && String(c.expected ?? '') === String(rawArgs.expectedValue ?? '')));
  }
  recorder.action({ tool: 'assert', assertionType, tcId, stepId, expected: expLog, target: rawArgs.target, selector: rawArgs.selector, actual: maskText(actual).slice(0, 120), inPlan, status: passed ? 'PASSED' : 'FAILED', reason });
  return json({ status: passed ? 'PASSED' : 'FAILED', assertionType, expectedValue: expLog, actualValue: maskText(actual), inPlan, reason, evidence });
};

H.qa_capture_evidence = async ({ featureName, tcId, stepName, status, fullPage = false }) => {
  ensureRun(featureName);
  const saved = await browserManager.captureScreenshot(`${tcId}_${stepName}_${status}`, { fullPage });
  recorder.action({ tool: 'evidence', tcId, stepName, status, file: rel(saved) });
  return json({ status: 'EVIDENCE_SAVED', tcId, stepName, qaStatus: status, screenshotPath: rel(saved) });
};

H.qa_record_result = async (args) => {
  const { tcId, status } = args;
  if (!STATUSES.includes(status)) return json({ status: 'ERROR', reason: `Status tidak standar: ${status}` }, true);
  if (planLock && !planLock.cases.has(tcId)) return json({ status: 'PLAN_VIOLATION', reason: `TC ${tcId} tidak ada di plan yang disetujui.` }, true);
  ensureRun();
  const warn = status === 'FAILED' && !args.failure_category ? 'failure_category kosong -> dianggap product sampai direview (M5).' : undefined;
  const planCase = planLock ? planLock.cases.get(tcId) : null;
  const rec = recorder.record({ id: tcId, title: args.title || planCase?.title || '', priority: args.priority || planCase?.priority || null, status, failure_category: args.failure_category || (status === 'FAILED' ? null : undefined),
    layers: args.layers, notes: maskText(args.notes || ''), evidence: args.evidence || [], role: planLock?.role || browserManager.currentSession?.role || planCase?.role,
    account: browserManager.currentSession?.account || null }); // akun (nama variabel, bukan nilai) yang menjalankan TC
  const scope = planLock ? [...planLock.cases.values()].filter(c => c.kind === 'tc').map(c => c.id) : null;
  return json({ status: 'RECORDED', result: rec, warning: warn, progress: scope ? { recorded: recorder.results.filter(r => scope.includes(r.id)).length, total: scope.length, missing: scope.filter(id => !recorder.results.some(r => r.id === id)) } : { recorded: recorder.results.length } });
};

H.qa_get_page_signals = async ({ sinceMs } = {}) => {
  const s = netGuard.signals(sinceMs ? Date.now() - sinceMs : 0);
  return json({ ...s, consoleErrors: s.consoleErrors.map(c => ({ ...c, text: maskText(c.text) })), summary: netGuard.summary() });
};

H.qa_load_plan = async ({ planPath, featureName }) => {
  const env = reloadPolicy();
  const r = loadApprovedPlan(WORKSPACE_ROOT, planPath, env);
  if (!r.ok) return json({ status: 'PLAN_REJECTED', reason: r.reason }, true);
  if ((r.plan.platform || 'web') !== 'web') return json({ status: 'PLAN_REJECTED', reason: `Plan untuk platform ${r.plan.platform}, bukan web.` }, true);
  const lg = [...browserManager.sessions.values()].find(v => v.loggedIn);
  if (lg && lg.role !== String(r.plan.role || '').toLowerCase()) return json({ status: 'PLAN_REJECTED', reason: `Run ini sudah login sebagai ${lg.role}; plan untuk role ${r.plan.role}. 1 run = 1 role.` }, true);
  // Pilihan user di dialog persetujuan: Dibatasi = hanya-baca; eksternal tidak dicentang = tanpa kirim; finansial = centang terpisah.
  const ap = r.approval;
  let effMode = ap.restricted ? 'safe' : r.plan.mode;
  if (effMode === 'full_external' && ap.allow_external === false) effMode = 'full';
  try { mutationGuard.setMode(effMode, { actor: `plan-approval:${ap.approved_by}` }); }
  catch (e) { return json({ status: 'PLAN_REJECTED', reason: e.message }, true); }
  mutationGuard.setFinancialApproval(!ap.restricted && ap.allow_financial === true);
  planLock = new PlanLock(r);
  runBase = new Date();
  // Record yang boleh diubah/dihapus = yang disebut plan (resolve {{TAG}}/{{secret:}}/{{date:}}).
  let records = [];
  try { records = planLock.records().map(x => resolveRefs(x, refCtx()).value); } catch (e) { planLock = null; return json({ status: 'PLAN_REJECTED', reason: `Record plan tidak bisa diresolve: ${e.message}` }, true); }
  mutationGuard.setPlanRecords(records);
  ensureRun(featureName || r.plan.feature);
  mutationGuard.record({ status: 'PLAN_LOADED', category: 'plan', target: path.basename(r.file), reason: `sha ${r.sha.slice(0, 12)} disetujui ${ap.approved_by} via ${ap.channel}${ap.restricted ? ' (DIBATASI: hanya-baca)' : ''}` });
  recorder.meta({ plan: rel(r.file), plan_sha256: r.sha, plan_approved_by: ap.approved_by, plan_approved_at: ap.approved_at, plan_channel: ap.channel, plan_alias: ap.alias || null,
    mutation_mode: effMode, plan_mode: r.plan.mode, restricted: Boolean(ap.restricted), allow_financial: Boolean(ap.allow_financial), allow_external: ap.allow_external !== false,
    approval_granularity: r.plan.approval_granularity, data_tag: mutationGuard.tag, date_base: runBase.toISOString().slice(0, 10), plan_records: records.length });
  recorder.write('plan_snapshot.json', r.plan);
  const { hmac, ...apPublic } = ap; // eslint-disable-line no-unused-vars
  recorder.write('approval.json', { ...apPublic, verified: true, verified_at: new Date().toISOString(), effective_mode: effMode, data_tag: mutationGuard.tag });
  const cases = [...planLock.cases.values()];
  return json({ status: 'PLAN_LOCKED', plan: rel(r.file), sha256: r.sha, approvedBy: ap.approved_by, approvedAt: ap.approved_at, expiresAt: ap.expires_at, alias: ap.alias || null,
    mode: effMode, restricted: Boolean(ap.restricted), granularity: r.plan.approval_granularity, testcases: cases.filter(c => c.kind === 'tc').map(c => c.id), setup: cases.filter(c => c.kind === 'setup').map(c => c.id),
    teardown: cases.filter(c => c.kind === 'teardown').map(c => c.id), charters: cases.filter(c => c.kind === 'charter').map(c => c.id), dataTag: mutationGuard.tag, records: records.length,
    mutationPolicy: mutationGuard.summary(), notice: ap.restricted
      ? 'User memilih DIBATASI: run hanya-baca. Langkah mutasi dilaporkan PARTIAL TEST WITH REASON; network guard membatalkan request mutasi.'
      : 'Sejak sekarang setiap qa_execute_action/qa_navigate wajib menyebut tcId + stepId dari plan, dengan target & value persis seperti plan (rujukan tetap mentah). Aksi/nilai di luar plan = PLAN_VIOLATION.' });
};

H.qa_probe_targets = async ({ page: pageKey, targets = [] }) => {
  const page = needPage(); ensureRun();
  const results = [];
  for (const t of targets.slice(0, 60)) {
    let R; try { R = resolveArgs({ target: t.target, selector: t.selector }); } catch (e) { results.push({ key: t.key, status: 'ERROR', reason: e.message }); continue; }
    const loc = buildLocator(page, { target: R.target, selector: R.selector });
    if (!loc) { results.push({ key: t.key, status: 'ERROR', reason: 'target kosong' }); continue; }
    const n = await loc.count().catch(() => 0); let visible = 0;
    for (let i = 0; i < Math.min(n, 25); i++) if (await loc.nth(i).isVisible().catch(() => false)) visible++;
    results.push({ key: t.key, target: t.target, selector: t.selector, count: n, visible, status: visible === 1 ? 'UNIQUE' : visible === 0 ? (n ? 'HIDDEN' : 'NOT_FOUND') : 'AMBIGUOUS' });
  }
  const rec = { t: new Date().toISOString(), page: pageKey || null, path: urlInfo(page.url()).path, results };
  const f = recorder.file('probe_results.json'); let all = []; try { all = JSON.parse(fs.readFileSync(f, 'utf8')); } catch { /* */ }
  all.push(rec); recorder.write('probe_results.json', all);
  recorder.action({ tool: 'probe', page: pageKey, path: rec.path, unique: results.filter(r => r.status === 'UNIQUE').length, total: results.length });
  return json({ status: 'OK', ...urlInfo(page.url()), results, summary: { unique: results.filter(r => r.status === 'UNIQUE').length, notFound: results.filter(r => r.status === 'NOT_FOUND').length, ambiguous: results.filter(r => r.status === 'AMBIGUOUS').length } });
};

H.qa_plan_status = async () => json(planLock ? { status: 'PLAN_LOCKED', ...planLock.conformance() } : { status: 'NO_PLAN', notice: 'Tidak ada plan terkunci — eksekusi bebas (tetap dengan guard mutasi).' });

H.qa_reset_session = async () => {
  const result = await browserManager.resetSession();
  mutationGuard.tagContextUntil = -1; mutationGuard.tagContextFrom = null;
  return json({ ...(result || {}), mutationPolicy: mutationGuard.summary().mode, dataTag: mutationGuard.tag, planLocked: Boolean(planLock) });
};

H.qa_close_browser = async () => {
  const ledger = mutationGuard.ledgerSummary();
  const conformance = planLock ? planLock.conformance() : null;
  if (browserManager.evidenceDir) {
    recorder.setDir(browserManager.evidenceDir);
    if (conformance) recorder.write('plan_conformance.json', conformance);
    const sig = netGuard.signals(0);
    recorder.write('network_signals.json', { summary: netGuard.summary(), ...sig, mutationResponses: netGuard.mutations.slice(-500) });
    recorder.writeInventory({ data_tag: mutationGuard.tag, plan: conformance ? conformance.plan : null });
    const chains = { actions: verifyChain(recorder.file('actions.jsonl')), mutation_ledger: verifyChain(mutationGuard.ledgerFile) };
    recorder.meta({ finished_at: new Date().toISOString(), mutation_ledger: { executed: ledger.executed, blocked: ledger.blocked, byCategory: ledger.byCategory }, plan_valid: conformance ? conformance.valid : null,
      audit_chain: { actions: chains.actions.ok, mutation_ledger: chains.mutation_ledger.ok } });
  }
  const runDir = rel(browserManager.evidenceDir);
  const result = await browserManager.closeBrowser();
  reloadPolicy();
  mutationGuard.resetToDefault();
  mutationGuard.ledger = []; mutationGuard.setLedgerFile(null); browserManager.evidenceDir = null; browserManager.evidenceFeature = null;
  planLock = null; approvedScopes.clear(); netGuard.reset(); recorder.reset();
  return json({ status: 'CLOSED', message: 'Selesai. Izin mutasi kembali ke safe, kunci plan dilepas.', runDir, mutationLedger: ledger,
    planConformance: conformance ? { valid: conformance.valid, violations: conformance.violationCount, cases: conformance.cases } : null,
    nextStep: runDir ? `python3 scripts/qa_mcp_report.py ${runDir}  (laporan + verdict), lalu review: python3 scripts/qa_review.py ${runDir} --init` : undefined, closeResult: result });
};

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args = {} } = request.params;
  try {
    if (!H[name]) throw new Error(`Tool "${name}" tidak ditemukan pada browser-qa-guard MCP server.`);
    return await H[name](args);
  } catch (error) {
    return { isError: true, content: [{ type: 'text', text: `Error pada tool "${name}": ${maskText(error.message)}` }] };
  }
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
  process.stderr.write('Browser QA Guard MCP Server running on stdio.\n');
}

main().catch(err => {
  process.stderr.write(`Fatal error starting MCP Server: ${err.message}\n`);
  process.exit(1);
});
