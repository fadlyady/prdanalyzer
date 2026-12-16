"""qa_paths — pasangan Python untuk scripts/lib/qa-env.cjs: lokasi folder dari scripts/lib/qa-paths.json.

Dipakai semua skrip Python agar struktur folder cukup diubah di satu file (qa-paths.json).
  project_dir(alias)        projects/<slug>/ (dicari lewat `alias:` di project.yaml; fallback projects/<ALIAS>/)
  features_dir(alias)       projects/<slug>/features/
  feature_from_path(file)   <fitur> bila file ada di projects/<slug>/features/<fitur>/...
  support_dirs(feature_dir) test-data/files fitur -> fixtures generik
  load_registry / save_registry   registry selector terpecah per halaman (_index.json + pages/<page>.json)
  load_sets(alias, feature_dir)   data uji: projects/<slug>/data/sets.yaml + overlay features/<fitur>/test-data/sets.yaml
"""
import json, os, re, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
with open(os.path.join(HERE, 'qa-paths.json'), encoding='utf-8') as _f:
    PATHS = json.load(_f)
# DATA_ROOT: lokasi data (projects/, .secrets/, .env, run tanpa fitur). Default = root repo; selftest memakai
# QA_DATA_ROOT sementara agar tidak pernah menulis ke repo. Kode, template, dan fixtures selalu di ROOT.
DATA_ROOT = os.path.abspath(os.environ.get('QA_DATA_ROOT') or ROOT)
DATA_KEYS = set(PATHS.get('data_keys', []))


def env_file():
    """File .env root (penunjuk profil aktif) di DATA_ROOT."""
    return os.path.join(DATA_ROOT, '.env')


def data_path(rel):
    """Path tersimpan di artefak (relatif root) -> absolut; dicoba relatif ROOT lalu DATA_ROOT."""
    if not rel or os.path.isabs(rel):
        return rel
    for base in (ROOT, DATA_ROOT):
        p = os.path.join(base, rel)
        if os.path.exists(p):
            return p
    return os.path.join(DATA_ROOT, rel)


def path(*keys):
    """Path absolut dari kunci qa-paths.json, mis. path('fixtures'), path('mcp', 'browser')."""
    v = PATHS
    for k in keys:
        v = v.get(k) if isinstance(v, dict) else None
    if not isinstance(v, str):
        raise KeyError('qa-paths.json tidak punya kunci ' + '.'.join(keys))
    return os.path.join(DATA_ROOT if keys and keys[0] in DATA_KEYS else ROOT, v)


def active_alias():
    a = os.environ.get('QA_ACTIVE_PROFILE', '').strip()
    if not a and os.path.isfile(env_file()):
        for line in open(env_file(), encoding='utf-8'):
            if line.strip().startswith('QA_ACTIVE_PROFILE='):
                a = line.split('=', 1)[1].strip().strip('"').strip("'")
    return a or None


def projects_root():
    return os.path.join(DATA_ROOT, PATHS['projects'])


def project_dir(alias=None):
    alias = alias or active_alias()
    if not alias:
        return None
    base = projects_root()
    if os.path.isdir(base):
        for d in sorted(os.listdir(base)):
            if d.startswith(('_', '.')):
                continue
            for f in PATHS['project_files']:
                pf = os.path.join(base, d, f)
                if os.path.isfile(pf):
                    m = re.search(r'^alias:\s*["\']?([A-Za-z0-9_-]+)', open(pf, encoding='utf-8').read(), re.M)
                    if m and m.group(1) == alias:
                        return os.path.join(base, d)
    return os.path.join(base, alias)


def file_prefix(feature_dir):
    """Prefiks nama artefak: project.yaml › file_prefix, kosong = slug folder project (D-028)."""
    pd = os.path.dirname(os.path.dirname(os.path.abspath(feature_dir)))
    for f in PATHS['project_files']:
        pf = os.path.join(pd, f)
        if os.path.isfile(pf):
            m = re.search(r'^file_prefix:\s*["\']?([A-Za-z0-9_.-]*)', open(pf, encoding='utf-8').read(), re.M)
            if m and m.group(1):
                return m.group(1)
    return os.path.basename(pd)


def prefixed(feature_dir, name):
    """Nama file berprefiks untuk folder fitur: <prefix>_<fitur>_<name>."""
    fd = os.path.abspath(feature_dir)
    return PATHS['artifact_pattern'].format(prefix=file_prefix(fd), feature=os.path.basename(fd), name=name)


def artifact(feature_dir, key):
    """Path artefak fitur (kunci qa-paths.json › artifacts). Yang sudah ada dipakai (nama baru, lalu nama dasar lama);
    bila belum ada keduanya -> nama baru berprefiks."""
    fd = os.path.abspath(feature_dir); base = PATHS['artifacts'][key]
    new, old = os.path.join(fd, prefixed(fd, base)), os.path.join(fd, base)
    if os.path.exists(new) or not os.path.exists(old):
        return new
    return old


def features_dir(alias=None):
    p = project_dir(alias)
    return os.path.join(p, PATHS['features']) if p else None


def project_path(key, alias=None, platform='web'):
    p = project_dir(alias)
    return os.path.join(p, PATHS['project'][key].replace('{platform}', platform)) if p else None


def secrets_file(alias=None):
    alias = alias or active_alias()
    return os.path.join(DATA_ROOT, PATHS['secrets'], f'{alias}.env') if alias else None


def feature_from_path(file):
    """<fitur> bila file berada di projects/<slug>/features/<fitur>/...; selain itu None."""
    if not file:
        return None
    rel = os.path.relpath(os.path.abspath(file), projects_root()).split(os.sep)
    if len(rel) >= 4 and not rel[0].startswith(('..', '_')) and rel[1] == PATHS['features'] and not rel[2].startswith('_'):
        return rel[2]
    return None


