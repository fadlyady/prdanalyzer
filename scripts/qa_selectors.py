#!/usr/bin/env python3
"""Registry selector per aplikasi (qa-selectors/v1).

Knowledge selector disimpan per project supaya run berikutnya tidak menebak ulang:
  projects/<slug>/knowledge/<platform>/selectors/_index.json        aturan pemanggilan, pola UI, flows, isu (mesin)
  projects/<slug>/knowledge/<platform>/selectors/pages/<page>.json  satu file per halaman/layar (mesin)
  projects/<slug>/knowledge/<platform>/selectors/SELECTORS.md       tampilan manusia (hasil `render`)
  registry.json lama (satu file) masih dibaca; simpan berikutnya otomatis dipecah per halaman.

Perintah:
  lookup   --alias A [--page /path] [--q kata]       cari target siap pakai untuk menyusun plan
  hints    --alias A --plan <plan.json>               cek tiap langkah plan: KNOWN / BARU / saran target
  harvest  --alias A --plan <plan.json> --run <dir>.. catat target yang terbukti DONE di run ber-guard
  harvest-probe --alias A --run <dir>..               catat hasil qa_probe_targets (probe_results.json): UNIQUE -> probed
  render   --alias A                                  tulis SELECTORS.md
  sync-mobile --alias A                               UI knowledge mobile (ui-knowledge.json) -> registry knowledge/mobile/selectors
  coverage --alias A --plan <plan.json>               cakupan target plan di registry (dipakai gerbang qa_plan.py ready)
  validate --alias A                                  skema + larangan host/URL/nomor/email
  testid-request --alias A [--platform web]          daftar elemen tanpa data-testid/id stabil -> permintaan ke dev (testid-requests.md)

Aturan: tidak ada host/URL lengkap, kredensial, atau nomor asli di registry. Nilai data
ditulis sebagai {{data.<set>.<field>}} (resolve dari projects/<slug>/data/sets.yaml).
"""
import argparse, json, re, sys, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts' / 'lib'))
import qa_paths  # noqa: E402
CONF_ORDER = {'verified': 0, 'probed': 1, 'inspected': 2, 'candidate': 3, 'stale': 4}


def reg_path(alias, platform='web'):
    """Path _index.json registry (folder selectors/ = parent)."""
    return pathlib.Path(qa_paths.selectors_dir(alias, platform)) / '_index.json'


def load_reg(alias, platform='web'):
    p = reg_path(alias, platform)
    return p, qa_paths.load_registry(str(p.parent), alias, platform)


def save_reg(p, reg):
    qa_paths.save_registry(str(p.parent), reg)


def _mini_yaml(text):
    """Parser YAML minimal (mapping bertingkat + skalar) bila PyYAML tidak terpasang."""
    root = {}; stack = [(-1, root)]
    for raw in text.splitlines():
        line = raw.split(' #')[0].rstrip() if not raw.lstrip().startswith('#') else ''
        if not line.strip() or ':' not in line:
            continue
        ind = len(line) - len(line.lstrip())
        key, _, val = line.strip().partition(':')
        while stack and stack[-1][0] >= ind:
            stack.pop()
        parent = stack[-1][1]
        val = val.strip()
        if val == '':
            parent[key] = {}; stack.append((ind, parent[key]))
        else:
            parent[key] = val.strip('"').strip("'")
    return root


def load_sets(alias, env='staging', plan=None):
    """Data uji project + overlay fitur (bila plan berada di projects/<slug>/features/<fitur>/plans/)."""
    if not pathlib.Path(qa_paths.project_path('data_sets', alias)).exists():
        return {}
    sets = qa_paths.load_sets(alias, qa_paths.feature_dir_of(plan) if plan else None, env)[0]
    if not sets:
        sys.exit(f'sets.yaml tanpa blok "{env}": {{{{data.*}}}} tidak bisa diresolve (harvest/hints akan salah).')
    return sets


def resolve(obj, sets):
    def rep(m):
        parts = m.group(1).split('.')
        node = sets
        for k in parts:
            node = node.get(k) if isinstance(node, dict) else None
        if isinstance(node, dict):
            node = node.get('value')
        return str(node) if node is not None else m.group(0)
    if isinstance(obj, str):
        return re.sub(r'\{\{data\.([\w.]+)\}\}', rep, obj)
    if isinstance(obj, dict):
        return {k: resolve(v, sets) for k, v in obj.items()}
    return obj


