#!/usr/bin/env python3
"""tc_template — format Excel test case mengikuti template di repo (D-030). Tidak ada kolom yang ditulis di kode/prompt.

  python3 scripts/tc_template.py inspect <template.xlsx> [--out <map.yaml>]   # usulan mapping dari header & baris contoh
  python3 scripts/tc_template.py check [--template <nama>] [--feature <dir>]   # template & mapping sinkron? (exit 1 bila tidak)
  python3 scripts/tc_template.py describe [--template <nama>] [--json]        # field yang wajib diisi & domain nilai (dibaca skill)
  python3 scripts/tc_template.py export <02-testcases.md> [--out <xlsx>] [--results <tc_status.json>] [--project <kode>]
  python3 scripts/tc_template.py verify <02-testcases.md> [<xlsx>]            # Excel = Markdown 1-ke-1 + domain nilai

Template aktif: project.yaml › testcase_template, selain itu default di agents/shared/templates/testcase/registry.yaml.
Lokasi: agents/shared/templates/testcase/<nama>/{template.xlsx, template.map.yaml}.
Template diganti → `check` merah → `inspect` mengusulkan map → user mengonfirmasi map (sha template dicatat) → selesai, skill tidak berubah.
"""
import copy, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402
from tc_parser import parse  # noqa: E402
from exec_class import exec_class, wave_of  # noqa: E402
from exec_plan import WAVE_NAME  # noqa: E402

TPL_DIR = os.environ.get('QA_TEMPLATE_DIR') or os.path.join(ROOT, 'agents', 'shared', 'templates', 'testcase')  # override hanya untuk selftest
FIELDS = os.path.join(HERE, 'lib', 'tc_fields.yaml')


def _yaml():
    try:
        import yaml
        return yaml
    except ImportError:
        sys.exit('PyYAML belum terpasang: pip3 install -r requirements.txt')


def load_yaml(p):
    return _yaml().safe_load(open(p, encoding='utf-8')) or {}


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


# ---------------- resolusi template ----------------
def template_name(feature_dir=None, explicit=None):
    if explicit:
        return explicit
    if feature_dir:
        pd = os.path.dirname(os.path.dirname(os.path.abspath(feature_dir)))
        for f in qa_paths.PATHS['project_files']:
            pf = os.path.join(pd, f)
            if os.path.isfile(pf):
                m = re.search(r'^testcase_template:\s*["\']?([A-Za-z0-9_.-]+)', open(pf, encoding='utf-8').read(), re.M)
                if m:
                    return m.group(1)
    return load_yaml(os.path.join(TPL_DIR, 'registry.yaml')).get('default')


def load_template(name):
    d = os.path.join(TPL_DIR, name)
    m = load_yaml(os.path.join(d, 'template.map.yaml'))
    m['_dir'] = d; m['_xlsx'] = os.path.join(d, m.get('template_file', 'template.xlsx'))
    return m


def read_template_sheet(xlsx, sheet='first'):
    from openpyxl import load_workbook
    wb = load_workbook(xlsx)
    ws = wb.worksheets[0] if sheet in (None, 'first') else wb[sheet]
    return wb, ws


def headers_of(ws, row=1):
    return [c.value for c in ws[row] if c.value is not None]


# ---------------- nilai sel ----------------
def tc_value(tc, src, ctx):
    """Nilai mentah dari field kanonik (tc.<field>) atau konteks (project.code)."""
    if src == 'project.code':
        return ctx.get('project')
    if src == 'tc.id_module':
        parts = tc['id'].split('-'); return parts[1] if len(parts) > 1 else ''
    if src == 'tc.description':
        return tc.get('description') or tc.get('title')
    if src == 'tc.exec_class':
        return exec_class(tc, ctx.get('high_risk_acs', ()))
    if src == 'tc.automation.ready':
        return str(tc.get('automation', '')).strip().lower().startswith('ready')
    if src == 'tc.tags':
        raw = tc.get('tags', '')
        return [x.strip() for x in re.split(r'[,;]', raw) if x.strip()] if isinstance(raw, str) else list(raw or [])
    if src.startswith('plan.'):
        return plan_value(tc, src[5:], ctx)
    if src.startswith('tc.'):
        return tc.get(src[3:].replace('.', '_'))
    return None


