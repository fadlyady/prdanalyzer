/**
 * Network guard (pengaman terakhir Gate 4) — memeriksa request HTTP yang dikirim halaman.
 *  - GET/HEAD/OPTIONS selalu lolos. Host analytics/telemetri diabaikan.
 *  - PUT/PATCH/DELETE dan GraphQL "mutation" di luar jendela aksi yang disetujui -> DIBATALKAN (mode enforce)
 *    atau dicatat (observe). Menutup celah tombol ikon tanpa label, dropdown, keyboard, autosave.
 *  - POST umum: dicatat (banyak aplikasi memakai POST untuk baca); dibatalkan bila QA_NETWORK_GUARD_POST=enforce
 *    atau saat jendela ketat (aksi yang diklaim "navigation"/tanpa mutasi).
 *  - Jendela izin dibuka sesaat sebelum aksi mutasi yang lolos guard/disetujui dan saat login.
 * Konfigurasi profil: QA_NETWORK_GUARD=enforce|observe|off, QA_NETWORK_GUARD_POST=observe|enforce,
 *   QA_READONLY_REQUEST_PATTERNS (regex, koma), QA_NETWORK_GUARD_IGNORE_HOSTS, QA_NETWORK_MUTATION_WINDOW_MS (8000), QA_RESOURCE_ID_KEYS (key ID tambahan di respons mutasi, koma).
 */
const list = v => String(v || '').split(',').map(s => s.trim()).filter(Boolean);
const DEFAULT_IGNORE = ['google-analytics.com', 'analytics.google.com', 'googletagmanager.com', 'doubleclick.net', 'segment.io', 'segment.com',
  'sentry.io', 'mixpanel.com', 'hotjar.com', 'clarity.ms', 'amplitude.com', 'facebook.com', 'facebook.net', 'datadoghq.com', 'newrelic.com', 'nr-data.net', 'intercom.io'];
/** ID resource dari respons JSON (id/uuid/key di akar, di data, atau data[0]). Nilai saja, tanpa isi lain respons. */
export function extractId(txt, keys = []) {
  let o; try { o = JSON.parse(String(txt).slice(0, 200000)); } catch { return null; }
  const pick = x => (x && typeof x === 'object' && !Array.isArray(x) ? (['id', 'uuid', 'key', ...keys].map(k => x[k]).find(v => v !== undefined && v !== null) ?? null) : null);
  const v = pick(o) ?? pick(o && o.data) ?? (Array.isArray(o && o.data) ? pick(o.data[0]) : null) ?? pick(o && o.result);
  return v === null || v === undefined || typeof v === 'object' ? null : String(v).slice(0, 80);
}
const maskPath = u => { try { const x = new URL(u); return `${x.pathname}${x.search ? '?…' : ''}`; } catch { return String(u).slice(0, 80); } };

export class NetworkGuard {
  constructor(env = {}) { this.reload(env); this.events = []; this.failed = []; this.consoleErrors = []; this.mutations = []; this.allowUntil = 0; this.strictUntil = 0; this.attached = new WeakSet(); this.policyMode = () => 'safe'; }
  reload(env = {}) {
    this.mode = ['enforce', 'observe', 'off'].includes(env.QA_NETWORK_GUARD) ? env.QA_NETWORK_GUARD : 'enforce';
    this.enforcePost = env.QA_NETWORK_GUARD_POST === 'enforce';
    this.ignoreHosts = [...DEFAULT_IGNORE, ...list(env.QA_NETWORK_GUARD_IGNORE_HOSTS)];
    this.readonly = list(env.QA_READONLY_REQUEST_PATTERNS).map(p => { try { return new RegExp(p, 'i'); } catch { return null; } }).filter(Boolean);
    this.windowMs = Number(env.QA_NETWORK_MUTATION_WINDOW_MS || 8000);
    this.idKeys = list(env.QA_RESOURCE_ID_KEYS); // key ID tambahan khusus app (mis. di .secrets/<ALIAS>.env), default: id, uuid, key
    return this;
  }
  get active() { return this.mode !== 'off'; }
  /** Jendela izin untuk aksi mutasi yang sudah lolos guard/disetujui (atau login). */
  allowWindow(ms = this.windowMs, label = '') { this.allowUntil = Date.now() + ms; this.strictUntil = 0; this.allowLabel = label; }
  /** Jendela ketat: aksi diklaim tidak memutasi -> request mutasi apa pun (termasuk POST) dibatalkan. */
  strictWindow(ms = 5000, label = '') { this.strictUntil = Date.now() + ms; this.allowUntil = 0; this.strictLabel = label; }
  closeWindows() { this.allowUntil = 0; this.strictUntil = 0; }