def norm_target(t):
    t = dict(t or {})
    return json.dumps({k: (re.sub(r'\s+', ' ', v.strip().lower()) if isinstance(v, str) else v)
                       for k, v in sorted(t.items())}, ensure_ascii=False)


def iter_elements(reg):
    for pk, page in reg.get('pages', {}).items():
        for ek, el in page.get('elements', {}).items():
            yield pk, ek, page, el


def param_match(action, t, reg, sets):
    """Cocokkan target konkret dengan entri registry yang memuat {{param:x}} (wildcard)."""
    nt = json.loads(norm_target(t))
    for pk, ek, page, el in iter_elements(reg):
        rt = resolve(el.get('target') or {}, sets)
        if el.get('action') != action or '{{param:' not in json.dumps(rt) or set(rt) != set(nt):
            continue
        ok = True
        for k, v in json.loads(norm_target(rt)).items():
            if isinstance(v, str) and '{{param:' in v:
                rx = '^' + re.sub(r'\\\{\\\{param:[^}]+\\\}\\\}', '.+', re.escape(v)) + '$'
                ok = ok and bool(re.match(rx, str(nt.get(k, ''))))
            else:
                ok = ok and v == nt.get(k)
        if ok:
            return pk, ek, el
    return None


def find_el(reg, sets, action, t, cur=None):
    """Cari elemen registry untuk target konkret; utamakan halaman yang path-nya = cur."""
    nt = norm_target(t)
    hits = [(pk, ek, el) for pk, ek, page, el in iter_elements(reg)
            if el.get('action') in (None, action) and norm_target(resolve(el.get('target'), sets)) == nt]
    if not hits:
        ph = param_match(action, t, reg, sets)
        hits = [ph] if ph else []
    if cur and len(hits) > 1:
        pk_cur = page_for_path(reg, cur)
        hits.sort(key=lambda h: h[0] != pk_cur)
    return hits[0] if hits else None


def page_for_path(reg, path):
    path = (path or '').rstrip('/') or '/'
    for pk, page in reg.get('pages', {}).items():
        if path in [p.rstrip('/') or '/' for p in page.get('paths', [])]:
            return pk
    return None


def call_hint(t):
    t = t or {}
    if 'selector' in t:
        return 'qa_execute_action({selector: "%s"})  # selector TINGKAT ATAS, bukan target.selector' % t['selector']
    return 'qa_execute_action({target: %s})' % json.dumps(t, ensure_ascii=False)


def mask_numbers(t):
    masked = False
    out = {}
    for k, v in (t or {}).items():
        if isinstance(v, str) and re.search(r'\d{10,}', v):
            v = re.sub(r'\d{10,}', '{{param:number}}', v); masked = True
        out[k] = v
    return out, masked


def slug(s):
    s = re.sub(r'[^a-z0-9]+', '_', (s or '').lower()).strip('_')
    return s[:40] or 'el'


# ---------------- commands ----------------

def cmd_lookup(a):
    _, reg = load_reg(a.alias, a.platform)
    q = (a.q or '').lower()
    rows = []
    for pk, ek, page, el in iter_elements(reg):
        if a.page and a.page.rstrip('/') not in [p.rstrip('/') for p in page.get('paths', [])] and a.page != pk:
            continue
        hay = ' '.join([pk, ek, el.get('label', ''), json.dumps(el.get('target', {}), ensure_ascii=False), el.get('notes', '')]).lower()
        if q and q not in hay:
            continue
        rows.append((CONF_ORDER.get(el.get('confidence'), 9), pk, ek, el))
    for _, pk, ek, el in sorted(rows, key=lambda r: (r[1], r[0], r[2])):
        mut = (el.get('mutation') or {}).get('category', '-')
        print(f"[{el.get('confidence')}] {pk}.{ek} | {el.get('action')} | mutasi={mut} | runs={len(el.get('verified_runs', []))}")
        print(f"    {el.get('label', '')}")
        print(f"    plan target : {json.dumps(el.get('target'), ensure_ascii=False)}")
        print(f"    panggil     : {call_hint(el.get('target'))}")
        if el.get('notes'):
            print(f"    catatan     : {el['notes']}")
    if not rows:
        print('Tidak ada entri. Ambil dari qa_snapshot lalu harvest setelah run.')