PLAN_RX = re.compile(r'^\s*(W\d)\s*·\s*#\s*0*(\d+)\s*·\s*([^·]*?)\s*·\s*hari\s*(\d+)', re.I)


def plan_value(tc, key, ctx):
    """Nilai dari baris `Eksekusi` yang ditulis qa_exec_plan.py build (D-052): wave, order, day, est.
    Belum di-build -> wave dari aturan kelas (tanpa urutan/hari)."""
    m = PLAN_RX.match(str(tc.get('eksekusi') or ''))
    w = m.group(1).upper() if m else wave_of(tc, ctx.get('high_risk_acs', ()))
    if key == 'wave':
        return f'{w} - {WAVE_NAME.get(w, "")}'.rstrip(' -') if w else ''
    if not m:
        return ''
    return {'order': int(m.group(2)), 'est': m.group(3), 'day': int(m.group(4))}.get(key, '')


def render(col, tc, ctx):
    if 'value' in col:
        return col['value']
    src = col.get('from', '')
    if src == 'ai':
        v = tc.get(col.get('field', '')) or ''
    else:
        v = tc_value(tc, src, ctx)
    if col.get('map') is not None and v is not None and not isinstance(v, list):
        key = str(v)
        if src == 'tc.priority':
            m = re.match(r'\s*(P[1-4])', key.upper()); key = m.group(1) if m else key
        v = col['map'].get(key, col['map'].get(key.capitalize(), v))
    if col.get('add'):
        v = list(v or [])
        for a in col['add']:
            extra = wave_of(tc, ctx.get('high_risk_acs', ())) if a == 'wave' else exec_class(tc, ctx.get('high_risk_acs', ())) if a == 'exec_class' else a
            if extra and extra not in v:
                v.append(extra)
    fmt = col.get('format', 'text')
    if fmt == 'numbered':
        items = v if isinstance(v, list) else [v] if v else []
        return '\n'.join(f'{i}. {s}' for i, s in enumerate(items, 1))
    if fmt == 'json_array':
        return json.dumps(v if isinstance(v, list) else ([] if v in (None, '') else [v]), ensure_ascii=False, separators=(',', ':'))
    if fmt == 'bool':
        return bool(v)
    if v in (None, []):
        return col.get('default', '')
    return v


def rows_for(tcs, m, ctx):
    return [[render(c, t, ctx) for c in m['columns']] for t in tcs]


def extra_rows_for(tcs, m, ctx):
    """Kolom tambahan di kanan template (bukan bagian template upload; D-052), mis. prioritas rencana eksekusi."""
    return [[render(c, t, ctx) for c in (m.get('extra_columns') or [])] for t in tcs]


def domain_errors(m, rows):
    errs = []
    heads = [c['header'] for c in m['columns']]
    for h, allowed in (m.get('domains') or {}).items():
        if h not in heads:
            continue
        i = heads.index(h)
        for r in rows:
            if r[i] not in allowed:
                errs.append(f'{r[heads.index("unique_id")] if "unique_id" in heads else "?"}: kolom {h} bernilai "{r[i]}" di luar domain {allowed}')
    return errs


