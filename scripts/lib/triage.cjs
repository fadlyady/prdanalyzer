/**
 * triage — klasifikasi kegagalan & pemutus beruntun untuk runner batch (FASE 2) web & mobile.
 * Aturan disepakati user 2026-12-01 (claude/explore-vs-batch-execution-design-20261201.md §6.2):
 *   runner tidak berhenti/berimprovisasi; langkah gagal -> TC dihentikan + kategori; triase SETELAH run selesai.
 *
 * Kategori (triage) -> failure_category standar (enum recorder: product|script|environment|data) & status TC:
 *   selector            target tidak ditemukan/ambigu, entri registry belum pernah verified   -> script      BLOCKED
 *   ui-change-or-defect target yang SEBELUMNYA verified tidak ditemukan (UI berubah / fitur rusak) -> script BLOCKED (perlu triase)
 *   product             elemen ditemukan, assertion/hasil tidak sesuai                       -> product     FAILED
 *   data                data uji/file/record tidak tersedia                                  -> data        BLOCKED
 *   environment         env/akun/jaringan/sesi bermasalah                                    -> environment BLOCKED
 *   guard               PLAN_VIOLATION / aksi diblokir guard                                 -> script      BLOCKED
 *   blocked-by-overlay  elemen ada tetapi tertutup overlay/modal/toast (klik dicegat)        -> script      BLOCKED (tambah langkah tutup di plan)
 *   gate                tidak dijalankan karena gate W0 gagal (wave_gate.cjs)                -> environment BLOCKED
 */
const fs = require('fs');
const path = require('path');
const QA = require('./qa-env.cjs');

const CATEGORIES = ['selector', 'ui-change-or-defect', 'blocked-by-overlay', 'product', 'data', 'environment', 'guard', 'gate'];
const ENUM = { selector: 'script', 'ui-change-or-defect': 'script', 'blocked-by-overlay': 'script', guard: 'script', product: 'product', data: 'data', environment: 'environment', gate: 'environment' };
const STATUS = { product: 'FAILED' }; // selain product -> BLOCKED

const norm = v => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().toLowerCase() : v);
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** Registry selector project aktif (format terpecah _index.json + pages/*.json, atau registry.json lama). */
function loadRegistry(root, platform) {
  const dir = QA.projectPath(root, 'selectors', platform === 'android' || platform === 'mobile' ? 'mobile' : 'web');
  const out = [];
  if (!dir || !fs.existsSync(dir)) return out;
  let pages = {};
  const pd = path.join(dir, 'pages');
  if (fs.existsSync(path.join(dir, '_index.json')) && fs.existsSync(pd)) {
    for (const f of fs.readdirSync(pd).filter(x => x.endsWith('.json'))) {
      try { const p = JSON.parse(fs.readFileSync(path.join(pd, f), 'utf-8')); pages[p._key || f.slice(0, -5)] = p; } catch (e) { /* abaikan */ }
    }
  } else if (fs.existsSync(path.join(dir, 'registry.json'))) {
    try { pages = JSON.parse(fs.readFileSync(path.join(dir, 'registry.json'), 'utf-8')).pages || {}; } catch (e) { /* abaikan */ }
  }
  for (const [pk, page] of Object.entries(pages)) {
    for (const [ek, el] of Object.entries(page.elements || {})) {
      if (!el || !el.target) continue;
      const keys = Object.keys(el.target).sort();
      const matchers = keys.map(k => {
        const v = el.target[k];
        if (typeof v === 'string' && v.includes('{{')) return [k, new RegExp('^' + norm(v).split(/\{\{[^}]*\}\}/).map(esc).join('.+') + '$')];
        return [k, norm(v)];
      });
      out.push({ page: pk, paths: (page.paths || []).map(pageKey), key: ek, confidence: el.confidence || 'candidate', verified: el.confidence === 'verified' || (el.verified_runs || []).length > 0, keys, matchers });
    }
  }
  return out;
}

/** Entri registry yang cocok dengan target konkret (nilai {{...}} di registry = wildcard).
 *  Target sama bisa ada di beberapa halaman: utamakan halaman yang path-nya = pagePath, lalu entri verified. */
