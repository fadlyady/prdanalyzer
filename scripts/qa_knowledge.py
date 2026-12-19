#!/usr/bin/env python3
"""Cakupan knowledge UI per surface (Gate 0 analisa otomatis, standards/analysis.md · skill prd-analyzer-business).

  python3 scripts/qa_knowledge.py coverage <folder fitur> [--max-age-days 30] [--json] [--strict]

Per surface di project.yaml › surfaces: run live-analyzer/probe terbaru (umur), tangkapan manual, ui-knowledge mobile,
registry selector; lalu rute yang disebut fitur (analisa/TC/scope) dibandingkan dengan rute yang sudah terekam.
Keluaran: OK / STALE / KOSONG per surface + rekomendasi apakah perlu inspeksi read-only. Hanya membaca.
--strict: exit 1 bila ada surface relevan yang perlu inspeksi.
"""
import glob, json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402

TS = re.compile(r'(\d{8})_(\d{6})')
IMG = ('.png', '.jpg', '.jpeg', '.webp')
ROUTE = re.compile(r'(?<![\w.:/=+])(/[a-z][a-z0-9\-]{1,30}(?:/[a-z0-9\-]{1,30}){0,3})(?![\w/+=])(?:\?[\w=&\-]+)?')


def read_yaml(p):
    if not os.path.exists(p):
        return {}
    import yaml
    return yaml.safe_load(open(p, encoding='utf-8')) or {}


def ts_of(name):
    m = TS.search(name)
    return datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S') if m else None


def runs_in(d):
    return sorted((ts_of(x), os.path.join(d, x)) for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)) and ts_of(x)) if os.path.isdir(d) else []


def routes_in(run_dir):
    out = set()
    lr = os.path.join(os.path.dirname(run_dir), 'latest_run.json')
    try:
        out |= set(json.load(open(lr, encoding='utf-8')).get('routes') or [])
    except Exception:  # noqa: BLE001
        pass
    for f in glob.glob(os.path.join(run_dir, '**', '*.*'), recursive=True):
        if f.endswith(('.md', '.json')) and os.path.getsize(f) < 2_000_000:
            out |= {m.split('?')[0] for m in ROUTE.findall(open(f, encoding='utf-8', errors='ignore').read())}
    return {r.split('?')[0].rstrip('/') or '/' for r in out}


def surface_info(pdir, name, spec, max_age, now):
    pf = spec.get('platform', 'web'); kdir = os.path.join(pdir, spec.get('knowledge') or f'knowledge/{pf}/{name}/')
    live_root = os.path.join(pdir, 'knowledge', 'mobile' if pf in ('android', 'ios') else 'web', 'live-analyzer')
    cand = []
    if os.path.isdir(live_root):
        for app in os.listdir(live_root):
            ad = os.path.join(live_root, app)
            meta = {}
            try:
                meta = json.load(open(os.path.join(ad, 'latest_run.json'), encoding='utf-8'))
            except Exception:  # noqa: BLE001
                pass
            if app in (name, spec.get('live_app')) or meta.get('surface') == name or (pf in ('android', 'ios') and os.path.isdir(ad)):
                cand += runs_in(ad)
    if pf in ('android', 'ios'):
        cand += runs_in(os.path.join(pdir, 'knowledge', 'mobile', 'probe-results'))
    cand.sort()
    last = cand[-1] if cand else None
    shots = [f for f in glob.glob(os.path.join(kdir, '**', '*'), recursive=True) if f.lower().endswith(IMG)]
    uik = glob.glob(os.path.join(pdir, 'knowledge', 'mobile', '*', 'ui-knowledge.md')) if pf in ('android', 'ios') else []
    sel = glob.glob(os.path.join(pdir, 'knowledge', 'mobile' if pf in ('android', 'ios') else 'web', 'selectors', 'pages', '*.json'))
    age = (now - last[0]).days if last else None
    status = 'KOSONG' if not last and not shots and not uik else ('MANUAL' if not last else ('STALE' if age > max_age else 'OK'))
    return {'surface': name, 'platform': pf, 'last_run': last[0].strftime('%Y-%m-%d %H:%M') if last else None,
            'age_days': age, 'run_dir': os.path.relpath(last[1], qa_paths.DATA_ROOT) if last else None,
            'routes': sorted(set().union(*[routes_in(d) for _, d in cand])) if cand else [], 'screenshots': len(shots), 'ui_knowledge': len(uik),
            'selector_pages': len(sel), 'status': status}


def feature_text(fdir):
    out = ''
    for key in ('scope', 'analysis', 'testcases_md'):
        p = qa_paths.artifact(fdir, key)
        if os.path.exists(p):
            out += open(p, encoding='utf-8', errors='ignore').read() + '\n'
    for f in glob.glob(os.path.join(fdir, '00-source', '*.md')):
        out += open(f, encoding='utf-8', errors='ignore').read() + '\n'
    return out