# ---------------- perintah ----------------
def cmd_inspect(a):
    xlsx = a[0]
    syn = load_yaml(FIELDS).get('fields', {})
    wb, ws = read_template_sheet(xlsx)
    heads = headers_of(ws)
    samples = [[c.value for c in r][:len(heads)] for r in ws.iter_rows(min_row=2) if any(c.value is not None for c in r)]
    cols, unmapped, domains = [], [], {}
    for i, h in enumerate(heads):
        key = re.sub(r'[^a-z0-9]+', '_', str(h).lower()).strip('_')
        src = next((f for f, names in syn.items() if key in [re.sub(r'[^a-z0-9]+', '_', n.lower()) for n in names]), None)
        vals = [s[i] for s in samples if i < len(s) and s[i] is not None]
        col = {'header': h}
        if src:
            col.update(src if isinstance(src, dict) else {'from': src})
        else:
            col.update({'from': 'ai', 'field': 'x_' + key, 'instruction': 'ISI: arti kolom ini (konfirmasi user)'}); unmapped.append(h)
        if vals and all(isinstance(v, bool) for v in vals):
            col['format'] = 'bool'
        elif vals and all(isinstance(v, str) and v.strip().startswith('[') for v in vals):
            col['format'] = 'json_array'
        elif vals and any(isinstance(v, str) and re.match(r'^1\.\s', v) for v in vals):
            col['format'] = 'numbered'
        uniq = sorted({v for v in vals if isinstance(v, str) and '\n' not in v and len(v) <= 30 and not v.startswith(('{', '['))})
        if 1 < len(uniq) <= 8 and len(uniq) < len(vals) + 1 and str(h).lower() in ('priority', 'type', 'status'):
            domains[h] = uniq
        cols.append(col)
    prop = {'template': os.path.basename(os.path.dirname(os.path.abspath(xlsx))), 'template_file': os.path.basename(xlsx),
            'template_sha256': sha(xlsx), 'sheet': 'first', 'header_row': 1, 'sample_rows': [2, 1 + len(samples)] if samples else [],
            'columns': cols, 'domains': domains, 'result_column': {'header': 'Status Hasil Uji'}}
    text = '# USULAN mapping (tc_template.py inspect) — periksa "from", "map", "domains", lalu konfirmasi.\n' + _yaml().safe_dump(prop, allow_unicode=True, sort_keys=False, width=140)
    if '--out' in a:
        open(a[a.index('--out') + 1], 'w', encoding='utf-8').write(text); print('Usulan ditulis ke', a[a.index('--out') + 1])
    else:
        print(text)
    if unmapped:
        print(f'PERHATIAN: {len(unmapped)} kolom belum dikenali → from: ai (isi instruction): {", ".join(map(str, unmapped))}', file=sys.stderr)
    return 0


def check(m):
    errs = []
    if not os.path.isfile(m['_xlsx']):
        return [f'file template tidak ada: {m["_xlsx"]}']
    if m.get('template_sha256') and m['template_sha256'] != sha(m['_xlsx']):
        errs.append('template.xlsx berubah sejak mapping dikonfirmasi (sha berbeda) — jalankan inspect lalu konfirmasi ulang mapping')
    wb, ws = read_template_sheet(m['_xlsx'], m.get('sheet'))
    heads = headers_of(ws, m.get('header_row', 1)); mh = [c['header'] for c in m['columns']]
    if heads != mh:
        add = [h for h in heads if h not in mh]; gone = [h for h in mh if h not in heads]
        errs.append(f'header template berbeda dari mapping — baru: {add or "-"}; hilang: {gone or "-"}' + ('' if add or gone else '; urutan berbeda'))
    for c in m['columns']:
        if c.get('from') == 'ai' and (not c.get('instruction') or c['instruction'].startswith('ISI:')):
            errs.append(f'kolom {c["header"]}: from ai tanpa instruction yang dikonfirmasi')
    return errs


def cmd_check(a):
    name = template_name(a[a.index('--feature') + 1] if '--feature' in a else None, a[a.index('--template') + 1] if '--template' in a else None)
    errs = check(load_template(name))
    print(f'TEMPLATE {name}: ' + ('OK — template & mapping sinkron' if not errs else 'TIDAK SINKRON\n  ' + '\n  '.join(errs)))
    return 1 if errs else 0


