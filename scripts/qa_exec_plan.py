#!/usr/bin/env python3
"""Rencana eksekusi per fitur (M3, standards/execution-plan.md): wave, urutan, estimasi, jadwal harian, status terakhir.

  python3 scripts/qa_exec_plan.py build <fitur|folder> [--layers ui,db,api,log] [--platform web,android] [--no-writeback] [--quiet]
  python3 scripts/qa_exec_plan.py check <fitur|folder> [--layers …] [--platform …]
  python3 scripts/qa_exec_plan.py calibrate <fitur|folder> [--apply]

build  -> <prefix>_<fitur>_03-execution-plan.md + .xlsx (Ringkasan, Urutan Eksekusi, Riwayat Hasil) dan baris
          "- **Eksekusi**: W1 · #012 · 6 mnt" di file test case (kecuali --no-writeback).
          Isian manual di lembar "Urutan Eksekusi" (Hasil, Kategori gagal, Durasi aktual, Catatan, Penguji, Tanggal) dipertahankan saat build ulang.
          Opsi --layers/--platform disimpan di reports/exec_plan_options.json dan dipakai lagi bila tidak diberikan.
check  -> validasi saja (exit 1 bila ada error). calibrate -> bandingkan Durasi aktual run manual dengan Est; --apply menulis
          koefisien baru ke project.yaml › estimation (min. 5 sampel).
Tanpa --layers: semua layer (ui, api, db, log). Layer di luar pilihan = NOT IN SCOPE untuk run itu (D-032).
"""
import json, os, re, statistics, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402
import exec_plan as XP  # noqa: E402
from tc_parser import parse  # noqa: E402

HEAD_RX = re.compile(r'^#{2,4}\s*([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*[-_]\d+[A-Za-z0-9_-]*)\s*[:\-–]')
FIELD_AFTER = re.compile(r'^\s*-\s*\*\*(Priority|Prioritas|Tags|Exec class|Integrasi|Mode|Setup group|Resources|Window)\*\*', re.I)
EKS_RX = re.compile(r'^\s*-\s*\*\*Eksekusi\*\*\s*:')
MANUAL_COLS = ('Hasil', 'Kategori gagal', 'Durasi aktual (mnt)', 'Catatan', 'Penguji', 'Tanggal')


def feature_dir(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg)
    fd = os.path.join(qa_paths.features_dir() or '', arg)
    if os.path.isdir(fd):
        return fd
    sys.exit(f'Folder fitur tidak ditemukan: {arg}')


def project_of(fdir):
    pdir = os.path.dirname(os.path.dirname(fdir))
    return pdir, XP.read_yaml(os.path.join(pdir, 'project.yaml')), XP.read_yaml(os.path.join(pdir, 'resources.yaml'))


def opt(a, name, default=None):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def options(fdir, a):
    f = os.path.join(fdir, 'reports', 'exec_plan_options.json')
    saved = XP._load(f, {}) or {}
    layers = opt(a, '--layers') or saved.get('layers') or ','.join(XP.LAYERS)
    plats = opt(a, '--platform') or saved.get('platform') or ''
    bad = [x for x in layers.split(',') if x.strip().lower() not in XP.LAYERS]
    if bad:
        sys.exit(f'--layers tidak dikenal: {bad} (pilihan: {", ".join(XP.LAYERS)})')
    return {'layers': layers, 'platform': plats}, f


