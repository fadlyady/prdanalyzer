#!/usr/bin/env python3
"""Inventaris sumber (D-053) — cakupan dicek dari dokumen sumber, bukan hanya dari AC analisa.

  python3 scripts/qa_source_inventory.py scan <folder fitur> [--write]   # kandidat AC/contoh/skenario uji dari 00-source/*.md|txt
  python3 scripts/qa_source_inventory.py check <folder fitur>            # pemetaan ke AC (M1) dan TC (M2)

`scan --write` membuat draf <prefix>_<fitur>_01-source-inventory.md bila belum ada (kolom AC "(isi)"). Analis melengkapi,
menggabungkan duplikat, dan menambah butir yang tidak tertangkap pindaian (aturan dalam paragraf, rumus, tabel status).
`check` = error bila ada baris belum dipetakan, AC tidak ada, AC tanpa TC, atau skenario/contoh resmi tanpa TC sendiri.
Peringatan untuk kandidat pindaian yang belum diinventaris. Hanya membaca, kecuali `scan --write` pada file yang belum ada.
"""
import datetime, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402
import source_inventory as si  # noqa: E402
from tc_parser import parse as parse_tc  # noqa: E402


def analysis_ac_ids(fdir):
    ap = qa_paths.artifact(fdir, 'analysis')
    if not os.path.exists(ap):
        return set()
    return set(re.findall(r'(?m)^\|\s*(AC-[\w.]+)\s*\|', open(ap, encoding='utf-8').read()))


def run_check(fdir, verbose=True):
    ip = qa_paths.artifact(fdir, 'source_inventory')
    if not os.path.exists(ip):
        msg = f'{os.path.basename(ip)} belum ada — jalankan: qa_source_inventory.py scan <folder fitur> --write'
        if verbose:
            print('PERINGATAN  ' + msg)
        return [], [msg], 0
    rows = si.parse(open(ip, encoding='utf-8').read())
    errs, warns = si.check_analysis(rows, analysis_ac_ids(fdir))
    tp = qa_paths.artifact(fdir, 'testcases_md')
    if os.path.exists(tp):
        e2, w2 = si.check_testcases(rows, parse_tc(open(tp, encoding='utf-8').read()))
        errs += e2; warns += w2
    left = si.unreferenced(si.scan_dir(os.path.join(fdir, '00-source')), rows)
    if left:
        warns.append(f'{len(left)} kandidat pindaian belum dirujuk inventaris (cek: {", ".join(f"{f}:{n}" for f, n, _, _ in left[:8])}'
                     + (' …' if len(left) > 8 else '') + ')')
    if verbose:
        for e in errs:
            print('ERROR  ' + e)
        for w in warns[:40]:
            print('PERINGATAN  ' + w)
        print(f'Inventaris {os.path.basename(fdir)}: {len(rows)} butir — {len(errs)} error, {len(warns)} peringatan.')
    return errs, warns, len(rows)


def main(a):
    if len(a) < 2 or a[0] not in ('scan', 'check'):
        print(__doc__); return 1
    fdir = os.path.abspath(a[1])
    if a[0] == 'check':
        errs, _, _ = run_check(fdir)
        return 1 if errs else 0
    cands = si.scan_dir(os.path.join(fdir, '00-source'))
    by = {}
    for c in cands:
        by[c[2]] = by.get(c[2], 0) + 1
    print(f'{len(cands)} kandidat dari 00-source: ' + ', '.join(f'{k} {v}' for k, v in sorted(by.items())))
    ip = qa_paths.artifact(fdir, 'source_inventory')
    if '--write' in a:
        if os.path.exists(ip):
            print(f'{os.path.basename(ip)} sudah ada — tidak ditimpa. Bandingkan dengan: qa_source_inventory.py check'); return 0
        hdr = (f'# Inventaris sumber — {os.path.basename(fdir)}\n\n> Versi: 0.1 (draf pindaian) | Tanggal: {datetime.date.today()}\n\n'
               'Lengkapi kolom AC (M1) dan TC untuk jenis contoh/skenario-uji (M2). Tambahkan butir yang tidak tertangkap pindaian '
               '(aturan di paragraf, rumus, tabel status, catatan PM). Format: scripts/lib/source_inventory.py.')
        open(ip, 'w', encoding='utf-8').write(si.draft(cands, hdr))
        print('Draf ditulis:', os.path.relpath(ip))
    else:
        for f, n, k, t in cands[:60]:
            print(f'  {f}:{n} [{k}] {re.sub(chr(10), " ", t)[:110]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