  async attach(context, policyMode) {
    if (policyMode) this.policyMode = policyMode;
    if (!context || this.attached.has(context)) return;
    this.attached.add(context);
    await context.route('**/*', route => this.handle(route));
    const hookPage = p => {
      p.on('console', m => { if (m.type() === 'error') this.consoleErrors.push({ t: Date.now(), text: String(m.text()).slice(0, 300) }); });
      p.on('pageerror', e => this.consoleErrors.push({ t: Date.now(), text: `pageerror: ${String(e.message).slice(0, 300)}` }));
    };
    context.pages().forEach(hookPage); context.on('page', hookPage);
    context.on('response', r => {
      try {
        const req = r.request(); const st = r.status();
        if (st >= 400) this.failed.push({ t: Date.now(), method: req.method(), path: maskPath(r.url()), status: st });
        // Audit: SEMUA request yang mengubah data dicatat beserta status (termasuk 2xx) dan ID resource dari respons.
        const kind = this.classifySafe(req);
        if (kind) {
          const ev = { t: Date.now(), method: req.method(), path: maskPath(r.url()), status: st, kind };
          this.mutations.push(ev);
          if (st < 400 && /json/i.test(r.headers()['content-type'] || '')) {
            r.text().then(txt => { const id = extractId(txt, this.idKeys); if (id) ev.resourceId = id; }).catch(() => {});
          }
        }
      } catch { /* */ }
    });
    context.on('requestfailed', r => { try { const f = r.failure(); if (f && !/blockedbyclient/i.test(f.errorText)) this.failed.push({ t: Date.now(), method: r.method(), path: maskPath(r.url()), status: f.errorText }); } catch { /* */ } });
  }

  classifySafe(req) { try { return this.classify(req); } catch { return null; } }
  classify(req) {
    const method = req.method().toUpperCase();
    if (['GET', 'HEAD', 'OPTIONS'].includes(method)) return null;
    let host = ''; try { host = new URL(req.url()).hostname; } catch { /* */ }
    if (this.ignoreHosts.some(h => host === h || host.endsWith(`.${h}`))) return null;
    if (this.readonly.some(rx => rx.test(req.url()))) return null;
    if (['PUT', 'PATCH', 'DELETE'].includes(method)) return 'mutation';
    const body = (req.postData() || '').slice(0, 4000);
    if (/(^|"query"\s*:\s*")\s*mutation\b/.test(body) || /^\s*mutation\b/.test(body)) return 'mutation';
    return method === 'POST' ? 'post' : 'mutation';
  }

  async handle(route) {
    const req = route.request(); let kind = null;
    try { kind = this.active ? this.classify(req) : null; } catch { kind = null; }
    if (!kind) return route.continue().catch(() => {});
    const now = Date.now(); const ev = { t: now, method: req.method(), path: maskPath(req.url()), kind, policyMode: this.policyMode() };
    if (now < this.allowUntil) { this.events.push({ ...ev, decision: 'ALLOWED', reason: `jendela aksi disetujui${this.allowLabel ? ` (${this.allowLabel})` : ''}` }); return route.continue().catch(() => {}); }
    const strict = now < this.strictUntil;
    const block = this.mode === 'enforce' && (kind === 'mutation' || strict || this.enforcePost);
    ev.decision = block ? 'BLOCKED' : (kind === 'post' ? 'OBSERVED' : 'UNEXPECTED');
    ev.reason = block ? (strict ? `request mutasi saat aksi diklaim tanpa mutasi${this.strictLabel ? ` (${this.strictLabel})` : ''}` : 'request mutasi di luar aksi yang disetujui')
      : kind === 'post' ? 'POST di luar aksi mutasi (dicatat; mungkin read-only)' : 'request mutasi di luar aksi (mode observe)';
    this.events.push(ev);
    return block ? route.abort('blockedbyclient').catch(() => {}) : route.continue().catch(() => {});
  }

  signals(since = 0) {
    const f = a => a.filter(x => x.t >= since);
    return { failedResponses: f(this.failed).slice(-30), consoleErrors: f(this.consoleErrors).slice(-30), networkGuard: f(this.events).slice(-50), mutationResponses: f(this.mutations).slice(-50) };
  }
  summary() {
    const by = d => this.events.filter(e => e.decision === d).length;
    return { mode: this.mode, postMode: this.enforcePost ? 'enforce' : 'observe', blocked: by('BLOCKED'), unexpected: by('UNEXPECTED'), postObserved: by('OBSERVED'), allowed: by('ALLOWED'),
      failedResponses: this.failed.length, consoleErrors: this.consoleErrors.length, mutationResponses: this.mutations.length, mutationResponses2xx: this.mutations.filter(m => m.status < 400).length };
  }
  reset() { this.events = []; this.failed = []; this.consoleErrors = []; this.mutations = []; this.closeWindows(); }
}