def latest_results(fdir):
    """{(tc, platform, role): status terbaru} dan riwayat lengkap dari qa_feature_summary.run_results."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('qfs', os.path.join(HERE, 'qa_feature_summary.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    res, runs = m.run_results(fdir)
    latest, hist, cat = {}, [], {}
    for tid, items in res.items():
        for it in items:  # sudah urut terbaru dulu
            k = (tid, it['platform'], it['role'])
            if k not in latest:
                latest[k] = it.get('status') or ''; cat[k] = it.get('failure_category')
            hist.append(dict(it, id=tid))
    hist.sort(key=lambda x: (str(x.get('when')), x['id']), reverse=True)
    latest_results.categories = cat
    return latest, hist


def make_plan(fdir, a, quiet=False):
    pdir, project, resources = project_of(fdir)
    o, of = options(fdir, a)
    tcf = qa_paths.artifact(fdir, 'testcases_md')
    if not os.path.exists(tcf):
        sys.exit(f'File test case tidak ada: {tcf}')
    tcs = parse(open(tcf, encoding='utf-8').read())
    af = qa_paths.artifact(fdir, 'analysis')
    analysis = open(af, encoding='utf-8').read() if os.path.exists(af) else ''
    now = datetime.now()
    used = XP.usage_in_period(XP.read_ledger(fdir), resources.get('kinds') or {}, now)
    # keputusan user di runs/tc_skip.json (skip / blocked) -> TC tidak dijadwalkan (sama seperti qa_tc_status)
    try:
        _sk = json.load(open(os.path.join(fdir, 'runs', 'tc_skip.json'), encoding='utf-8'))
    except (OSError, ValueError):
        _sk = {}
    _excl = {**(_sk.get('skip') or {}), **(_sk.get('blocked') or {})}
    if _excl:
        tcs = [t for t in tcs if t['id'] not in _excl]
    plan = XP.build(tcs, project, resources, analysis, layers=[x.strip().lower() for x in o['layers'].split(',')],
                    platforms=[x.strip() for x in o['platform'].split(',') if x.strip()] or None, used_today=used,
                    auto_est=XP.auto_durations(fdir, qa_paths.data_path))
    depth_rules(plan, fdir, len(tcs))
    if _excl:
        plan.warnings.append(f"{len(_excl)} TC tidak dijadwalkan karena keputusan user (runs/tc_skip.json): {', '.join(sorted(_excl))}.")
    return plan, tcs, tcf, o, of, project


def depth_rules(plan, fdir, n):
    """Panduan kedalaman 00-scope.md (standards/analysis.md §5): peringatan saja."""
    sys.path.insert(0, HERE)
    from qa_analysis_check import depth_of
    d = depth_of(fdir)
    if d == 'lite':
        extra = sorted({r['wave'] for r in plan.rows} - {'W0', 'W1'})
        if extra:
            plan.warnings.append(f'Kedalaman Lite: rencana cukup W0+W1, tetapi ada {", ".join(extra)} — pertimbangkan memangkas suite.')
        if n > 15:
            plan.warnings.append(f'Kedalaman Lite: {n} TC (> 15 panduan).')
    elif d == 'full' and n > 80:
        plan.warnings.append(f'Kedalaman Full: {n} TC (> 80) — periksa redundansi.')


# ---------- keluaran ----------
def eks_text(rows):
    r = rows[0]
    more = f' (+{len(rows) - 1} sesi)' if len(rows) > 1 else ''
    return f"{r['wave']} · #{(r['order'] or 0):03d}{more} · {int(round(r['est'] + 0.49))} mnt · hari {r['day'] or '-'}"


def writeback(tcf, plan):
    per = {}
    for r in plan.rows:
        if r['order']:
            per.setdefault(r['id'], []).append(r)
    lines = open(tcf, encoding='utf-8').read().split('\n')
    out, i, changed = [], 0, 0
    while i < len(lines):
        m = HEAD_RX.match(lines[i])
        if not m:
            out.append(lines[i]); i += 1; continue
        j = i + 1
        while j < len(lines) and not lines[j].startswith('#'):
            j += 1
        block = [l for l in lines[i:j] if not EKS_RX.match(l)]
        if m.group(1) in per:
            new = f"- **Eksekusi**: {eks_text(per[m.group(1)])}"
            pos = max([k for k, l in enumerate(block) if FIELD_AFTER.match(l)] or [0])
            block.insert(pos + 1, new)
            old = [l for l in lines[i:j] if EKS_RX.match(l)]
            changed += 0 if old == [new] else 1
        out += block; i = j
    open(tcf, 'w', encoding='utf-8').write('\n'.join(out))
    return changed


def write_md(path, fname, plan, o, latest, project):
    stats = XP.wave_stats(plan, latest)
    total = sum(r['est'] for r in plan.rows)
    L = [f'# Rencana Eksekusi — {fname}', '',
         f"_Dibuat {datetime.now():%Y-%m-%d %H:%M} oleh `scripts/qa_exec_plan.py build`. Jangan diedit manual; ubah field TC lalu build ulang._", '',
         f"- **Layer dalam scope**: {o['layers']} (layer lain NOT IN SCOPE) · **Platform**: {o['platform'] or 'semua di TC'}",
         f"- **Baris eksekusi**: {len(plan.rows)} (TC × platform × role) dari {len({r['id'] for r in plan.rows})} TC",
         f"- **Estimasi manual**: {XP.fmt_min(total)} · **Hari kerja**: {len(plan.days)} (kapasitas {XP.coefficients(project)['day_minutes']} mnt/hari)",
         '- **Aturan gate**: satu TC smoke FAILED (product/environment) → hentikan run & laporkan blocker; BLOCKED karena data/akun tidak menghentikan run.', '',
         '## Ringkasan per wave', '', '| Wave | Isi | TC | Baris | Est | Status terakhir |', '| --- | --- | --- | --- | --- | --- |']
    for s in stats:
        L.append(f"| {s['wave']} | {s['name']} | {s['tcs']} | {s['rows']} | {XP.fmt_min(s['est'])} | "
                 + ' · '.join(f'{k} {v}' for k, v in sorted(s['status'].items())) + ' |')
    L += ['', '## Jadwal per hari', '', '| Hari | Wave | Sesi | Baris | Est | Kuota terpakai |', '| --- | --- | --- | --- | --- | --- |']
    for d in plan.days:
        rs = [r for r in plan.rows if r['day'] == d['day']]
        waves = sorted({r['wave'] for r in rs}); sess = sorted({r['session'] for r in rs})
        L.append(f"| {d['day']} | {', '.join(waves)} | {'<br>'.join(sess)} | {len(rs)} | {XP.fmt_min(d['minutes'])} | "
                 + (', '.join(f'{k}={XP.num(v)}' for k, v in sorted(d['usage'].items())) or '—') + ' |')
    L += ['', '## Urutan eksekusi', '', '| # | Wave | Hari | Sesi | TC | Prio | Kelas | Mode | Est | Catatan |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for r in plan.rows:
        note = '; '.join(x for x in [f"belum siap: {r['not_ready']}" if r['not_ready'] else '', f"window {r['window']}" if r['window'] else '',
                                    f"integrasi {r['integrasi']}" if r['integrasi'] != '—' else '', f"jeda {r['wait']:g} mnt" if r.get('wait') else ''] if x)
        L.append(f"| {r['order'] or '-'} | {r['wave']} | {r['day'] or '-'} | {r['session']} | {r['id']} | {r['priority']} | {r['class']} | "
                 f"{r['mode']} | {int(round(r['est'] + 0.49))} | {note or '—'} |")
    L += ['', '## Pergeseran', ''] + ([f'- {s}' for s in plan.shifts] or ['- Tidak ada.'])
    L += ['', '## Hasil check', ''] + [f'- **ERROR** {e}' for e in plan.errors] + [f'- Peringatan: {w}' for w in plan.warnings]
    if not plan.errors and not plan.warnings:
        L.append('- OK.')
    open(path, 'w', encoding='utf-8').write('\n'.join(L) + '\n')


def old_manual(xp):
    if not os.path.exists(xp):
        return {}
    from openpyxl import load_workbook
    try:
        ws = load_workbook(xp)['Urutan Eksekusi']
    except Exception:  # noqa: BLE001
        return {}
    rows = list(ws.iter_rows(values_only=True)); h = list(rows[0]) if rows else []
    if 'TC ID' not in h or 'Sesi' not in h:
        return {}
    out = {}
    for r in rows[1:]:
        d = dict(zip(h, r))
        vals = {c: d.get(c) for c in MANUAL_COLS if d.get(c) not in (None, '')}
        if vals:
            out[(d['TC ID'], d['Sesi'])] = vals
    return out


def write_xlsx(path, fname, plan, o, latest, hist, project):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    keep = old_manual(path)
    H = PatternFill('solid', fgColor='1F3864'); HF = Font(bold=True, color='FFFFFF'); B = Font(bold=True)
    thin = Side(style='thin', color='BFBFBF'); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
    WC = {'W0': 'FDE9D9', 'W1': 'FFF2CC', 'W2': 'E2EFDA', 'W3': 'DDEBF7', 'W4': 'EADCF8', 'W5': 'EDEDED'}
    SC = {'PASSED': 'C6EFCE', 'FAILED': 'FFC7CE', 'BLOCKED': 'FFEB9C', 'PARTIAL': 'FFEB9C'}

    def header(ws, cols, widths):
        ws.append(cols)
        for i, c in enumerate(ws[ws.max_row][:len(cols)], 1):
            c.fill, c.font, c.alignment, c.border = H, HF, Alignment(wrap_text=True, vertical='center'), BOX
            ws.column_dimensions[c.column_letter].width = widths[i - 1]

    wb = Workbook(); ws = wb.active; ws.title = 'Ringkasan'
    stats = XP.wave_stats(plan, latest)
    from verdict import compute_verdict, verdict_summary
    cat = getattr(latest_results, 'categories', {})
    res = [{'id': r['id'], 'priority': r['priority'], 'status': latest.get((r['id'], r['platform'], r['role'])) or 'BLOCKED',
            'failure_category': cat.get((r['id'], r['platform'], r['role']))}
           for r in plan.rows if latest.get((r['id'], r['platform'], r['role']))]
    v = verdict_summary(compute_verdict(res)) if res else 'Belum ada hasil run.'
    info = [('Fitur', fname), ('Dibuat', f'{datetime.now():%Y-%m-%d %H:%M}'), ('Layer dalam scope', o['layers']),
            ('Platform', o['platform'] or 'semua di TC'), ('Baris eksekusi', f"{len(plan.rows)} dari {len({r['id'] for r in plan.rows})} TC"),
            ('Estimasi manual', XP.fmt_min(sum(r['est'] for r in plan.rows))), ('Hari kerja', len(plan.days)),
            ('Verdict sementara', v), ('Aturan gate', 'Satu TC smoke FAILED (product/environment) → hentikan run & laporkan blocker.')]
    ws.append(['Rencana Eksekusi — ' + fname]); ws['A1'].font = Font(bold=True, size=14)
    for k, val in info:
        ws.append([k, val]); ws.cell(ws.max_row, 1).font = B
        ws.cell(ws.max_row, 2).alignment = Alignment(wrap_text=True, vertical='top')
    ws.append([])
    cols = ['Wave', 'Isi', 'TC', 'Baris', 'Est', 'PASSED', 'FAILED', 'BLOCKED', 'Lainnya', 'Belum dijalankan']
    header(ws, cols, [12, 60, 8, 8, 12, 10, 10, 10, 10, 16])
    for s in stats:
        st = s['status']; g = lambda k: sum(v2 for k2, v2 in st.items() if k2.upper().startswith(k))
        other = s['rows'] - g('PASSED') - g('FAILED') - g('BLOCKED') - st.get('Belum dijalankan', 0)
        ws.append([s['wave'], s['name'], s['tcs'], s['rows'], XP.fmt_min(s['est']), g('PASSED'), g('FAILED'), g('BLOCKED'), other,
                   st.get('Belum dijalankan', 0)])
        for c in ws[ws.max_row]:
            c.border = BOX
        ws.cell(ws.max_row, 1).fill = PatternFill('solid', fgColor=WC[s['wave']])
    act = [r for r in plan.rows if str(latest.get((r['id'], r['platform'], r['role'])) or '').upper().startswith(('FAILED', 'BLOCKED'))]
    ws.append([]); ws.append(['Perlu tindakan']); ws.cell(ws.max_row, 1).font = B
    for r in act[:40]:
        ws.append([r['id'], f"{latest[(r['id'], r['platform'], r['role'])]} · {r['session']} · {r['priority']}"])
    if not act:
        ws.append(['—', 'Tidak ada FAILED/BLOCKED pada hasil terakhir.'])
    ws.append([]); ws.append(['Jadwal per hari']); ws.cell(ws.max_row, 1).font = B
    header(ws, ['Hari', 'Wave & sesi', 'Baris', 'Est', 'Kuota terpakai'], [12, 60, 8, 12, 30])
    for d in plan.days:
        rs = [r for r in plan.rows if r['day'] == d['day']]
        ws.append([d['day'], ', '.join(sorted({r['wave'] for r in rs})) + ' — ' + '; '.join(sorted({r['session'] for r in rs})), len(rs),
                   XP.fmt_min(d['minutes']), ', '.join(f'{k}={XP.num(v2)}' for k, v2 in sorted(d['usage'].items())) or '—'])
        ws.cell(ws.max_row, 2).alignment = Alignment(wrap_text=True)
    if plan.errors or plan.warnings or plan.shifts:
        ws.append([]); ws.append(['Hasil check & pergeseran']); ws.cell(ws.max_row, 1).font = B
        for e in plan.errors:
            ws.append(['ERROR', e])
        for w in plan.warnings + plan.shifts:
            ws.append(['Catatan', w])
    ws.column_dimensions['B'].width = 60

    ws2 = wb.create_sheet('Urutan Eksekusi')
    cols = ['#', 'Wave', 'Hari', 'Sesi', 'Setup group', 'TC ID', 'Judul', 'Prioritas', 'Kelas', 'Mode', 'Integrasi', 'Resources',
            'Window', 'Depends on', 'Est (mnt)', 'Est otomatis (mnt)', 'Siap', 'Status terakhir'] + list(MANUAL_COLS)
    header(ws2, cols, [6, 7, 6, 30, 18, 24, 50, 9, 12, 8, 14, 22, 14, 20, 9, 11, 22, 22, 22, 14, 10, 40, 14, 12])
    for r in plan.rows:
        k = keep.get((r['id'], r['session']), {})
        ws2.append([r['order'], r['wave'], r['day'], r['session'], r['setup_group'], r['id'], r['title'], r['priority'], r['class'],
                    r['mode'], r['integrasi'], r['resources'] or '—', r['window'] or '—', ', '.join(r['depends']) or '—',
                    int(round(r['est'] + 0.49)), r['est_auto'], 'Ya' if not r['not_ready'] else r['not_ready'],
                    latest.get((r['id'], r['platform'], r['role'])) or 'Belum dijalankan'] + [k.get(c) for c in MANUAL_COLS])
        row = ws2[ws2.max_row]
        for c in row:
            c.border = BOX; c.alignment = Alignment(wrap_text=True, vertical='top')
        row[1].fill = PatternFill('solid', fgColor=WC[r['wave']])
        st = str(row[17].value).upper()
        for key, col in SC.items():
            if st.startswith(key):
                row[17].fill = PatternFill('solid', fgColor=col)
    n = ws2.max_row
    dv = DataValidation(type='list', formula1='"' + ','.join(XP.RESULT_CHOICES) + '"', allow_blank=True)
    dv2 = DataValidation(type='list', formula1='"' + ','.join(XP.FAIL_CATEGORIES) + '"', allow_blank=True)
    ws2.add_data_validation(dv); ws2.add_data_validation(dv2)
    if n > 1:
        dv.add(f'S2:S{n}'); dv2.add(f'T2:T{n}')
    ws2.freeze_panes = 'G2'; ws2.auto_filter.ref = f'A1:X{n}'

    ws3 = wb.create_sheet('Riwayat Hasil')
    header(ws3, ['Waktu', 'Run', 'Platform', 'Role', 'TC ID', 'Status', 'Kategori gagal', 'Direview', 'Catatan'],
           [20, 40, 9, 14, 24, 24, 14, 10, 60])
    for h in hist:
        ws3.append([str(h.get('when') or '')[:19].replace('T', ' '), h.get('run_id'), h.get('platform'), h.get('role'), h['id'],
                    h.get('status'), h.get('failure_category') or '', 'Ya' if h.get('reviewed') else 'Belum', h.get('notes') or ''])
    if not hist:
        ws3.append(['—', 'Belum ada run.'])
    ws3.freeze_panes = 'A2'
    wb.save(path)
    return len(keep)


# ---------- perintah ----------
def cmd_build(a, check_only=False):
    fdir = feature_dir(a[0]); fname = os.path.basename(fdir)
    plan, tcs, tcf, o, of, project = make_plan(fdir, a)
    quiet = '--quiet' in a
    if check_only:
        for e in plan.errors:
            print('ERROR  ' + e)
        for w in plan.warnings:
            print('PERINGATAN  ' + w)
        print(f"check {fname}: {len(plan.errors)} error, {len(plan.warnings)} peringatan, {len(plan.rows)} baris, {len(plan.days)} hari.")
        return 1 if plan.errors else 0
    if plan.errors:
        print('Rencana eksekusi TIDAK dibuat — perbaiki error berikut di file test case:')
        for e in plan.errors:
            print('  ERROR  ' + e)
        return 1
    os.makedirs(os.path.join(fdir, 'reports'), exist_ok=True)
    json.dump(o, open(of, 'w', encoding='utf-8'), indent=2)
    latest, hist = latest_results(fdir)
    md = qa_paths.artifact(fdir, 'exec_plan_md'); xp = qa_paths.artifact(fdir, 'exec_plan_xlsx')
    write_md(md, fname, plan, o, latest, project)
    kept = write_xlsx(xp, fname, plan, o, latest, hist, project)
    wb_n = 0 if '--no-writeback' in a else writeback(tcf, plan)
    if not quiet:
        print(f"Rencana eksekusi {fname}: {len(plan.rows)} baris, {len(plan.days)} hari, est {XP.fmt_min(sum(r['est'] for r in plan.rows))}.")
        for s in XP.wave_stats(plan, latest):
            print(f"  {s['wave']} {s['name']:<26} {s['tcs']:>3} TC  {XP.fmt_min(s['est'])}")
        print(f'  -> {os.path.relpath(md, qa_paths.DATA_ROOT)}\n  -> {os.path.relpath(xp, qa_paths.DATA_ROOT)}'
              + (f' (isian manual dipertahankan: {kept} baris)' if kept else ''))
        print('  Baris "Eksekusi" di test case: ' + ('tidak ditulis (--no-writeback)' if '--no-writeback' in a else f'{wb_n} TC diperbarui'))
        for w in plan.warnings:
            print('  PERINGATAN  ' + w)
    return 0


def cmd_calibrate(a):
    fdir = feature_dir(a[0])
    plan, tcs, tcf, o, of, project = make_plan(fdir, a)
    act = XP.manual_durations(fdir, qa_paths.data_path)
    est = {}
    for r in plan.rows:
        est.setdefault(r['id'], r['est'])
    ratios = [d / est[k] for k, ds in act.items() if k in est and est[k] > 0 for d in ds]
    if not ratios:
        print('Belum ada Durasi aktual dari run manual (isi kolom "Durasi aktual (mnt)" lalu qa_manual_results.py import).'); return 1
    k = statistics.median(ratios); coef = XP.coefficients(project)
    new = {c: (round(v * k * 4) / 4 if c != 'day_minutes' else v) for c, v in coef.items()}
    print(f'Kalibrasi dari {len(ratios)} sampel: durasi aktual / Est = median {k:.2f} (min {min(ratios):.2f}, maks {max(ratios):.2f}).')
    print('  koefisien sekarang: ' + ', '.join(f'{c}={v}' for c, v in coef.items()))
    print('  usulan            : ' + ', '.join(f'{c}={v}' for c, v in new.items()))
    if '--apply' not in a:
        print('Tambahkan --apply untuk menulis ke project.yaml › estimation (minimal 5 sampel).'); return 0
    if len(ratios) < 5:
        print('Sampel < 5 — tidak diterapkan.'); return 1
    pf = os.path.join(os.path.dirname(os.path.dirname(fdir)), 'project.yaml')
    s = open(pf, encoding='utf-8').read()
    line = 'estimation: { ' + ', '.join(f'{c}: {v:g}' for c, v in new.items()) + ' }   # qa_exec_plan calibrate ' + datetime.now().strftime('%Y-%m-%d')
    if re.search(r'(?m)^estimation:\s*\{.*\}.*$', s):
        s = re.sub(r'(?m)^estimation:\s*\{.*\}.*$', line, s)
    elif re.search(r'(?m)^estimation:', s):
        print('project.yaml › estimation berformat blok — ubah manual ke nilai usulan di atas.'); return 1
    else:
        s = s.rstrip('\n') + '\n' + line + '\n'
    open(pf, 'w', encoding='utf-8').write(s)
    print(f'Diterapkan ke {os.path.relpath(pf, qa_paths.DATA_ROOT)}. Jalankan build ulang.')
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ('build', 'check', 'calibrate'):
        print(__doc__); return 1
    cmd, a = argv[0], argv[1:]
    if cmd == 'calibrate':
        return cmd_calibrate(a)
    return cmd_build(a, check_only=(cmd == 'check'))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
