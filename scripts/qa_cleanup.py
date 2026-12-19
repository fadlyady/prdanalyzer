#!/usr/bin/env python3
"""Retensi evidence run (keputusan user 2026-12-01: simpan run 2 minggu terakhir).

  python3 scripts/qa_cleanup.py                 # dry-run: tampilkan yang akan dihapus (default 14 hari)
  python3 scripts/qa_cleanup.py --apply         # hapus
  python3 scripts/qa_cleanup.py --days 21 --apply

Yang dihapus:
  - folder run/probe yang umurnya > N hari (umur dari timestamp di nama folder YYYYMMDD_HHMMSS / epoch ms, atau mtime)
  - folder run *INCOMPLETE* dan folder _to_delete/ (berapa pun umurnya)
  - file laporan lepas di _unassigned-runs/ yang umurnya > N hari
Lokasi (scripts/lib/qa-paths.json): runner-skill/*/_unassigned-runs, projects/*/features/*/runs, projects/*/knowledge/mobile/probe-results.
Yang TIDAK disentuh: reports/ fitur, 01-analysis/02-testcases, plan, knowledge/selector, builds/, .backup/.
Entri runs/index.json yang foldernya dihapus diberi penanda "retention_deleted" (riwayat tetap tercatat).
"""
import argparse, glob, json, os, re, shutil, sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402

TS_RX = re.compile(r'(\d{8})_(\d{6})'); MS_RX = re.compile(r'(?<!\d)(1[6-9]\d{11})(?!\d)')


def age_of(p):
    n = os.path.basename(p)
    m = TS_RX.search(n)
    if m:
        try: return datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')
        except ValueError: pass
    m = MS_RX.search(n)
    if m: return datetime.fromtimestamp(int(m.group(1)) / 1000)
    return datetime.fromtimestamp(os.path.getmtime(p))


def size_of(p):
    if os.path.isfile(p): return os.path.getsize(p)
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(p) for f in fs if not os.path.islink(os.path.join(d, f)))


def candidates(days):
    cut = datetime.now() - timedelta(days=days)
    roots = [qa_paths.unassigned_runs('web'), qa_paths.unassigned_runs('android')]
    roots += glob.glob(os.path.join(qa_paths.projects_root(), '*', qa_paths.PATHS['features'], '*', 'runs'))
    roots += glob.glob(os.path.join(qa_paths.projects_root(), '*', qa_paths.PATHS['project']['mobile_probes']))
    out = []
    for r in roots:
        if not os.path.isdir(r): continue
        for n in sorted(os.listdir(r)):
            p = os.path.join(r, n)
            if n.startswith('.') or n == 'index.json': continue
            if n == '_to_delete': out.append((p, 'folder _to_delete')); continue
            if not (n.startswith(('run_', 'probe_', 'Report_')) or os.path.isfile(p)): continue
            if 'INCOMPLETE' in n: out.append((p, 'run INCOMPLETE')); continue
            a = age_of(p)
            if a < cut: out.append((p, f'umur {(datetime.now() - a).days} hari'))
    return out


def mark_index(deleted):
    dset = {os.path.relpath(p, ROOT) for p in deleted}; n = 0
    for idx in glob.glob(os.path.join(qa_paths.projects_root(), '*', qa_paths.PATHS['features'], '*', 'runs', 'index.json')):
        d = json.load(open(idx, encoding='utf-8')); ch = False
        for e in d.get('runs', []):
            if e.get('path') in dset and not e.get('retention_deleted'):
                e['retention_deleted'] = datetime.now().strftime('%Y-%m-%d'); ch = True; n += 1
        if ch: json.dump(d, open(idx, 'w', encoding='utf-8'), indent=2)
    return n


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--days', type=int, default=14); ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    c = candidates(a.days); total = 0
    for p, why in c:
        s = size_of(p); total += s
        print(f'{"HAPUS" if a.apply else "akan dihapus"}  {s / 1e6:8.1f} MB  {os.path.relpath(p, ROOT)}  ({why})')
    print(f'\n{len(c)} item, {total / 1e6:.1f} MB — retensi {a.days} hari' + ('' if a.apply else ' (dry-run; tambahkan --apply untuk menghapus)'))
    if a.apply and c:
        for p, _ in c:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        print(f'runs/index.json: {mark_index([p for p, _ in c])} entri diberi penanda retention_deleted')


if __name__ == '__main__':
    main()