def cmd_describe(a):
    name = template_name(a[a.index('--feature') + 1] if '--feature' in a else None, a[a.index('--template') + 1] if '--template' in a else None)
    m = load_template(name)
    fields = []
    for c in m['columns']:
        src = c.get('from') or ('(konstan)' if 'value' in c else '')
        fields.append({'header': c['header'], 'source': src, 'format': c.get('format', 'text'), 'map': c.get('map'),
                       'instruction': c.get('instruction') if src == 'ai' else None, 'field': c.get('field')})
    out = {'template': name, 'domains': m.get('domains', {}), 'columns': fields,
           'tc_fields_needed': sorted({f['source'][3:] for f in fields if f['source'].startswith('tc.')} | {f['field'] for f in fields if f['source'] == 'ai'}),
           'result_column': (m.get('result_column') or {}).get('header'),
           'extra_columns': [{'header': c['header'], 'source': c.get('from')} for c in (m.get('extra_columns') or [])]}
    if '--json' in a:
        print(json.dumps(out, ensure_ascii=False, indent=2)); return 0
    print(f'Template aktif: {name}  (status hasil uji: kolom "{out["result_column"] or "-"}")')
    for x in out['extra_columns']:
        print(f'  + kolom tambahan (kanan, di luar template): {x["header"]} <- {x["source"]}')
    for f in fields:
        extra = f" map={f['map']}" if f['map'] else ''
        extra += f" — ISI field `{f['field']}`: {f['instruction']}" if f['source'] == 'ai' else ''
        print(f"  {f['header']:<16} <- {f['source']:<22} [{f['format']}]{extra}")
    for h, v in out['domains'].items():
        print(f'  domain {h}: {", ".join(map(str, v))}')
    print('Field TC kanonik yang dipakai: ' + ', '.join(out['tc_fields_needed']))
    return 0


def _ctx(md, a):
    project = a[a.index('--project') + 1] if '--project' in a else (os.environ.get('QA_ACTIVE_PROFILE') or qa_paths.active_alias() or 'PROJECT')
    return {'project': project, 'high_risk_acs': ()}


def _out_path(md, a):
    if '--out' in a:
        return a[a.index('--out') + 1]
    fd = os.path.dirname(os.path.abspath(md))
    return qa_paths.artifact(fd, 'testcases_xlsx') if qa_paths.feature_from_path(md) else os.path.splitext(md)[0] + '.xlsx'


def cmd_export(a):
    md = a[0]; fd = os.path.dirname(os.path.abspath(md))
    m = load_template(template_name(fd if qa_paths.feature_from_path(md) else None, a[a.index('--template') + 1] if '--template' in a else None))
    errs = check(m)
    if errs:
        print('TEMPLATE TIDAK SINKRON — ekspor dihentikan:\n  ' + '\n  '.join(errs)); return 1
    tcs = parse(open(md, encoding='utf-8').read())
    if not tcs:
        print('Tidak ada test case terbaca (cek heading "### <ID>: <judul>").'); return 1
    rows = rows_for(tcs, m, _ctx(md, a))
    derr = domain_errors(m, rows)
    if derr:
        print('NILAI DI LUAR DOMAIN TEMPLATE:\n  ' + '\n  '.join(derr[:30])); return 1
    rp = a[a.index('--results') + 1] if '--results' in a else os.path.join(fd, 'reports', 'tc_status.json')
    results = {k: v['label'] for k, v in json.load(open(rp, encoding='utf-8')).get('tc', {}).items()} if os.path.isfile(rp) else {}
    wb, ws = read_template_sheet(m['_xlsx'], m.get('sheet'))
    hr = m.get('header_row', 1); first = hr + 1
    style = {}
    for c in ws[first] if ws.max_row >= first else []:
        style[c.column] = {k: copy.copy(getattr(c, k)) for k in ('font', 'alignment', 'border', 'fill', 'number_format', 'protection')}
    if ws.max_row > hr:
        ws.delete_rows(first, ws.max_row - hr)
    rc = (m.get('result_column') or {}).get('header')
    ncol = len(m['columns'])
    extra = m.get('extra_columns') or []; xrows = extra_rows_for(tcs, m, _ctx(md, a))
    for j, h_txt in enumerate([c['header'] for c in extra] + ([rc] if rc else []), ncol + 1):
        h = ws.cell(row=hr, column=j, value=h_txt); src = ws.cell(row=hr, column=ncol)
        for k in ('font', 'alignment', 'border', 'fill'):
            setattr(h, k, copy.copy(getattr(src, k)))
        ws.column_dimensions[h.column_letter].width = 26 if h_txt == rc else 22
    if extra or rc:
        last = ws.cell(row=hr, column=ncol + len(extra) + (1 if rc else 0)).column_letter
        ws.auto_filter.ref = f'A{hr}:{last}{hr + max(len(tcs), 1)}'   # filter langsung dari header (D-052)
    for i, (t, r, xr) in enumerate(zip(tcs, rows, xrows), first):
        vals = r + xr + ([results.get(t['id'], 'Belum dijalankan')] if rc else [])
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=i, column=j, value=v)
            for k, sv in style.get(j if j <= ncol else ncol, {}).items():
                setattr(c, k, copy.copy(sv))
    out = _out_path(md, a)
    wb.save(out)
    filled = sum(1 for t in tcs if t['id'] in results)
    print(f'{len(tcs)} TC diekspor ke {os.path.relpath(out, qa_paths.DATA_ROOT) if out.startswith(qa_paths.DATA_ROOT) else out} '
          f'(template {m["template"]}' + (f', status hasil uji {filled}/{len(tcs)} TC' if rc else '') + ').')
    return 0