def cmd_hints(a):
    _, reg = load_reg(a.alias, a.platform)
    sets = load_sets(a.alias, plan=a.plan)
    plan = json.loads(pathlib.Path(a.plan).read_text())
    known = new = 0
    for tc in plan.get('testcases', []):
        print(f"== {tc['id']}")
        cur = None
        for s in tc.get('steps', []):
            t = s.get('target') or {}
            if s.get('action') == 'navigate':
                cur = t.get('path') or cur
                continue
            if not t:
                continue
            hit = find_el(reg, sets, s.get('action'), t, cur)
            if hit:
                known += 1
                pk, ek, el = hit
                warn = ''
                cat = (el.get('mutation') or {}).get('category')
                if cat and (s.get('mutation') or {}).get('category') != cat:
                    warn = f"  !! plan harus deklarasi mutation.category={cat}"
                print(f"  {s['id']}: KNOWN {pk}.{ek} [{el.get('confidence')}, {len(el.get('verified_runs', []))} run]{warn}")
            else:
                new += 1
                terms = re.findall(r'"([^"]+)"', s.get('desc', '')) + [str(v) for v in t.values() if isinstance(v, str)]
                sug = []
                for pk, ek, page, el in iter_elements(reg):
                    lab = (el.get('label', '') + ' ' + json.dumps(el.get('target'), ensure_ascii=False)).lower()
                    if any(x.lower() in lab for x in terms if len(x) > 3):
                        sug.append(f"{pk}.{ek}")
                print(f"  {s['id']}: BARU (verifikasi dengan qa_snapshot){' | mirip: ' + ', '.join(sug[:3]) if sug else ''}")
            if 'selector' in t:
                print(f"       -> kirim sebagai parameter `selector` tingkat atas")
    print(f"\nRingkasan: KNOWN {known}, BARU {new}")


def cmd_harvest_probe(a):
    """probe_results.json (qa_probe_targets) -> key 'page.element' yang UNIQUE dinaikkan ke 'probed'; NOT_FOUND/AMBIGUOUS -> 'stale' (kecuali verified)."""
    p, reg = load_reg(a.alias, a.platform)
    up = down = 0
    for run in a.run:
        f = pathlib.Path(run) / 'probe_results.json'
        if not f.exists():
            continue
        run_id = re.sub(r'^.*_(\d{8}_\d{6})$', r'\1', pathlib.Path(run).name)
        for rec in json.loads(f.read_text()):
            for r in rec.get('results', []):
                pk, _, ek = str(r.get('key') or '').partition('.')
                el = reg.get('pages', {}).get(pk, {}).get('elements', {}).get(ek)
                if not el:
                    continue
                if r.get('status') == 'UNIQUE':
                    if el.get('confidence') not in ('verified',):
                        el['confidence'] = 'probed'; up += 1
                    el['last_probe'] = run_id
                elif r.get('status') in ('NOT_FOUND', 'AMBIGUOUS') and el.get('confidence') != 'verified':
                    el['confidence'] = 'stale'; el['last_failure'] = run_id; el['probe_status'] = r.get('status'); down += 1
    save_reg(p, reg)
    print(f'harvest-probe: {up} naik ke probed, {down} stale. Jalankan render lalu validate.')