def coverage(fdir, max_age=30, now=None):
    now = now or datetime.now()
    pdir = os.path.dirname(os.path.dirname(os.path.abspath(fdir)))
    proj = read_yaml(os.path.join(pdir, 'project.yaml'))
    surfaces = proj.get('surfaces') or {}
    text = feature_text(fdir); low = text.lower()
    infos = [surface_info(pdir, n, s or {}, max_age, now) for n, s in surfaces.items()]
    named = [i for i in infos if i['surface'].lower() in low]
    scope_pf = set(re.findall(r'\b(web|android|ios)\b', low))
    relevant = named or [i for i in infos if i['platform'] in scope_pf] or infos
    cand = []
    for line in text.splitlines():  # hanya kalimat navigasi UI ("Buka halaman … (/route)"); baris teknis dilewati
        if re.search(r'\[API|\[Service|\[DB|\[LOG|endpoint|\b(GET|POST|PUT|PATCH|DELETE)\b|TRD|request|lock', line, re.I):
            continue
        if re.search(r'\b(buka|halaman|menu)\b|UI-LIVE', line, re.I):
            cand += re.findall(r'`(/[^`\s]+)`', line) + re.findall(r'\((/[a-z][^)\s]*)\)', line)
    want = set()
    for c in cand:  # hanya rute yang ditulis eksplisit (backtick / kurung), bukan endpoint API
        r = c.split('?')[0].rstrip('/')
        if ROUTE.fullmatch(r) and not re.search(r'/(v\d+|api|internal)(/|$)', r):
            want.add(r)
    recs = []
    for i in relevant:
        i['relevant'] = True
        known = set(i['routes'])
        i['missing_routes'] = sorted(r for r in want if r not in known)[:20] if i['platform'] == 'web' and known else []
        if i['status'] == 'KOSONG':
            recs.append(f"{i['surface']}: belum ada knowledge — perlu inspeksi read-only.")
        elif i['status'] == 'MANUAL':
            recs.append(f"{i['surface']}: hanya tangkapan manual ({i['screenshots']}), belum ada run live — inspeksi read-only disarankan bila UI sudah di staging.")
        elif i['status'] == 'STALE':
            recs.append(f"{i['surface']}: run terakhir {i['last_run'] or '-'} ({i['age_days']} hari) > {max_age} hari — pertimbangkan inspeksi ulang.")
        elif i['missing_routes']:
            recs.append(f"{i['surface']}: rute disebut fitur tetapi belum terekam: {', '.join(i['missing_routes'][:6])}.")
    mapped = {s.get('live_app') for s in surfaces.values() if isinstance(s, dict)} | set(surfaces)
    web_live = os.path.join(pdir, 'knowledge', 'web', 'live-analyzer')
    unmapped = []
    if os.path.isdir(web_live):
        for app in sorted(os.listdir(web_live)):
            meta = {}
            try:
                meta = json.load(open(os.path.join(web_live, app, 'latest_run.json'), encoding='utf-8'))
            except Exception:  # noqa: BLE001
                pass
            r = runs_in(os.path.join(web_live, app))
            if app not in mapped and meta.get('surface') not in surfaces and r:
                unmapped.append(f"{app} ({r[-1][0]:%Y-%m-%d})")
    if unmapped:
        recs.append('Run live web tidak terpetakan ke surface: ' + ', '.join(unmapped)
                    + ' — tambahkan `live_app: <folder>` pada surface di project.yaml.')
    return {'feature': os.path.basename(os.path.abspath(fdir)), 'max_age_days': max_age, 'surfaces': infos,
            'needs_inspection': bool(recs), 'recommendations': recs}


def main(a):
    if len(a) < 2 or a[0] != 'coverage':
        print(__doc__); return 1
    fdir = os.path.abspath(a[1]); max_age = int(a[a.index('--max-age-days') + 1]) if '--max-age-days' in a else 30
    res = coverage(fdir, max_age)
    if '--json' in a:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Cakupan knowledge — {res['feature']} (batas umur {max_age} hari)")
        for i in res['surfaces']:
            mark = '*' if i.get('relevant') else ' '
            print(f"{mark} {i['surface']:<22} {i['platform']:<8} {i['status']:<7} run {i['last_run'] or '-':<17} "
                  f"screenshot {i['screenshots']:<3} ui-knowledge {i['ui_knowledge']} selector {i['selector_pages']}")
        print('  (* = relevan untuk fitur ini)')
        if res['recommendations']:
            print('Perlu tindakan:'); [print('  - ' + r) for r in res['recommendations']]
        else:
            print('Knowledge cukup — analisa bisa berbasis dokumen + knowledge yang ada; tidak perlu membuka browser.')
    return 1 if '--strict' in a and res['needs_inspection'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
