#!/usr/bin/env python3
"""Tulis status HASIL UJI terbaru ke dokumen test case (Markdown + Excel). Laporan lain (qa_feature_summary, run report) tetap dibuat seperti biasa.

  python3 scripts/qa_tc_status.py <projects/<slug>/features/<fitur>> --platform web|android [--summary <feature_summary_*.json>]

Alur: jalankan dulu `qa_feature_summary.py <fitur>` (membuat reports/feature_summary_<ts>.json), lalu skrip ini:
  1. Ambil ringkasan terbaru (atau --summary). Status per TC dihitung HANYA dari hasil platform suite ini (--platform):
     suite web tidak ikut BLOCKED karena bagian android-nya dijalankan di suite mobile, dan sebaliknya.
     Beberapa role: hasil terburuk (FAILED > BLOCKED > PARTIAL > SKIP > PASSED LOW CONFIDENCE > PASSED). Belum ada run -> "Belum dijalankan".
  2. Tulis reports/tc_status.json (dibaca tc_template.py export untuk kolom "Status Hasil Uji").
  3. Perbarui bagian otomatis "## Status Hasil Uji" di 02-testcases.md (di antara penanda STATUS-HASIL, sebelum modul pertama).
     Blok TC tidak diubah -> kontrak TC, parser, dan baseline skenario tetap; penanda ini dikecualikan dari baseline.
  4. Ekspor ulang 02-testcases.xlsx (kolom "Status Hasil Uji" terisi, mengikuti template) dan --verify.
  5. Bila rencana eksekusi (03-execution-plan.xlsx) sudah ada: build ulang tanpa writeback -> status terakhir & Riwayat Hasil (D-038).
TC yang sengaja dilewati: <fitur>/runs/tc_skip.json {"skip": {ID: alasan}} -> bila belum ada hasil run, status "SKIP — <alasan>".
TC yang diblokir keputusan user: {"blocked": {ID: alasan}} di file yang sama -> bila belum ada hasil run, status "BLOCKED — <alasan>".
Kolom/bagian "Status" = hasil uji. Field "Status" di blok TC (Draft/Ready) = status desain, tidak disentuh.
"""
import glob, json, os, re, subprocess, sys
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RANK = {'FAILED': 6, 'BLOCKED': 5, 'PARTIAL': 4, 'SKIP': 3, 'PASSED_LOW': 2, 'PASSED': 1}
LABEL = {'PASSED': 'PASSED', 'PASSED_LOW': 'PASSED (LOW CONFIDENCE)', 'PARTIAL': 'PARTIAL TEST WITH REASON', 'SKIP': 'SKIP WITH REASON', 'FAILED': 'FAILED', 'BLOCKED': 'BLOCKED'}
START, END = '<!-- STATUS-HASIL:START (otomatis, qa_tc_status.py — jangan diedit manual) -->', '<!-- STATUS-HASIL:END -->'


def norm(s):
    s = (s or '').upper()
    if s.startswith('PASSED') and 'LOW' in s: return 'PASSED_LOW'
    for k in ('FAILED', 'BLOCKED', 'PARTIAL', 'SKIP', 'PASSED'):
        if s.startswith(k): return k
    return 'BLOCKED'


def compute(summary, platform, skip=None, blocked=None):
    skip = skip or {}; blocked = blocked or {}
    out = {}
    for r in summary.get('testcases', []):
        det = [d for d in r.get('detail', []) if d.get('platform') == platform]
        ran = [d for d in det if d.get('run_id')]
        if not det:
            continue                                  # TC bukan untuk platform ini
        if not ran and r['id'] in skip:
            out[r['id']] = {'label': 'SKIP', 'runs': [], 'note': skip[r['id']]}
            continue
        if not ran and r['id'] in blocked:
            out[r['id']] = {'label': 'BLOCKED', 'runs': [], 'note': blocked[r['id']]}
            continue
        if not ran:
            reason = '; '.join(sorted({d.get('reason', '') for d in det if d.get('reason')}))
            out[r['id']] = {'label': 'Belum dijalankan', 'runs': [], 'note': reason}
            continue
        worst = max((norm(d['status']) for d in ran), key=lambda x: RANK[x])
        if len(ran) < len(det):                       # sebagian role belum dijalankan -> belum lengkap
            worst = max(worst, 'BLOCKED', key=lambda x: RANK[x]) if worst != 'FAILED' else worst
        out[r['id']] = {'label': LABEL[worst], 'runs': sorted({d['run_id'] for d in ran}),
                        'note': '; '.join(f"{d['role']}: {d['status']}" + (f" [{d['run_id']}]" if d.get('run_id') else ' (belum dijalankan)') for d in det)}
    return out