def cmd_harvest(a):
    p, reg = load_reg(a.alias, a.platform)
    sets = load_sets(a.alias, plan=a.plan)
    plan = json.loads(pathlib.Path(a.plan).read_text())
    added = stamped = 0
    for run in a.run:
        rd = pathlib.Path(run)
        run_id = re.sub(r'^.*_(\d{8}_\d{6})$', r'\1', rd.name)
        st = {}
        for line in (rd / 'actions.jsonl').read_text().splitlines():
            e = json.loads(line)
            if e.get('tool') in ('action', 'navigate') and e.get('tcId') and e.get('stepId'):
                st.setdefault((e['tcId'], e['stepId']), []).append(e.get('status'))
        for tc in [*plan.get('setup', []), *plan.get('testcases', []), *plan.get('teardown', [])]:  # setup/teardown juga bukti run ber-guard
            cur = None
            for s in tc.get('steps', []):
                t = s.get('target') or {}
                if s.get('action') == 'navigate':
                    cur = t.get('path') or cur
                    continue
                if not t:
                    continue
                statuses = st.get((tc['id'], s['id']), [])
                if not statuses:
                    continue
                done = 'DONE' in statuses
                hit = find_el(reg, sets, s.get('action'), t, cur)
                if not hit and done:
                    pk = page_for_path(reg, cur) or slug(cur or 'unknown')
                    page = reg['pages'].setdefault(pk, {'title': '', 'paths': [cur] if cur else [], 'elements': {}})
                    tm, masked = mask_numbers(t)
                    ek = slug(t.get('name') or t.get('text') or t.get('placeholder') or t.get('label') or t.get('selector'))
                    while ek in page['elements']:
                        ek += '_x'
                    page['elements'][ek] = {
                        'label': s.get('desc', ''), 'action': s.get('action'), 'target': tm,
                        'mutation': s.get('mutation'), 'confidence': 'verified', 'verified_runs': [],
                        'source': f'harvest {run_id}', 'notes': 'Nilai bernomor disamarkan {{param:number}}: ganti dengan {{data.x}}.' if masked else ''}
                    hit = (pk, ek, page['elements'][ek])
                    added += 1
                if not hit:
                    continue
                el = hit[2]
                if done:
                    if run_id not in el.setdefault('verified_runs', []):
                        el['verified_runs'].append(run_id); stamped += 1
                    el['confidence'] = 'verified'
                    el['last_verified'] = run_id
                elif any(x in ('FAILED', 'AMBIGUOUS') for x in statuses):
                    # gagal bisa karena overlay/popup, bukan selector salah: entri verified tidak diturunkan
                    el['last_failure'] = run_id
                    if el.get('confidence') != 'verified':
                        el['confidence'] = 'stale'
                    el['failures'] = el.get('failures', 0) + 1
                if 'PLAN_VIOLATION' in statuses:
                    el['plan_violations'] = el.get('plan_violations', 0) + 1
    save_reg(p, reg)
    print(f'harvest selesai: {added} entri baru, {stamped} stempel run. Jalankan `render` lalu `validate`.')


def cmd_render(a):
    p, reg = load_reg(a.alias, a.platform)
    out = [f"# Knowledge selector {reg['alias']} ({reg['platform']})", '',
           f"> Dihasilkan dari `_index.json` + `pages/*.json` oleh `scripts/qa_selectors.py render` ({reg.get('updated_at')}). Jangan edit file ini; edit registry (pages/<page>.json) lalu render ulang.", '',
           'Tingkat keyakinan: **verified** = DONE di run ber-guard · **probed** = unik (1 elemen terlihat) saat probe read-only lewat guard · **inspected** = dilihat saat inspeksi read-only, belum pernah dijalankan · **candidate** = usulan · **stale** = gagal di run terakhir.', '',
           '## Aturan pemanggilan', '']
    out += [f'{i}. {r}' for i, r in enumerate(reg.get('call_rules', []), 1)]
    out += ['', '## Pola UI', '']
    for k, v in reg.get('ui_patterns', {}).items():
        out.append(f"- **{k}**: {v.get('desc', '')}")
    for pk, page in reg.get('pages', {}).items():
        out += ['', f"## {page.get('title') or pk} (`{pk}`)", '', 'Path: ' + ', '.join(f'`{x}`' for x in page.get('paths', [])), '']
        if page.get('notes'):
            out += [page['notes'], '']
        out += ['| Elemen | Aksi | Target plan | Mutasi | Keyakinan | Catatan |', '| --- | --- | --- | --- | --- | --- |']
        for ek, el in page.get('elements', {}).items():
            t = json.dumps(el.get('target'), ensure_ascii=False).replace('|', '\\|')
            runs = len(el.get('verified_runs', []))
            conf = el.get('confidence', '') + (f' ({runs} run)' if runs else '')
            note = (el.get('notes', '') or '').replace('|', '\\|').replace('\n', ' ')
            out.append(f"| `{ek}` {el.get('label', '')} | {el.get('action')} | `{t}` | {(el.get('mutation') or {}).get('category', '-')} | {conf} | {note} |")
    if reg.get('flows'):
        out += ['', '## Alur (urutan elemen)', '']
        for fk, f in reg['flows'].items():
            out.append(f"- **{fk}**: " + ' → '.join(f'`{x}`' for x in f.get('steps', [])) + (f" — {f['notes']}" if f.get('notes') else ''))
    if reg.get('known_issues'):
        out += ['', '## Isu yang diketahui', '']
        out += [f"- {x}" for x in reg['known_issues']]
    md = p.parent / 'SELECTORS.md'
    md.write_text('\n'.join(out) + '\n')
    print(f'tulis {md.relative_to(ROOT)}')


