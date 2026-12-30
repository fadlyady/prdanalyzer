#!/usr/bin/env python3
"""Impor hasil uji MANUAL dari lembar "Urutan Eksekusi" (03-execution-plan.xlsx) menjadi run standar.

  python3 scripts/qa_manual_results.py import <03-execution-plan.xlsx> [--dry-run] [--refresh]

- Baris dengan kolom "Hasil" terisi diimpor; satu run per sesi platform × role (1 run = 1 role):
  runs/run_<fitur>_manual_<ts>_<platform>-<role>/ berisi report_data.json, run_results.json, run_meta.json, lalu didaftarkan
  di runs/index.json -> qa_feature_summary, qa_tc_status, verdict, dan Riwayat Hasil memperlakukannya sama dengan run otomatis.
- Baris yang sudah pernah diimpor (TC, sesi, hasil, tanggal, durasi sama) dilewati (runs/manual_imports.json).
- FAILED tanpa "Kategori gagal" tetap diimpor (verdict menganggapnya product sampai direview) dan diberi peringatan.
- --refresh menjalankan qa_feature_summary.py lalu qa_tc_status.py (status per TC di file test case & rencana eksekusi).
"""
import hashlib, json, os, re, subprocess, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import exec_plan as XP  # noqa: E402
import qa_paths  # noqa: E402
from verdict import compute_verdict, verdict_summary  # noqa: E402


def norm_result(v):
    s = re.sub(r'\s+', ' ', str(v or '').strip()).upper()
    for c in XP.RESULT_CHOICES:
        if s == c.upper() or s == c.upper().replace(' (', ' ').rstrip(')'):
            return c
    for c in ('PASSED', 'FAILED', 'BLOCKED', 'PARTIAL', 'SKIP'):
        if s.startswith(c):
            return 'PASSED (LOW CONFIDENCE)' if c == 'PASSED' and 'LOW' in s else c
    return None


