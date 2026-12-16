#!/usr/bin/env python3
"""Pembungkus kompatibel: ekspor 02-testcases.md -> Excel MENGIKUTI TEMPLATE di repo (D-030). Format 15+6 kolom lama dihapus.

  python3 scripts/tc_export_xlsx.py <02-testcases.md> [--out file.xlsx] [--project <kode>] [--results <tc_status.json>]
  python3 scripts/tc_export_xlsx.py <02-testcases.md> --verify [--out file.xlsx]
Sama dengan `python3 scripts/tc_template.py export|verify` (lihat skrip itu & agents/shared/templates/testcase/).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tc_template  # noqa: E402

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0].startswith('--'):
        print(__doc__); sys.exit(1)
    if '--verify' in a:
        a = [x for x in a if x != '--verify']
        if '--out' in a:
            i = a.index('--out'); a = [a[0], a[i + 1]] + a[1:i] + a[i + 2:]
        sys.exit(tc_template.cmd_verify(a))
    sys.exit(tc_template.cmd_export(a))