DENY = [(r'https?://', 'URL lengkap'), (r'\b[\w-]+\.(?:id|com|net|io|co|org|dev|app)\b(?!\])', 'nama host'),
        (r'(?<![\w{])\+?\d{10,}', 'nomor panjang (telepon/ID)'), (r'[\w.+-]+@[\w-]+\.', 'email'),
        (r'(?i)pass(word)?\s*[:=]', 'kredensial')]


def cmd_validate(a):
    p, reg = load_reg(a.alias, a.platform)
    errs = []
    if reg.get('schema') != 'qa-selectors/v1':
        errs.append('schema bukan qa-selectors/v1')
    for pk, ek, page, el in iter_elements(reg):
        for f in ('label', 'action', 'target', 'confidence'):
            if f not in el:
                errs.append(f'{pk}.{ek}: field {f} kosong')
        if el.get('confidence') not in CONF_ORDER:
            errs.append(f'{pk}.{ek}: confidence tidak dikenal')
        t = el.get('target') or {}
        if 'selector' in t and len(t) > 1:
            errs.append(f'{pk}.{ek}: target selector tidak boleh dicampur key lain')
    for fk, f in reg.get('flows', {}).items():
        for ref in f.get('steps', []):
            if ref.startswith('nav:'):
                continue  # langkah navigasi path (flow teardown)
            pk, _, ek = ref.partition('.')
            if ek not in reg.get('pages', {}).get(pk, {}).get('elements', {}):
                errs.append(f'flow {fk}: {ref} tidak ada')
    text = p.read_text()
    for pat, what in DENY:
        for m in re.finditer(pat, text):
            errs.append(f'terlarang ({what}): ...{text[max(0, m.start() - 20):m.end() + 5]}...')
    if errs:
        print('INVALID'); [print(' -', e) for e in errs]; sys.exit(1)
    n = sum(1 for _ in iter_elements(reg))
    print(f'VALID: {len(reg.get("pages", {}))} halaman, {n} elemen, {len(reg.get("flows", {}))} alur')


READY_CONF = ('verified', 'probed')
MOB_NO_TARGET = ('manual', 'home', 'capture', 'remember', 'device', 'inspect', 'ensureApp', 'ifVisible')


def _plan_targets(plan):
    """(tc, step_id, action, target, page) untuk setiap target konkret di plan web/android."""
    android = plan.get('platform') == 'android'
    for grp in ('setup', 'testcases', 'teardown'):
        for tc in plan.get(grp) or []:
            cur = None
            for s in tc.get('steps') or []:
                if android:
                    if any(k in s for k in MOB_NO_TARGET):
                        continue
                    act = s.get('do') or ('assert' if s.get('assert') else None)
                    if s.get('anyOf'):
                        for k, a2 in enumerate(s['anyOf']):
                            if a2.get('target'): yield tc['id'], f"{s.get('id')}.{k + 1}", 'assert', a2['target'], None
                        continue
                    for t in ([s['target']] if s.get('target') else []) + list(s.get('targets') or []):
                        yield tc['id'], s.get('id'), act, t, None
                    continue
                t = s.get('target') or {}
                if s.get('action') == 'navigate':
                    cur = t.get('path') or cur; continue
                if t:
                    yield tc['id'], s.get('id'), s.get('action'), t, cur
                for k, ck in enumerate(s.get('check') or []):
                    if ck.get('target'):
                        yield tc['id'], f"{s.get('id')}.c{k + 1}", 'assert', ck['target'], cur