function findInRegistry(reg, target, pagePath) {
  if (!target || typeof target !== 'object') return null;
  const t = Object.fromEntries(Object.entries(target).filter(([k]) => !k.startsWith('_')));
  const keys = Object.keys(t).sort();
  const hits = reg.filter(e => e.keys.join('|') === keys.join('|') &&
    e.matchers.every(([k, m]) => (m instanceof RegExp ? m.test(String(norm(t[k]))) : norm(t[k]) === m)));
  if (!hits.length) return null;
  const pk = pageKey(pagePath);
  const onPage = pk ? hits.filter(e => e.paths.some(p => p === pk || (p.includes(':') && new RegExp('^' + esc(p).replace(/:id/g, '[^/]+') + '$').test(pk)))) : [];
  const pool = onPage.length ? onPage : hits;
  return pool.find(e => e.verified) || pool[0];
}

const NOT_FOUND_RX = /tidak ditemukan|not found|tidak terlihat|AMBIGUOUS|ambigu|semua target gagal|Timeout .*exceeded|waiting for (locator|selector)|strict mode violation|no element|element is not (visible|attached)|detached/i;
const DATA_RX = /File upload|tidak ada di .*fixtures|test-data|Record plan tidak bisa|secret|data uji|{{data\./i;
const OVERLAY_RX = /intercepts pointer events|would receive the click|is covered by|obscured|overlay|backdrop/i;
const ENV_RX = /session|socket|ECONN|net::|ERR_|not connected|terminated|device offline|browser has been closed|Target closed|DOMAIN_GUARD|domain/i;

/**
 * Klasifikasi satu kegagalan langkah.
 * f = { kind: 'action'|'assert'|'navigate'|'login'|'exception', status, reason, target }
 */
function classify(f, reg) {
  const st = String(f.status || ''); const why = `${st} ${f.reason || ''}`;
  if (/PLAN_VIOLATION|PLAN_REQUIRED|ONE_ROLE_PER_RUN/.test(st) || f.actionBlocked) return 'guard';
  if (f.kind === 'exception' || f.kind === 'login' || f.kind === 'navigate') return ENV_RX.test(why) || f.kind !== 'exception' ? 'environment' : 'selector';
  if (f.kind === 'assert') return 'product';
  if (DATA_RX.test(why)) return 'data';
  if (OVERLAY_RX.test(why)) return 'blocked-by-overlay';
  if (ENV_RX.test(why) && !NOT_FOUND_RX.test(why)) return 'environment';
  const hit = findInRegistry(reg || [], f.target, f.page);
  return hit && hit.verified ? 'ui-change-or-defect' : 'selector';
}

/** Kunci halaman untuk pemutus beruntun: path tanpa id/angka/uuid. */
function pageKey(p) {
  if (!p) return null;
  return String(p).split('?')[0].replace(/\/[0-9a-f]{8}-[0-9a-f-]{27,}/gi, '/:id').replace(/\/\d+(?=\/|$)/g, '/:id').replace(/\/(<[^>]+>|\{\{[^}]+\}\}|\{[^}]+\}|:[A-Za-z_]+)(?=\/|$)/g, '/:id').replace(/\/+$/, '') || '/';
}

/** Pemutus beruntun: N TC berturut-turut gagal kategori selector-type di halaman yang sama -> sisa TC halaman itu BLOCKED. */
class Breaker {
  constructor(threshold = 3) { this.threshold = threshold; this.streak = new Map(); this.broken = new Map(); }
  record(page, category, ok) {
    if (!page || !this.threshold) return;
    if (!ok && (category === 'selector' || category === 'ui-change-or-defect')) {
      const n = (this.streak.get(page) || 0) + 1; this.streak.set(page, n);
      if (n >= this.threshold && !this.broken.has(page)) this.broken.set(page, n);
    } else if (ok) this.streak.set(page, 0);
  }
  isBroken(page) { return Boolean(page && this.broken.has(page)); }
}

