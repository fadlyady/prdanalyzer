#!/usr/bin/env python3
"""Mutu test case untuk pembaca manusia & cakupan sumber (learning L1–L3, L5, L7; D-053–D-056, D-058, D-059). Dipanggil qa_readiness.py tc.

  python3 scripts/qa_tc_quality.py <02-testcases.md> [--json]

Error (exit 1):
  - AC di analisa tanpa TC (non-Deprecated) yang mencantumkannya di Covers;
  - inventaris sumber (01-source-inventory.md, bila ada): AC tanpa TC, skenario/contoh resmi tanpa TC sendiri (L1).
Peringatan:
  - L2 pertanyaan terbuka: Expected yang hanya "[PENDING Q-xx]"/"sesuai jawaban" tanpa nilai sementara; TC Draft yang hanya
    menunggu Q-xx (pertimbangkan Ready + field Konfirmasi); Expected berlabel PENDING/ASUMSI tanpa field Konfirmasi;
  - L3 bahasa: istilah teknis (`nama_kolom`, KODE_ERROR) di langkah/expected yang tidak dijelaskan di bagian "Istilah";
    langkah/expected yang hanya merujuk dokumen ("sesuai contoh TRD") tanpa nilai; notasi internal (SG-xx) di kalimat langkah;
  - L5 klausa AC: layer di expected AC yang tidak muncul di TC penutupnya; klausa AC yang penandanya (`istilah`, kode, angka,
    teks berkutip) tidak terlihat di Expected TC penutupnya;
  - L7 Layers ≠ label baris Expected;
  - TC dengan >10 baris Expected (terlalu besar untuk satu niat; aturan penggabungan D-056);
  - langkah yang butuh pihak lain (minta/koordinasi DEV atau tim lain) tanpa tag butuh-<pihak> (D-058).
Hanya membaca.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib')); sys.path.insert(0, HERE)
import qa_paths  # noqa: E402
import source_inventory as si  # noqa: E402
from tc_parser import parse  # noqa: E402

LAYERS = ('UI', 'API', 'DB', 'LOG')
LBL_RX = re.compile(r'^\s*\[(UI|API|DB|LOG)\]', re.I)
ANY_LAYER_RX = re.compile(r'\[(UI|API|DB|LOG)\]', re.I)
SRC_LABEL_RX = re.compile(r'`?\[[^\]]*\]`?')
PENDING_RX = re.compile(r'\[PENDING\s+Q-\d+\]|\[ASUMSI[^\]]*\]', re.I)
EMPTY_EXP_RX = re.compile(r'\bsesuai\s+(jawaban|desain|keputusan)\b|\bmengikuti\s+jawaban\b', re.I)
REF_ONLY_RX = re.compile(r'\b(sesuai|ikuti|mengikuti|seperti|menurut|jalankan)\b[^.;]{0,40}\b(contoh|tabel|dokumen|PRD|TRD|mockup|desain)\b', re.I)
TERM_RX = re.compile(r'`([^`]{2,60})`')
IDENT_RX = re.compile(r'\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+\b|\b[A-Z]{2,}[_-][A-Z0-9_-]*\d+\b')
OTHER_PARTY_RX = re.compile(r'\b(minta|koordinasi(?:kan)?\s+dengan|bersama)\s+(DEV|developer|tim\s+\w+|staf\s+\w+)', re.I)


STOP = set('yang dan atau dengan untuk tidak bila saat sudah belum masih dari pada oleh sebagai akan dapat setiap semua tanpa juga hanya '
           'lebih kurang sama ke di the and with when then'.split())


def clauses_of(aexp):
    """Klausa expected AC: dipisah ';' dan label layer; label sumber & PENDING dibuang."""
    body = re.sub(r'`?\[(?:PENDING|ASUMSI|PRD|TRD|PM|DEV|BE|UI-SHOT|UI-LIVE)[^\]]*\]`?', ' ', aexp, flags=re.I)
    parts = re.split(r';|\[(?:UI|API|DB|LOG)\]', body)
    return [p.strip(' .,') for p in parts if len(p.strip(' .,')) >= 12]


def clause_keys(cl):
    """Penanda khas klausa: istilah `kode`, kode error, angka, teks berkutip; tanpa itu kata bermakna (>=6 huruf)."""
    keys = [k.lower() for k in re.findall(r'`([^`]{2,40})`', cl)]
    keys += [k.lower() for k in re.findall(r'\b[A-Z]{2,}[_-][A-Z0-9_-]*\d+\b', cl)]
    keys += re.findall(r'"([^"]{3,40})"', cl.lower())
    keys += re.findall(r'\b\d[\d.]{2,}\b', cl)
    if keys:
        return keys
    words = [w for w in re.findall(r'[a-z]{6,}', cl.lower()) if w not in STOP]
    return words[:1] and [max(words, key=len)]


def glossary_text(md):
    m = re.search(r'(?ims)^#{2,3}\s*Istilah\b.*?(?=^#{2,3}\s|\Z)', md) or re.search(r'(?ims)^\*\*Istilah[^*]*\*\*.*?(?=^#{2,3}\s|\Z)', md)
    return m.group(0) if m else ''


def analysis_acs(fdir):
    ap = qa_paths.artifact(fdir, 'analysis')
    if not os.path.exists(ap):
        return {}
    import qa_analysis_check as ac  # noqa: E402
    out = {}
    for h, rows in ac.tables(open(ap, encoding='utf-8').read()):
        if ac.col(h, 'ac-id', 'ac id') is None or ac.col(h, 'expected') is None:
            continue
        ie = ac.col(h, 'expected')
        for r in rows:
            if r and re.match(r'^AC-[\w.]+$', r[0]):
                out[r[0]] = r[ie] if ie < len(r) else ''
    return out


def check(md_path):
    md = open(md_path, encoding='utf-8').read()
    tcs = parse(md)
    fdir = qa_paths.feature_dir_of(md_path) or os.path.dirname(os.path.abspath(md_path))
    live = [t for t in tcs if (t.get('status') or '').strip().lower() != 'deprecated']
    errs, warns = [], []
    gl = glossary_text(md).lower()
    unexplained = {}
    acs = analysis_acs(fdir)
    cover = {}
    for t in live:
        for a in set(re.findall(r'AC-[\w.]+', t.get('covers') or '')):
            cover.setdefault(a, []).append(t)

    # --- cakupan AC (error) ---
    miss = sorted((a for a in acs if a not in cover), key=lambda x: (len(x), x))
    if miss:
        errs.append('AC tanpa TC: ' + ', '.join(miss))

    # --- inventaris sumber (L1) ---
    ip = qa_paths.artifact(fdir, 'source_inventory')
    if os.path.exists(ip):
        e2, w2 = si.check_testcases(si.parse(open(ip, encoding='utf-8').read()), tcs)
        errs += e2; warns += w2

    for t in live:
        tid = t['id']; exp = t.get('expected') or []; steps = t.get('steps') or []
        # L7 Layers vs label Expected
        declared = {x.strip().upper() for x in re.split(r'[,/ ]+', t.get('layers') or '') if x.strip()}
        used = {LBL_RX.match(e).group(1).upper() for e in exp if LBL_RX.match(e)}
        if declared and used and declared != used:
            warns.append(f'{tid}: Layers {", ".join(sorted(declared))} ≠ label Expected {", ".join(sorted(used))} (L7, D-059).')
        # L2 pertanyaan terbuka
        prov = [e for e in exp if PENDING_RX.search(e)]
        for e in prov:
            body = SRC_LABEL_RX.sub('', e).strip(' .;:-')
            if len(body) < 15 or EMPTY_EXP_RX.search(e):
                warns.append(f'{tid}: Expected "{e[:70]}" tanpa nilai sementara — tulis hasil terbaik (TRD/PRD/mockup/asumsi QA) lalu konfirmasi (L2).')
        b = (t.get('blocked_by') or '').strip()
        if (t.get('status') or '').strip().lower() == 'draft' and b and all(re.fullmatch(r'Q-\d+', x.strip()) for x in b.split(';') if x.strip()):
            warns.append(f'{tid}: Draft hanya karena {b} — bila skenario bisa dijalankan, jadikan Ready + Konfirmasi: {b} dengan expected sementara (L2).')
        if prov and b in ('', '—', '-') and not (t.get('konfirmasi') or '').strip() and not re.search(r'Q-\d+', t.get('catatan') or ''):
            warns.append(f'{tid}: Expected berlabel PENDING/ASUMSI tanpa field Konfirmasi (sebut Q yang dikonfirmasi saat run) (L2).')
        # L3 bahasa
        for s in steps + exp:
            plain = SRC_LABEL_RX.sub('', s)
            rest = re.sub(r'\b(contoh|tabel|langkah|bagian|§)\s*[\d.]+', ' ', plain, flags=re.I)  # nomor rujukan bukan nilai
            if REF_ONLY_RX.search(plain) and not re.search(r'\d', rest):
                warns.append(f'{tid}: "{s[:70]}" hanya merujuk dokumen — salin nilai/urutan ke TC (L3).')
            for term in TERM_RX.findall(plain):
                for ident in IDENT_RX.findall(term):
                    if ident.lower() not in gl:
                        unexplained.setdefault(ident, set()).add(tid)
        for s in steps:
            if re.search(r'\bSG-\d+\b', s):
                warns.append(f'{tid}: notasi internal (SG-xx) di langkah — tulis kondisi awalnya dengan kata-kata (L3).')
        # ukuran & pihak lain
        if len(exp) > 10:
            warns.append(f'{tid}: {len(exp)} baris Expected — terlalu besar untuk satu niat/run; pecah sesuai aturan penggabungan (D-056).')
        if any(OTHER_PARTY_RX.search(s) for s in steps) and not re.search(r'butuh-', t.get('tags') or '', re.I):
            warns.append(f'{tid}: langkah butuh pihak lain tetapi tanpa tag butuh-<pihak> (mis. butuh-dev) (D-058).')

    if unexplained:
        terms = sorted(unexplained, key=lambda k: -len(unexplained[k]))
        warns.append(f'{len(terms)} istilah teknis belum dijelaskan di bagian "Istilah": '
                     + ', '.join(f'{k} ({len(unexplained[k])} TC)' for k in terms[:15]) + (' …' if len(terms) > 15 else '') + ' (L3).')

    # --- L5 klausa AC ---
    for a, aexp in acs.items():
        ts = cover.get(a)
        if not ts or (PENDING_RX.search(aexp) and not ANY_LAYER_RX.search(aexp)):
            continue
        need = {x.upper() for x in ANY_LAYER_RX.findall(aexp)}
        have = {LBL_RX.match(e).group(1).upper() for t in ts for e in (t.get('expected') or []) if LBL_RX.match(e)}
        lost = need - have
        if lost:
            warns.append(f'{a}: layer {", ".join(sorted(lost))} di expected AC tidak ada di TC penutupnya ({", ".join(t["id"] for t in ts[:4])}) (L5, D-059).')
        texts = ' '.join(e for t in ts for e in (t.get('expected') or [])).lower()
        for cl in clauses_of(aexp):
            keys = clause_keys(cl)
            if keys and not any(k in texts for k in keys):
                warns.append(f'{a}: klausa "{cl[:70]}" tidak terlihat di Expected TC penutupnya ({", ".join(t["id"] for t in ts[:3])}) (L5, D-059).')
    return errs, warns, len(tcs)


def main(a):
    if not a or a[0].startswith('--'):
        print(__doc__); return 1
    errs, warns, n = check(a[0])
    if '--json' in a:
        print(json.dumps({'tc': n, 'errors': errs, 'warnings': warns}, ensure_ascii=False, indent=2))
    else:
        for e in errs:
            print('ERROR  ' + e)
        for w in warns[:60]:
            print('PERINGATAN  ' + w)
        if len(warns) > 60:
            print(f'… {len(warns) - 60} peringatan lain')
        print(f'Mutu test case {n} TC: {len(errs)} error, {len(warns)} peringatan.')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