def coverage(alias, plan_path):
    """Cakupan target plan di registry: OK (verified/probed), BELUM_TERBUKTI (inspected/candidate), STALE, BARU, DINAMIS."""
    plan = json.loads(pathlib.Path(plan_path).read_text())
    platform = 'android' if plan.get('platform') == 'android' else 'web'
    _, reg = load_reg(alias, platform)
    sets = load_sets(alias, plan=plan_path) if pathlib.Path(qa_paths.project_path('data_sets', alias)).exists() else {}
    rows = []
    for tcid, sid, act, t, cur in _plan_targets(plan):
        if isinstance(t, dict) and (t.get('position') or t.get('near') or t.get('relativeTo')):
            rows.append({'tc': tcid, 'step': sid, 'target': t, 'status': 'DINAMIS', 'confidence': None, 'element': None, 'page': cur}); continue
        # Semua entri dengan target sama: utamakan halaman aktif; bila target tidak ada di halaman aktif
        # (mis. form/modal setelah klik), ambil tingkat keyakinan terbaik dari halaman lain (komponen yang sama).
        nt = norm_target(t)
        hits = [(pk, ek, el) for pk, ek, page, el in iter_elements(reg)
                if (act == 'assert' or el.get('action') in (None, act)) and norm_target(resolve(el.get('target'), sets)) == nt]
        if not hits and act != 'assert':
            ph = find_el(reg, sets, act, t, cur)
            hits = [ph] if ph else []
        pk_cur = page_for_path(reg, cur) if cur else None
        pool = [h for h in hits if h[0] == pk_cur] or hits
        pool.sort(key=lambda h: CONF_ORDER.get(h[2].get('confidence'), 9))
        hit = pool[0] if pool else None
        if not hit:
            rows.append({'tc': tcid, 'step': sid, 'target': t, 'status': 'BARU', 'confidence': None, 'element': None, 'page': cur}); continue
        pk, ek, el = hit; conf = el.get('confidence')
        st = 'OK' if conf in READY_CONF else ('STALE' if conf == 'stale' else 'BELUM_TERBUKTI')
        rows.append({'tc': tcid, 'step': sid, 'target': t, 'status': st, 'confidence': conf, 'element': f'{pk}.{ek}', 'page': cur})
    return rows


def cmd_coverage(a):
    rows = coverage(a.alias, a.plan)
    cnt = {}
    for r in rows: cnt[r['status']] = cnt.get(r['status'], 0) + 1
    for r in rows:
        if r['status'] not in ('OK',):
            print(f"  {r['tc']}/{r['step']}: {r['status']} {json.dumps(r['target'], ensure_ascii=False)}{' -> ' + r['element'] + ' [' + str(r['confidence']) + ']' if r['element'] else ''}")
    print('Ringkasan: ' + ', '.join(f'{k} {v}' for k, v in sorted(cnt.items())))
    sys.exit(0 if not any(r['status'] in ('BARU', 'BELUM_TERBUKTI', 'STALE') for r in rows) else 1)


MOB_CONF = {'curated': 'verified', 'active': 'probed'}


def cmd_sync_mobile(a):
    """ui-knowledge.json per package (hasil probe & run mobile) -> registry selector mobile (format sama dengan web).
    curated -> verified, active (terlihat di probe/run) -> probed, stale -> stale, tanpa id/label -> candidate.
    Entri hasil harvest/manual (source bukan 'ui-knowledge') dipertahankan."""
    p, reg = load_reg(a.alias, 'android')
    kb_dir = pathlib.Path(qa_paths.project_path('mobile_knowledge', a.alias))
    added = 0
    pages = {pk: pg for pk, pg in reg.get('pages', {}).items()}
    for pk, pg in pages.items():  # buang entri sinkron lama, pertahankan yang lain
        pg['elements'] = {k: v for k, v in (pg.get('elements') or {}).items() if not str(v.get('source', '')).startswith('ui-knowledge')}
    for kf in sorted(kb_dir.glob('*/ui-knowledge.json')):
        kb = json.loads(kf.read_text())
        pkg = (kb.get('app') or {}).get('package') or kf.parent.name
        for sk, scr in (kb.get('screens') or {}).items():
            pg = pages.setdefault(sk, {'title': scr.get('title') or sk, 'paths': [sk], 'notes': f'package {pkg}; howToReach: ' + ' > '.join(scr.get('howToReach') or []), 'elements': {}})
            pg.setdefault('paths', [sk])
            for ek, el in (scr.get('elements') or {}).items():
                st = str(el.get('status') or '')
                conf = 'stale' if st.startswith('stale') else MOB_CONF.get(st, 'candidate')
                if str(el.get('confidence', '')).startswith('LOW'): conf = 'candidate'
                base = {'label': el.get('label') or el.get('id') or ek, 'action': None, 'mutation': None, 'confidence': conf, 'verified_runs': [],
                        'source': f'ui-knowledge {pkg}', 'notes': el.get('note') or ''}
                if el.get('id'):
                    pg['elements'][re.sub(r'[^\w]+', '_', ek)] = {**base, 'target': {'id': el['id']}}; added += 1
                if el.get('label'):
                    pg['elements'][re.sub(r'[^\w]+', '_', ek) + '__label'] = {**base, 'target': {'label': el['label']}}; added += 1
    reg['pages'] = pages; reg['platform'] = 'android'; reg['alias'] = a.alias
    save_reg(p, reg)
    print(f'sync-mobile: {added} entri dari ui-knowledge -> {p.parent.relative_to(ROOT)} ({len(pages)} layar). Jalankan render lalu validate --platform android.')


