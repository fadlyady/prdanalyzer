#!/usr/bin/env python3
"""Review flow per fitur (D-060): checkpoint "apa yang berjalan, apa yang kurang pas" setelah M1, M2, dan setiap eksekusi.

  python3 scripts/qa_flow_review.py <folder fitur> [--stage M1|M2|M4] [--json]

Mengumpulkan sinyal objektif dari artefak fitur — revisi analisa & test case, pertanyaan terbuka/terjawab, inventaris sumber,
TC tambahan setelah suite diserahkan (tag `tambahan-YYYYMMDD`), TC Draft & yang menunggu Konfirmasi, peringatan mutu
(qa_tc_quality.py, dikelompokkan per learning), hasil run (status, kategori gagal, koreksi reviewer) — lalu menulis/memperbarui
<prefix>_<fitur>_04-flow-review.md. Bagian sinyal diganti setiap dijalankan (di antara penanda otomatis); catatan manusia
("Berjalan baik", "Kurang pas", "Usulan perbaikan") dipertahankan. Temuan "Kurang pas" diteruskan ke skill qa-review-learning.
Hanya menulis file review fitur itu.
"""
import datetime, glob, json, os, re, subprocess, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib')); sys.path.insert(0, HERE)
import qa_paths  # noqa: E402
import source_inventory as si  # noqa: E402
from tc_parser import parse  # noqa: E402

START, END = '<!-- SINYAL:START (otomatis, qa_flow_review.py — jangan diedit) -->', '<!-- SINYAL:END -->'
GUIDE = """## Berjalan baik
<!-- Isi: aturan/langkah flow yang terbukti membantu di fitur ini (dengan bukti: angka di atas, kejadian). -->
-

## Kurang pas
<!-- Isi per temuan: apa yang terjadi · fase (M0/M1/M2/M3/M4) · penyebab (bukan gejala) · dampak (revisi, TC terlewat, salah paham). -->
-

## Usulan perbaikan
<!-- Isi: lokasi perbaikan (skrip/standar/skill/template) · aturan lama yang diganti. Lanjutkan dengan skill qa-review-learning. -->
-

## Pertanyaan pemandu
- Ada TC/skenario yang ditambahkan setelah suite diserahkan (`tambahan-*`)? Kenapa terlewat di awal — sumber tidak diinventaris, dibaca dari ringkasan, atau klausa AC dipadatkan?
- Revisi analisa/TC terjadi karena apa: dokumen baru, jawaban PM, konteks eksekusi (mode, pelaku, akun) yang baru diketahui, atau koreksi user?
- Pertanyaan mana yang terjawab "ikuti dokumen X"/keputusan user — bisa ditanyakan sekali di awal?
- Istilah, expected, atau langkah apa yang ditanyakan ulang oleh user/tester?
- Artefak yang dibaca orang lain (docx, Excel) sempat tertinggal versinya?
- Hasil run: BLOCKED/PARTIAL karena desain TC (data, akses, pertanyaan) atau karena produk/lingkungan?
"""


def _ver(path):
    if not os.path.exists(path):
        return None, 0
    t = open(path, encoding='utf-8').read()
    m = re.search(r'Versi\s*:\s*([\w.]+)', t)
    revs = len(re.findall(r'(?im)^>\s*(?:Changelog|Perubahan|Revisi)\s+v[\w.]+', t))
    return (m.group(1) if m else None), revs


def signals(fdir):
    s, rows = {}, []
    ap, qp, tp = (qa_paths.artifact(fdir, k) for k in ('analysis', 'questions', 'testcases_md'))
    v, r = _ver(ap); s['analysis_version'] = v; s['analysis_revisions'] = r
    if os.path.exists(ap):
        import qa_analysis_check as qac  # noqa: E402
        _, aw, info = qac.check(fdir)
        s['ac'], s['pending'], s['analysis_warnings'] = info.get('ac'), info.get('pending'), len(aw)
    if os.path.exists(qp):
        qt = open(qp, encoding='utf-8').read()
        st = Counter()
        for line in qt.splitlines():
            if re.match(r'^\|\s*Q-\d+\s*\|', line):
                st['answered' if re.search(r'\|\s*Answered\s*\|', line) else 'open'] += 1
        s['questions_answered'], s['questions_open'] = st['answered'], st['open']
    ip = qa_paths.artifact(fdir, 'source_inventory')
    if os.path.exists(ip):
        inv = si.parse(open(ip, encoding='utf-8').read())
        kinds = Counter(si.classify_ac(x['ac'])[0] for x in inv)
        s['inventory'] = len(inv); s['inventory_unmapped'] = kinds['empty'] + kinds['bad']; s['inventory_exempt'] = kinds['exempt']
    else:
        s['inventory'] = None
    v, r = _ver(tp); s['tc_version'] = v; s['tc_revisions'] = r
    if os.path.exists(tp):
        tcs = parse(open(tp, encoding='utf-8').read())
        live = [t for t in tcs if (t.get('status') or '').lower() != 'deprecated']
        s['tc'] = len(live)
        s['tc_draft'] = sum(1 for t in live if (t.get('status') or '').lower() == 'draft')
        s['tc_konfirmasi'] = sum(1 for t in live if (t.get('konfirmasi') or '').strip())
        added = Counter(m for t in live for m in re.findall(r'tambahan-(\d{8})', t.get('tags') or ''))
        s['tc_tambahan'] = dict(added)
        s['tc_mode'] = dict(Counter((t.get('mode') or '—').strip().lower() for t in live))
        q = subprocess.run([sys.executable, os.path.join(HERE, 'qa_tc_quality.py'), tp, '--json'], capture_output=True, text=True)
        try:
            qj = json.loads(q.stdout)
            cats = Counter()
            for w in qj['warnings']:
                lc = re.search(r'\((L\d)[,)]', w); dc = re.search(r'\b(D-0\d\d)\)', w)
                cats[lc.group(1) if lc else dc.group(1) if dc else 'lain'] += 1
            s['quality_errors'] = len(qj['errors']); s['quality_warnings'] = dict(cats)
        except Exception:
            s['quality_errors'] = None
    runs = sorted(glob.glob(os.path.join(fdir, 'runs', 'run_*', 'run_results.json')))
    st, fc, corr = Counter(), Counter(), 0
    for rp in runs:
        try:
            d = json.load(open(rp, encoding='utf-8'))
        except Exception:
            continue
        for t in d.get('testcases') or []:
            st[t.get('status', '?')] += 1
            if t.get('failure_category'):
                fc[t['failure_category']] += 1
        rv = os.path.join(os.path.dirname(rp), 'review.json')
        if os.path.exists(rv):
            try:
                corr += len(json.load(open(rv, encoding='utf-8')).get('corrections') or [])
            except Exception:
                pass
    s['runs'] = len(runs); s['run_status'] = dict(st); s['run_failure_category'] = dict(fc); s['review_corrections'] = corr
    return s