def md_section(st, summary_path, when):
    c = {}
    for v in st.values(): c[v['label']] = c.get(v['label'], 0) + 1
    lines = [START, '## Status Hasil Uji', '',
             f'_Diperbarui {when} dari `{os.path.relpath(summary_path, ROOT)}`. Kolom Status = hasil uji terbaru per TC (platform suite ini); field Status di blok TC = status desain (Draft/Ready)._', '',
             'Rekap: ' + (' · '.join(f'{k} {v}' for k, v in sorted(c.items())) or '-'), '',
             '| TC | Status | Per role (run) |', '| --- | --- | --- |']
    lines += [f"| {k} | {v['label']} | {v['note'] or '-'} |" for k, v in st.items()]
    return '\n'.join(lines + ['', END])


def main(a):
    if not a or a[0].startswith('--') or '--platform' not in a:
        print(__doc__); return 1
    fdir = os.path.abspath(a[0]); platform = a[a.index('--platform') + 1]
    if platform not in ('web', 'android'):
        print('--platform harus web atau android'); return 1
    sp = a[a.index('--summary') + 1] if '--summary' in a else None
    if not sp:
        cands = sorted(glob.glob(os.path.join(fdir, 'reports', '*feature_summary_*.json')), key=lambda c: re.search(r'feature_summary_(\d{8}_\d{6})', c).group(1) if re.search(r'feature_summary_(\d{8}_\d{6})', c) else '')
        cands = [c for c in cands if not c.endswith('_report_data.json')]
        if not cands:
            print('Belum ada reports/feature_summary_*.json — jalankan dulu: python3 scripts/qa_feature_summary.py ' + os.path.relpath(fdir, ROOT)); return 1
        sp = cands[-1]
    summary = json.load(open(sp, encoding='utf-8'))
    skf = os.path.join(fdir, 'runs', 'tc_skip.json')
    skd = json.load(open(skf, encoding='utf-8')) if os.path.exists(skf) else {}
    skip, blocked = skd.get('skip', {}), skd.get('blocked', {})
    st = compute(summary, platform, skip, blocked)
    when = datetime.now().strftime('%Y-%m-%d %H:%M')
    os.makedirs(os.path.join(fdir, 'reports'), exist_ok=True)
    jp = os.path.join(fdir, 'reports', 'tc_status.json')
    json.dump({'feature': os.path.basename(fdir), 'platform': platform, 'updated_at': when, 'source': os.path.relpath(sp, ROOT), 'tc': st},
              open(jp, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    sys.path.insert(0, os.path.join(HERE, 'lib')); import qa_paths  # noqa: E402
    tcf = qa_paths.artifact(fdir, 'testcases_md'); s = open(tcf, encoding='utf-8').read()
    sec = md_section(st, sp, when)
    if START.split(' (')[0] in s:
        s = re.sub(re.escape(START.split(' (')[0]) + r'.*?' + re.escape(END), lambda _: sec, s, count=1, flags=re.S)
    else:
        m = re.search(r'(?m)^## Modul', s) or re.search(r'(?m)^### ', s)
        s = s[:m.start()] + sec + '\n\n' + s[m.start():] if m else s.rstrip('\n') + '\n\n' + sec + '\n'
    open(tcf, 'w', encoding='utf-8').write(s)
    exp = os.path.join(HERE, 'tc_export_xlsx.py')
    r1 = subprocess.run([sys.executable, exp, tcf, '--results', jp], capture_output=True, text=True)
    r2 = subprocess.run([sys.executable, exp, tcf, '--verify'], capture_output=True, text=True)
    filled = sum(1 for v in st.values() if v['label'] != 'Belum dijalankan')
    print(f'Status hasil uji ({platform}): {filled}/{len(st)} TC terisi -> {os.path.relpath(tcf, ROOT)} (bagian "Status Hasil Uji") + kolom "Status" di Excel')
    print((r1.stdout or r1.stderr).strip()); print((r2.stdout or r2.stderr).strip())
    if os.path.exists(qa_paths.artifact(fdir, 'exec_plan_xlsx')):  # tempat ke-3 (D-038): rencana eksekusi ikut diperbarui
        r3 = subprocess.run([sys.executable, os.path.join(HERE, 'qa_exec_plan.py'), 'build', fdir, '--no-writeback', '--quiet'],
                            capture_output=True, text=True)
        print('Rencana eksekusi diperbarui (status terakhir & Riwayat Hasil).' if r3.returncode == 0 else 'Rencana eksekusi GAGAL diperbarui:\n' + (r3.stdout + r3.stderr).strip())
    return 0 if r2.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