def verify(md, xlsx, a=()):
    fd = os.path.dirname(os.path.abspath(md))
    m = load_template(template_name(fd if qa_paths.feature_from_path(md) else None))
    tcs = parse(open(md, encoding='utf-8').read())
    rows = rows_for(tcs, m, _ctx(md, list(a)))
    from openpyxl import load_workbook
    ws = load_workbook(xlsx, data_only=True).worksheets[0]
    hr = m.get('header_row', 1); heads = [c['header'] for c in m['columns']]
    got = [c.value for c in ws[hr]][:len(heads)]
    errs = [] if got == heads else [f'header Excel {got} berbeda dari template {heads}']
    idc = heads.index('unique_id') if 'unique_id' in heads else 0
    xl = {}
    for r in ws.iter_rows(min_row=hr + 1, values_only=True):
        if r and r[idc]:
            xl[str(r[idc])] = list(r[:len(heads)])
    for t, r in zip(tcs, rows):
        x = xl.pop(t['id'], None)
        if x is None:
            errs.append(f'{t["id"]}: tidak ada di Excel'); continue
        for col, h, want, have in zip(m['columns'], heads, r, x):
            if col.get('from') == 'project.code':
                continue  # kode project boleh disesuaikan manual saat upload (K1)
            norm = lambda v: '' if v is None else v
            if norm(want) != norm(have):
                errs.append(f'{t["id"]}: kolom {h} berbeda')
    extra = m.get('extra_columns') or []
    if extra:
        xh = [c.value for c in ws[hr]][len(heads):len(heads) + len(extra)]
        if xh != [c['header'] for c in extra]:
            errs.append(f'header kolom tambahan {xh} berbeda dari mapping {[c["header"] for c in extra]}')
        full = {}
        for r in ws.iter_rows(min_row=hr + 1, values_only=True):
            if r and r[idc]:
                full[str(r[idc])] = list(r[len(heads):len(heads) + len(extra)])
        for t, want in zip(tcs, extra_rows_for(tcs, m, _ctx(md, list(a)))):
            have = full.get(t['id'])
            if have is not None and [('' if v is None else v) for v in have] != [('' if v is None else v) for v in want]:
                errs.append(f'{t["id"]}: kolom tambahan berbeda')
    errs += [f'{k}: hanya ada di Excel (orphan)' for k in xl]
    errs += domain_errors(m, [list(v) for v in [r for r in rows]])
    return errs


def cmd_verify(a):
    md = a[0]; xlsx = a[1] if len(a) > 1 and not a[1].startswith('--') else _out_path(md, a)
    errs = verify(md, xlsx, a)
    print('VERIFY OK: Excel identik dengan Markdown (mengikuti template).' if not errs else 'VERIFY GAGAL:\n  ' + '\n  '.join(errs[:50]))
    return 1 if errs else 0


def main(argv):
    if not argv or argv[0] not in ('inspect', 'check', 'describe', 'export', 'verify'):
        print(__doc__); return 1
    cmd, a = argv[0], argv[1:]
    if cmd in ('inspect', 'export', 'verify') and (not a or a[0].startswith('--')):
        print(__doc__); return 1
    return {'inspect': cmd_inspect, 'check': cmd_check, 'describe': cmd_describe, 'export': cmd_export, 'verify': cmd_verify}[cmd](a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