def main(a):
    if len(a) < 2 or a[0] != 'import':
        print(__doc__); return 1
    xp = os.path.abspath(a[1]); fdir = os.path.dirname(xp); fname = os.path.basename(fdir)
    from openpyxl import load_workbook
    try:
        ws = load_workbook(xp, data_only=True)['Urutan Eksekusi']
    except KeyError:
        print('Sheet "Urutan Eksekusi" tidak ada — gunakan file dari qa_exec_plan.py build.'); return 1
    rows = list(ws.iter_rows(values_only=True)); h = [str(x or '') for x in rows[0]]
    for need in ('TC ID', 'Sesi', 'Hasil'):
        if need not in h:
            print(f'Kolom "{need}" tidak ada di lembar.'); return 1
    imp_f = os.path.join(fdir, 'runs', 'manual_imports.json')
    done = set((XP._load(imp_f, {}) or {}).get('keys', []))
    groups, warns, errs, skipped = {}, [], [], 0
    for i, r in enumerate(rows[1:], 2):
        d = dict(zip(h, r))
        if d.get('Hasil') in (None, ''):
            continue
        res = norm_result(d['Hasil'])
        if not res:
            errs.append(f"baris {i} {d.get('TC ID')}: Hasil \"{d['Hasil']}\" tidak dikenal (pilihan: {', '.join(XP.RESULT_CHOICES)})"); continue
        dur = d.get('Durasi aktual (mnt)')
        try:
            dur = float(dur) if dur not in (None, '') else None
        except ValueError:
            warns.append(f"baris {i} {d['TC ID']}: Durasi aktual \"{dur}\" bukan angka — diabaikan"); dur = None
        tgl = d.get('Tanggal')
        tgl = tgl.strftime('%Y-%m-%d') if hasattr(tgl, 'strftime') else (str(tgl).strip() if tgl else datetime.now().strftime('%Y-%m-%d'))
        key = hashlib.sha256('|'.join(str(x) for x in (d['TC ID'], d['Sesi'], res, tgl, dur)).encode()).hexdigest()[:16]
        if key in done:
            skipped += 1; continue
        cat = str(d.get('Kategori gagal') or '').strip().lower() or None
        if res == 'FAILED' and not cat:
            warns.append(f"{d['TC ID']}: FAILED tanpa Kategori gagal — dianggap product sampai direview")
        sess = [x.strip() for x in str(d['Sesi']).split('·')]
        pf, role = (sess + ['web', '-'])[:2]
        groups.setdefault((pf, role), []).append({'id': d['TC ID'], 'title': d.get('Judul') or '', 'priority': d.get('Prioritas') or '',
                                                  'status': res, 'failure_category': cat if res == 'FAILED' else None,
                                                  'notes': str(d.get('Catatan') or ''), 'tester': str(d.get('Penguji') or ''),
                                                  'date': tgl, 'duration_min': dur, 'account': sess[2] if len(sess) > 2 else '', '_key': key})
    for e in errs:
        print('ERROR  ' + e)
    for w in warns:
        print('PERINGATAN  ' + w)
    if errs:
        print('Tidak ada yang diimpor — perbaiki kolom Hasil.'); return 1
    if not groups:
        print(f'Tidak ada hasil baru untuk diimpor ({skipped} baris sudah diimpor sebelumnya).'); return 0
    ts = datetime.now().strftime('%Y%m%d_%H%M%S'); now = datetime.now().isoformat(timespec='seconds')
    tcf = qa_paths.artifact(fdir, 'testcases_md')
    rel = lambda p: os.path.relpath(p, qa_paths.DATA_ROOT)
    created = []
    for (pf, role), items in sorted(groups.items()):
        rid = f'run_{fname}_manual_{ts}_{pf}-{re.sub(r"[^a-z0-9_]+", "", role.lower())}'
        rd = os.path.join(fdir, 'runs', rid)
        testers = sorted({x['tester'] for x in items if x['tester']}) or ['QA (manual)']
        v = compute_verdict([{'id': x['id'], 'priority': x['priority'], 'status': x['status'], 'failure_category': x['failure_category']} for x in items])
        if '--dry-run' in a:
            created.append((rid, len(items), verdict_summary(v))); continue
        os.makedirs(rd, exist_ok=True)
        clean = [{k: val for k, val in x.items() if k != '_key'} for x in items]
        json.dump({'executor': 'manual', 'source': rel(xp), 'testcases': [dict(x, role=role, recorded_at=now) for x in clean]},
                  open(os.path.join(rd, 'run_results.json'), 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        json.dump({'executor': 'manual', 'feature': fname, 'platform': pf, 'role': role, 'testers': testers, 'started_at': now,
                   'finished_at': now, 'source': rel(xp), 'dates': sorted({x['date'] for x in items})},
                  open(os.path.join(rd, 'run_meta.json'), 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        json.dump({'feature_name': fname, 'environment': f'staging (manual, {pf})', 'base_url': '-', 'timestamp': now.replace('T', ' '),
                   'testcase_file': rel(tcf), 'evidence_dir': rel(rd), 'qa_lead': ', '.join(testers), 'executor': 'manual',
                   'summary': v['counts'], 'release_recommendation': v['verdict'], 'verdict': v, 'review_status': 'DRAFT',
                   'recommendation_reason': verdict_summary(v), 'run_role': role, 'run_validity': 'VALID',
                   'scope_statement': f'Eksekusi manual {pf} role {role}: {len(items)} TC dari lembar Urutan Eksekusi. Bukti sesuai catatan penguji.',
                   'roles': {role: [{'id': x['id'], 'title': x['title'], 'priority': x['priority'], 'status': x['status'],
                                     'failure_category': x['failure_category'], 'notes': x['notes']} for x in items]},
                   'exploratory_scenarios': [], 'evidence_files': []},
                  open(os.path.join(rd, 'report_data.json'), 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        idx_f = os.path.join(fdir, 'runs', 'index.json')
        idx = XP._load(idx_f, {}) or {'feature': fname, 'runs': []}
        idx.setdefault('runs', []).append({'run_id': rid, 'path': rel(rd), 'executor': 'manual', 'role': role,
                                           'type': 'mobile' if pf in ('android', 'ios') else 'web', 'started_at': now,
                                           'finished_at': now, 'registered_at': now, 'status': 'finished'})
        json.dump(idx, open(idx_f, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        done |= {x['_key'] for x in items}
        created.append((rid, len(items), verdict_summary(v)))
    if '--dry-run' not in a:
        json.dump({'keys': sorted(done)}, open(imp_f, 'w', encoding='utf-8'), indent=2)
    print(('[DRY-RUN] ' if '--dry-run' in a else '') + f'{sum(c[1] for c in created)} hasil manual -> {len(created)} run'
          + (f' ({skipped} baris dilewati, sudah diimpor)' if skipped else ''))
    for rid, n, vs in created:
        print(f'  {rid}: {n} TC — {vs}')
    if '--refresh' in a and '--dry-run' not in a:
        pfs = sorted({'android' if pf in ('android', 'ios') else 'web' for pf, _ in groups})
        for cmd in [['qa_feature_summary.py', fdir]] + [['qa_tc_status.py', fdir, '--platform', p] for p in pfs]:
            r = subprocess.run([sys.executable, os.path.join(HERE, cmd[0])] + cmd[1:], capture_output=True, text=True)
            print((r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr).strip() else f'{cmd[0]} selesai')
    elif '--dry-run' not in a:
        print(f'Lanjut: python3 scripts/qa_feature_summary.py {rel(fdir)} && python3 scripts/qa_tc_status.py {rel(fdir)} --platform web|android')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