def table(s):
    def f(v):
        return '—' if v in (None, {}, '') else (', '.join(f'{k} {n}' for k, n in v.items()) if isinstance(v, dict) else str(v))
    rows = [
        ('Analisa', f"v{f(s.get('analysis_version'))}, {f(s.get('analysis_revisions'))} revisi tercatat", 'Banyak revisi = sumber/konteks datang bertahap; cek penyebab di "Kurang pas".'),
        ('AC / PENDING', f"{f(s.get('ac'))} AC · {f(s.get('pending'))} PENDING", 'PENDING tinggi → pastikan expected sementara ada (D-054).'),
        ('Pertanyaan', f"terjawab {f(s.get('questions_answered'))} · terbuka {f(s.get('questions_open'))}", 'Pertanyaan yang dijawab oleh keputusan umum bisa ditanyakan di awal.'),
        ('Inventaris sumber', 'belum ada' if s.get('inventory') is None else f"{s['inventory']} butir · belum dipetakan {s['inventory_unmapped']} · dikecualikan {s['inventory_exempt']}", 'Tanpa inventaris, cakupan sumber tidak terukur (D-053).'),
        ('Test case', f"v{f(s.get('tc_version'))}, {f(s.get('tc_revisions'))} revisi · {f(s.get('tc'))} TC · Draft {f(s.get('tc_draft'))} · Konfirmasi {f(s.get('tc_konfirmasi'))}", 'Draft tinggi → cek apakah benar tidak bisa dijalankan.'),
        ('TC tambahan setelah diserahkan', f(s.get('tc_tambahan')), 'Ukuran skenario yang terlewat di awal — telusuri penyebabnya.'),
        ('Mode TC', f(s.get('tc_mode')), 'Bandingkan dengan Konteks eksekusi di 00-scope.md (D-058).'),
        ('Mutu TC', f"error {f(s.get('quality_errors'))} · peringatan per learning: {f(s.get('quality_warnings'))}", 'Kelompok peringatan terbesar = area flow yang paling perlu dibenahi.'),
        ('Eksekusi', f"{s.get('runs', 0)} run · status {f(s.get('run_status'))} · kategori gagal {f(s.get('run_failure_category'))} · koreksi reviewer {s.get('review_corrections', 0)}", 'BLOCKED/koreksi tinggi karena desain TC → masukan untuk M2.'),
    ]
    return '\n'.join(['| Sinyal | Nilai | Cara membaca |', '| --- | --- | --- |'] + [f'| {a} | {b} | {c} |' for a, b, c in rows])


def main(a):
    if not a or a[0].startswith('--'):
        print(__doc__); return 1
    fdir = os.path.abspath(a[0]); stage = a[a.index('--stage') + 1] if '--stage' in a else '-'
    s = signals(fdir)
    if '--json' in a:
        print(json.dumps(s, ensure_ascii=False, indent=2)); return 0
    out = qa_paths.artifact(fdir, 'flow_review'); today = datetime.date.today().isoformat()
    block = f'{START}\n## Sinyal otomatis (checkpoint {stage}, {today})\n\n{table(s)}\n{END}'
    if os.path.exists(out):
        t = open(out, encoding='utf-8').read()
        t = re.sub(re.escape(START) + r'.*?' + re.escape(END), lambda _: block, t, flags=re.S) if START in t else t.rstrip() + '\n\n' + block + '\n'
    else:
        t = (f'# Review flow — {os.path.basename(fdir)}\n\n> Versi: 1.0 | Tanggal: {today} | Checkpoint: {stage}\n\n'
             'Tujuan: mencatat apa yang berjalan dan apa yang kurang pas di flow (analisa → test case → eksekusi) untuk fitur ini, '
             'supaya flow untuk fitur berikutnya makin baik. Sinyal di bawah dihitung skrip; tiga bagian sesudahnya diisi bersama user.\n\n'
             + block + '\n\n' + GUIDE)
    open(out, 'w', encoding='utf-8').write(t)
    print(f'Review flow ditulis: {os.path.relpath(out)} (checkpoint {stage})')
    print(table(s))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