TESTID_RX = re.compile(r'data-testid|testid|data-test|resource-id|accessibility', re.I)


def cmd_testid_request(a):
    """Elemen registry yang ditemukan lewat teks/posisi/placeholder (rapuh, rawan LOW CONFIDENCE) -> permintaan data-testid ke dev."""
    _, reg = load_reg(a.alias, a.platform)
    rows = []
    for pk, ek, page, el in iter_elements(reg):
        tgt = el.get('target') or {}
        flat = json.dumps(tgt, ensure_ascii=False)
        if TESTID_RX.search(flat) or 'id' in tgt or 'resourceId' in tgt:
            continue
        risk = []
        if any(k in tgt for k in ('position', 'near', 'index', 'nth')):
            risk.append('posisi/urutan')
        if 'text' in tgt and not tgt.get('exact'):
            risk.append('teks tanpa exact')
        if (el.get('failures') or 0) > 0:
            risk.append(f"gagal {el['failures']}x")
        if el.get('confidence') not in ('verified',):
            risk.append(f"keyakinan {el.get('confidence') or '-'}")
        if el.get('mutation'):
            risk.append('aksi mutasi')
        prio = 'Tinggi' if (el.get('mutation') or (el.get('failures') or 0) or any(r.startswith('posisi') for r in risk)) else ('Sedang' if risk else 'Rendah')
        rows.append((prio, pk, ek, el.get('label') or '-', flat[:90], ', '.join(risk) or 'teks/placeholder saja', f"{slug(pk)}-{slug(ek)}"))
    order = {'Tinggi': 0, 'Sedang': 1, 'Rendah': 2}
    rows.sort(key=lambda r: (order[r[0]], r[1], r[2]))
    out = reg_path(a.alias, a.platform).parent / 'testid-requests.md'
    L = [f'# Permintaan data-testid untuk dev ({a.platform})', '',
         f'_Dibuat `qa_selectors.py testid-request` {datetime.datetime.now():%Y-%m-%d %H:%M}. Elemen berikut ditemukan otomasi lewat teks/placeholder/posisi; '
         'atribut `data-testid` stabil membuat asersi lebih kuat (mengurangi PASSED LOW CONFIDENCE) dan mencegah salah klik saat UI berubah._', '',
         f'Ringkasan: Tinggi {sum(r[0] == "Tinggi" for r in rows)} · Sedang {sum(r[0] == "Sedang" for r in rows)} · Rendah {sum(r[0] == "Rendah" for r in rows)}', '',
         '| Prioritas | Halaman | Elemen | Label | Target sekarang | Alasan | Usulan data-testid |', '| --- | --- | --- | --- | --- | --- | --- |']
    L += [f'| {p} | {pk} | {ek} | {lb} | `{tg}` | {why} | `{sug}` |' for p, pk, ek, lb, tg, why, sug in rows]
    out.write_text('\n'.join(L) + '\n', encoding='utf-8')
    print(f'{len(rows)} elemen tanpa data-testid -> {out.relative_to(qa_paths.DATA_ROOT) if str(out).startswith(str(qa_paths.DATA_ROOT)) else out}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('lookup', 'hints', 'harvest', 'harvest-probe', 'render', 'validate', 'coverage', 'sync-mobile', 'testid-request'):
        s = sp.add_parser(name)
        s.add_argument('--alias', required=True)
        s.add_argument('--platform', default='web')
        if name == 'lookup':
            s.add_argument('--page'); s.add_argument('--q')
        if name in ('hints', 'harvest', 'coverage'):
            s.add_argument('--plan', required=True)
        if name in ('harvest', 'harvest-probe'):
            s.add_argument('--run', nargs='+', required=True)
    a = ap.parse_args()
    globals()['cmd_' + a.cmd.replace('-', '_')](a)


if __name__ == '__main__':
    main()