def feature_dir_of(file):
    """Folder fitur dari path file di dalamnya, atau None."""
    f = feature_from_path(file)
    if not f:
        return None
    rel = os.path.relpath(os.path.abspath(file), projects_root()).split(os.sep)
    return os.path.join(projects_root(), rel[0], rel[1], rel[2])


def support_dirs(feature_dir=None):
    out = []
    if feature_dir:
        out.append(os.path.join(feature_dir, PATHS['feature']['test_files']))
    out.append(path('fixtures'))
    return out


def find_support_file(name, feature_dir=None):
    b = os.path.basename(str(name or ''))
    for d in support_dirs(feature_dir):
        f = os.path.join(d, b)
        if b and os.path.isfile(f):
            return f
    return None


def unassigned_runs(platform='web'):
    return os.path.join(DATA_ROOT, PATHS['unassigned_runs']['android' if platform == 'android' else 'web'])


def all_feature_dirs():
    """Semua folder fitur di semua project: [(slug, fitur, path)]."""
    out = []
    base = projects_root()
    if not os.path.isdir(base):
        return out
    for slug in sorted(os.listdir(base)):
        fd = os.path.join(base, slug, PATHS['features'])
        if slug.startswith(('_', '.')) or not os.path.isdir(fd):
            continue
        for f in sorted(os.listdir(fd)):
            if os.path.isdir(os.path.join(fd, f)) and not f.startswith('.'):
                out.append((slug, f, os.path.join(fd, f)))
    return out


# ---------------- registry selector (qa-selectors/v1) terpecah per halaman ----------------
EMPTY_REG = {'schema': 'qa-selectors/v1', 'alias': None, 'platform': 'web', 'updated_at': None,
             'call_rules': [], 'ui_patterns': {}, 'pages': {}, 'flows': {}, 'known_issues': []}


def selectors_dir(alias=None, platform='web'):
    # android/ios memakai folder knowledge/mobile/ (sama dengan UI knowledge mobile)
    return project_path('selectors', alias, 'mobile' if platform in ('android', 'ios', 'mobile') else 'web')


def load_registry(sel_dir, alias=None, platform='web'):
    """Gabungkan _index.json + pages/*.json; registry.json lama tetap dibaca (kompatibilitas)."""
    idx = os.path.join(sel_dir, '_index.json')
    legacy = os.path.join(sel_dir, 'registry.json')
    if os.path.isfile(idx):
        reg = json.load(open(idx, encoding='utf-8'))
        reg['pages'] = {}
        pd = os.path.join(sel_dir, 'pages')
        if os.path.isdir(pd):
            for fn in sorted(os.listdir(pd)):
                if fn.endswith('.json'):
                    pg = json.load(open(os.path.join(pd, fn), encoding='utf-8'))
                    key = pg.pop('_key', fn[:-5])
                    reg['pages'][key] = pg
        return reg
    if os.path.isfile(legacy):
        return json.load(open(legacy, encoding='utf-8'))
    reg = json.loads(json.dumps(EMPTY_REG))
    reg.update({'alias': alias, 'platform': platform})
    return reg


def _page_file(key):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', key).strip('_') or 'page'


def save_registry(sel_dir, reg, stamp=True):
    """Tulis _index.json (aturan, pola UI, flows, isu) + pages/<page>.json (1 file per halaman)."""
    if stamp:
        reg['updated_at'] = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
    pd = os.path.join(sel_dir, 'pages')
    os.makedirs(pd, exist_ok=True)
    index = {k: v for k, v in reg.items() if k != 'pages'}
    index['pages_dir'] = 'pages/'
    with open(os.path.join(sel_dir, '_index.json'), 'w', encoding='utf-8') as f:
        f.write(json.dumps(index, ensure_ascii=False, indent=2) + '\n')
    keep = set()
    for key, pg in (reg.get('pages') or {}).items():
        fn = _page_file(key) + '.json'; keep.add(fn)
        body = dict(pg); body['_key'] = key
        with open(os.path.join(pd, fn), 'w', encoding='utf-8') as f:
            f.write(json.dumps(body, ensure_ascii=False, indent=2) + '\n')
    for fn in os.listdir(pd):  # halaman yang dihapus dari registry
        if fn.endswith('.json') and fn not in keep:
            os.remove(os.path.join(pd, fn))
    legacy = os.path.join(sel_dir, 'registry.json')
    if os.path.isfile(legacy):
        os.remove(legacy)


# ---------------- data uji: sets.yaml project + overlay fitur ----------------
def mini_yaml(text):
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
        elif val != '{}':
            parent[key] = val.strip('"').strip("'")
    return root


def _read_yaml(f):
    text = open(f, encoding='utf-8').read()
    try:
        import yaml
        return yaml.safe_load(text) or {}
    except ImportError:
        return mini_yaml(text)


def _merge(a, b):
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def data_files(alias=None, feature_dir=None):
    """Urutan file data uji: project dulu, lalu overlay fitur (nilai fitur menang)."""
    out = [project_path('data_sets', alias)]
    if feature_dir:
        out.append(os.path.join(feature_dir, PATHS['feature']['data_sets']))
    return [f for f in out if f]


def load_sets(alias=None, feature_dir=None, env='staging'):
    """(sets, files): blok <env> dari sets.yaml project digabung overlay test-data/sets.yaml fitur."""
    sets, used = {}, []
    for f in data_files(alias, feature_dir):
        if not os.path.isfile(f):
            continue
        block = (_read_yaml(f) or {}).get(env) or {}
        if isinstance(block, dict):
            sets = _merge(sets, block); used.append(f)
    return sets, used