/** Tulis triage.json + triage.md di folder run. results: [{id, status, triage:{category, step, target, reason, page}}] */
function writeTriage(runDir, { results, platform, planFile, root, registryUsed }) {
  const groups = Object.fromEntries(CATEGORIES.map(c => [c, []]));
  for (const r of results) if (r.triage && groups[r.triage.category]) groups[r.triage.category].push(r);
  const explore = [...groups.selector, ...groups['ui-change-or-defect']];
  const targets = [];
  const seen = new Set();
  for (const r of explore) {
    if (r.triage.breaker) continue;
    const k = JSON.stringify([r.triage.page, r.triage.target]);
    if (seen.has(k)) continue; seen.add(k);
    targets.push({ page: r.triage.page || '-', target: r.triage.target || null, step: r.triage.step, tc: r.id, category: r.triage.category, reason: r.triage.reason });
  }
  const rerun = explore.map(r => r.id);
  const runner = platform === 'android' ? 'mcp/mobile-qa/runner/run_plan.mjs' : 'mcp/browser-qa/runner/run_plan.mjs';
  const rel = p => (root ? path.relative(root, p) : p);
  const data = {
    generated_at: new Date().toISOString(), platform, plan: planFile ? rel(planFile) : null, registry_entries: registryUsed || 0,
    counts: Object.fromEntries(CATEGORIES.map(c => [c, groups[c].length])),
    explore_targets: targets, defect_candidates: groups.product.map(r => ({ tc: r.id, step: r.triage.step, reason: r.triage.reason })),
    needs_triage: groups['ui-change-or-defect'].map(r => ({ tc: r.id, step: r.triage.step, target: r.triage.target, page: r.triage.page })),
    data_env_fixes: [...groups.data, ...groups.environment].map(r => ({ tc: r.id, category: r.triage.category, reason: r.triage.reason })),
    guard: groups.guard.map(r => ({ tc: r.id, step: r.triage.step, reason: r.triage.reason })),
    overlay: groups['blocked-by-overlay'].map(r => ({ tc: r.id, step: r.triage.step, target: r.triage.target, reason: r.triage.reason })),
    gate_blocked: groups.gate.map(r => r.id),
    rerun_only: rerun,
    rerun_command: rerun.length ? `node ${runner} ${planFile ? rel(planFile) : '<plan>'} --only ${rerun.join(',')}` : null,
  };
  fs.writeFileSync(path.join(runDir, 'triage.json'), JSON.stringify(data, null, 2));
  const L = ['# Triase run (fase 2 → fase 1 terarah)', '', `Plan: \`${data.plan || '-'}\` · platform ${platform} · entri registry dipakai: ${data.registry_entries}`, '',
    '| Kategori | Jumlah TC | Tindak lanjut |', '| --- | --- | --- |',
    `| selector | ${data.counts.selector} | Eksplorasi ulang target di bawah (fase 1, read-only), harvest, lalu run ulang --only |`,
    `| ui-change-or-defect | ${data.counts['ui-change-or-defect']} | Triase dulu: UI berubah (→ eksplorasi) atau fitur rusak (→ defect) |`,
    `| product | ${data.counts.product} | Kandidat defect |`,
    `| data | ${data.counts.data} | Lengkapi lewat qa_readiness |`,
    `| environment | ${data.counts.environment} | Perbaiki env/akun/sesi |`,
    `| guard | ${data.counts.guard} | Perbaiki plan (deklarasi/target) |`,
    `| blocked-by-overlay | ${data.counts['blocked-by-overlay']} | Tambah langkah tutup modal/toast/backdrop di plan sebelum klik |`,
    `| gate | ${data.counts.gate} | Tidak dijalankan karena gate W0 gagal — perbaiki blocker smoke lalu run ulang |`, ''];
  if (targets.length) {
    L.push('## Target untuk eksplorasi ulang', '', '| Halaman | Target | TC/langkah | Kategori | Alasan |', '| --- | --- | --- | --- | --- |');
    for (const t of targets) L.push(`| ${t.page} | \`${JSON.stringify(t.target)}\` | ${t.tc}/${t.step} | ${t.category} | ${String(t.reason || '').replace(/\|/g, '/').slice(0, 120)} |`);
    L.push('');
  }
  const brk = explore.filter(r => r.triage.breaker).map(r => r.id);
  if (brk.length) L.push(`Dilewati pemutus beruntun (tidak dijalankan): ${brk.join(', ')}`, '');
  if (data.defect_candidates.length) { L.push('## Kandidat defect (product)', ''); for (const d of data.defect_candidates) L.push(`- ${d.tc} langkah ${d.step}: ${d.reason}`); L.push(''); }
  if (data.data_env_fixes.length) { L.push('## Data / environment', ''); for (const d of data.data_env_fixes) L.push(`- ${d.tc} (${d.category}): ${d.reason}`); L.push(''); }
  if (data.guard.length) { L.push('## Guard', ''); for (const d of data.guard) L.push(`- ${d.tc} langkah ${d.step}: ${d.reason}`); L.push(''); }
  if (data.rerun_command) L.push('## Run ulang setelah eksplorasi', '', '```', data.rerun_command, '```', '');
  fs.writeFileSync(path.join(runDir, 'triage.md'), L.join('\n'));
  return data;
}

module.exports = { CATEGORIES, ENUM, STATUS, loadRegistry, findInRegistry, classify, pageKey, Breaker, writeTriage };
