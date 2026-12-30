#!/usr/bin/env python3
"""Validator analisa (M1) sesuai kedalaman di 00-scope.md — standards/analysis.md §5.

  python3 scripts/qa_analysis_check.py <folder fitur> [--depth lite|standard|full] [--json]

Memeriksa: header versi, label sumber di AC & risk register, checklist 14 dimensi, expected teramati untuk AC P1/P2,
level risiko sesuai matriks D5, risiko Critical/High punya AC, rantai konsekuensi (Full), PENDING Q-xx tercatat di
01-questions.md, kolom Pemilik pertanyaan, sebaran prioritas, inventaris sumber terpetakan ke AC (D-053), expected sementara
untuk AC yang menunggu pertanyaan (D-054), dan versi .docx pendamping (D-057). Exit 1 bila ada error. Hanya membaca; tidak mengubah file.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402

SRC = re.compile(r'\[(?:PRD|TRD|TRD-R|UI-LIVE|UI-SHOT|API|DB|PM|BE|DEV|ASUMSI|PENDING|Q-|D-)[^\]]*\]|\[[A-Z][A-Z0-9-]* §[^\]]+\]|`\[[^`]*\]`', re.I)
LAYER = re.compile(r'\[(?:UI|API|DB|LOG|NETWORK|EMAIL|WA|WH|WEBHOOK|EVENT)(?:[/ ][^\]]*)?\]', re.I)
D5 = {('high', 'low'): 'medium', ('high', 'medium'): 'high', ('high', 'high'): 'critical',
      ('medium', 'low'): 'low', ('medium', 'medium'): 'medium', ('medium', 'high'): 'high',
      ('low', 'low'): 'low', ('low', 'medium'): 'low', ('low', 'high'): 'medium'}
RANK = {'low': 1, 'medium': 2, 'high': 3, 'critical': 4}
DIMENSIONS = ['scope', 'aktor|otorisasi|role', 'aturan bisnis|alur|logika', 'state|invariant', 'data',
              'integrasi|kontrak', 'error|fallback', 'concurrency|idempoten', 'platform|environment|lingkungan',
              'non-fungsional|nfr|keamanan', 'risiko', 'regresi', 'observability', 'data uji|kebutuhan data']


def cells(line):
    return [c.strip().strip('*`').strip() for c in line.strip().strip('|').split('|')]


def tables(text):
    """Daftar tabel markdown: (header_cells, [row_cells...])."""
    out, cur = [], None
    for line in text.splitlines():
        if line.strip().startswith('|'):
            c = cells(line)
            if cur is None:
                cur = (c, [])
            elif all(re.fullmatch(r':?-{2,}:?', x or '-') for x in c):
                continue
            else:
                cur[1].append(c)
        elif cur is not None:
            out.append(cur); cur = None
    if cur is not None:
        out.append(cur)
    return out


def col(header, *names):
    for i, h in enumerate(header):  # nama persis dulu (mis. "Impact" bukan "Failure → … → Impact")
        if h.lower().strip() in names:
            return i
    for i, h in enumerate(header):
        hl = h.lower()
        if any(n in hl for n in names):
            return i
    return None


def depth_of(fdir, override=None):
    if override:
        return override.lower()
    sp = qa_paths.artifact(fdir, 'scope')
    if os.path.exists(sp):
        m = re.search(r'\|\s*Kedalaman\s*\|\s*([^|]+)\|', open(sp, encoding='utf-8').read())
        if m:
            v = m.group(1).strip().lower()
            for d in ('lite', 'standard', 'full'):
                if v.startswith(d):
                    return d
    return None


def check(fdir, depth=None):
    errs, warns, info = [], [], {}
    d = depth_of(fdir, depth)
    if not d:
        warns.append('Kedalaman di 00-scope.md belum ditetapkan (Lite/Standard/Full) — dinilai sebagai Standard.')
        d = 'standard'
    info['depth'] = d
    strict = d in ('standard', 'full')
    ap = qa_paths.artifact(fdir, 'analysis')
    if not os.path.exists(ap):
        return [f'01-analysis.md tidak ada di {fdir}'], warns, info
    text = open(ap, encoding='utf-8').read()
    qp = qa_paths.artifact(fdir, 'questions')
    qtext = open(qp, encoding='utf-8').read() if os.path.exists(qp) else ''

    if not re.search(r'(?m)^>\s*Versi\s*:', '\n'.join(text.splitlines()[:12])):
        errs.append('Header versi (> Versi: … | Sumber: … | Alias: …) tidak ada di awal 01-analysis.md.')

    tbs = tables(text)
    # --- AC ---
    ac_rows = []
    for h, rows in tbs:
        if col(h, 'ac-id', 'ac id') is not None and col(h, 'expected') is not None:
            ie, ip, isrc, ir = col(h, 'expected'), col(h, 'prioritas', 'priority'), col(h, 'sumber', 'source'), col(h, 'risiko', 'risk')
            for r in rows:
                if r and re.match(r'^AC-[\w.]+$', r[0]):
                    g = lambda i: r[i] if i is not None and i < len(r) else ''
                    ac_rows.append({'id': r[0], 'expected': g(ie), 'prio': g(ip).upper()[:2], 'src': g(isrc), 'risk': g(ir), 'row': ' | '.join(r)})
    info['ac'] = len(ac_rows)
    if not ac_rows:
        errs.append('Tabel AC terstruktur (AC-ID … Expected per layer … Prioritas) tidak ditemukan.')
    for a in ac_rows:
        if not SRC.search(a['src'] + ' ' + a['expected']):
            errs.append(f"{a['id']}: tanpa label sumber.")
        layers = LAYER.findall(a['expected'])
        if re.search(r'PENDING\s+Q-|\[ASUMSI\]', a['expected']) and not layers:
            # D-054 (L2): pertanyaan terbuka tetap butuh expected sementara agar TC turunan bisa dijalankan sambil konfirmasi
            warns.append(f"{a['id']}: expected hanya PENDING/ASUMSI — tulis expected sementara per layer (hasil terbaik dari sumber/asumsi) di samping label.")
            continue
        if a['prio'] in ('P1', 'P2') and not layers:
            errs.append(f"{a['id']} ({a['prio']}): expected tanpa layer teramati ([UI]/[API]/[DB]/[LOG]).")
        elif not layers and 'n/a' not in a['expected'].lower():
            warns.append(f"{a['id']}: expected tanpa label layer.")
    pc = {}
    for a in ac_rows:
        pc[a['prio'] or '?'] = pc.get(a['prio'] or '?', 0) + 1
    info['ac_priority'] = pc
    for p, c in pc.items():
        if len(ac_rows) >= 8 and c / len(ac_rows) > 0.5:
            warns.append(f'Prioritas {p} = {c}/{len(ac_rows)} AC (>50%) — tinjau Likelihood & aturan P1 alur inti (§4.2).')

    # --- risk register ---
    risks = []
    for h, rows in tbs:
        ii, il, ilv = col(h, 'impact'), col(h, 'likelihood'), col(h, 'risk level', 'level')
        if ii is None or il is None or ilv is None:
            continue
        icov = col(h, 'covered', 'cakupan')
        icov = icov if icov is not None else col(h, '(ac)', 'ac terkait')
        ipil, ifail = col(h, 'pillar', 'pilar'), col(h, 'failure', 'chain', 'skenario')
        for r in rows:
            if not r or not re.match(r'^[A-Z0-9]*-?RSK-\d+', r[0]):
                continue
            g = lambda i: r[i] if i is not None and i < len(r) else ''
            risks.append({'id': r[0], 'impact': g(ii).lower().split()[0] if g(ii) else '', 'lik': g(il).lower().split()[0] if g(il) else '',
                          'level': g(ilv).lower().split()[0] if g(ilv) else '', 'cov': g(icov), 'pillar': g(ipil).lower(), 'fail': g(ifail)})
    info['risks'] = len(risks)
    if strict and not risks:
        errs.append('Risk register (Risk ID | … | Impact | Likelihood | Risk Level | …) wajib untuk kedalaman ' + d.title() + '.')
    for k in risks:
        exp = D5.get((k['impact'], k['lik']))
        if exp and k['level'] in RANK:
            floor = 'high' if k['impact'] == 'high' and re.search(r'financial|compliance|secur|keamanan', k['pillar']) else 'low'
            want = exp if RANK[exp] >= RANK[floor] else floor
            if k['level'] != want and not (RANK[k['level']] > RANK[want]):
                warns.append(f"{k['id']}: level {k['level']} tidak sesuai matriks D5 (Impact {k['impact']} × Likelihood {k['lik']} → {want}).")
        if strict and k['level'] in ('critical', 'high') and not re.search(r'AC-', k['cov']):
            errs.append(f"{k['id']} ({k['level']}): tidak terhubung ke AC (kolom Covered by).")
        if d == 'full' and not re.search(r'→|->|⟶', k['fail']):
            warns.append(f"{k['id']}: rantai konsekuensi (Failure → Chain → Impact) tidak terlihat.")
    lvl = {k['id']: k['level'] for k in risks}
    for a in ac_rows:
        for rid in re.findall(r'[A-Z0-9]*-?RSK-\d+', a['risk']):
            key = next((x for x in lvl if x.endswith(rid) or rid.endswith(x)), None)
            if key and lvl[key] == 'critical' and a['prio'] not in ('P1', ''):
                warns.append(f"{a['id']}: risiko {key} Critical tetapi prioritas {a['prio']} (harus P1).")

    # --- 14 dimensi ---
    sec = re.search(r'(?ims)^#{2,3}[^\n]*(14 dimensi|checklist)[^\n]*\n(.*?)(?=^#{1,2} |\Z)', text)
    if not sec:
        (errs if strict else warns).append('Checklist 14 dimensi tidak ditemukan.')
    else:
        body = sec.group(2).lower()
        miss = [dm.split('|')[0] for dm in DIMENSIONS if not re.search(dm, body)]
        if miss:
            (errs if d == 'full' else warns).append('Checklist dimensi belum menyebut: ' + ', '.join(miss))

    # --- pertanyaan ---
    pend = sorted(set(re.findall(r'PENDING\s+(Q-\d+)', text)))
    qids = set(re.findall(r'(?m)^\|\s*(Q-\d+)\s*\|', qtext))
    lost = [q for q in pend if q not in qids]
    if lost:
        errs.append('PENDING tanpa entri di 01-questions.md: ' + ', '.join(lost))
    qh = next((h for h, _ in tables(qtext) if col(h, 'q-id') is not None), None)
    if qh and col(qh, 'pemilik', 'owner') is None:
        warns.append('01-questions.md belum punya kolom Pemilik (PM/BE vs DEV) — format v2 §6.')
    info['pending'] = len(pend)

    # --- inventaris sumber (D-053, L1) ---
    ip = qa_paths.artifact(fdir, 'source_inventory')
    if os.path.exists(ip):
        import source_inventory as si  # noqa: E402
        rows = si.parse(open(ip, encoding='utf-8').read())
        e2, w2 = si.check_analysis(rows, {a['id'] for a in ac_rows})
        errs += e2; warns += w2; info['inventory'] = len(rows)
    elif strict:
        warns.append('Inventaris sumber belum ada — buat dengan `qa_source_inventory.py scan <folder fitur> --write` lalu petakan ke AC (D-053).')

    # --- artefak turunan (.docx) harus sama versi dengan Markdown-nya (D-057, L6) ---
    for key in ('analysis', 'questions'):
        mdp = qa_paths.artifact(fdir, key); dp = os.path.splitext(mdp)[0] + '.docx'
        if os.path.exists(mdp) and os.path.exists(dp):
            mv = re.search(r'Versi\s*:\s*([\w.]+)', open(mdp, encoding='utf-8').read())
            dv = _docx_version(dp)
            if mv and dv and mv.group(1) != dv:
                warns.append(f'{os.path.basename(dp)} masih versi {dv}, Markdown versi {mv.group(1)} — buat ulang .docx.')
            elif mv and not dv and os.path.getmtime(dp) < os.path.getmtime(mdp):
                warns.append(f'{os.path.basename(dp)} lebih lama dari Markdown-nya — buat ulang .docx.')
    return errs, warns, info


def _docx_version(path):
    try:
        import zipfile
        x = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8', 'replace')
        m = re.search(r'Versi\s*:\s*([\w.]+)', re.sub(r'<[^>]+>', '', x))
        return m.group(1) if m else None
    except Exception:
        return None


def main(a):
    if not a or a[0].startswith('--'):
        print(__doc__); return 1
    fdir = os.path.abspath(a[0])
    depth = a[a.index('--depth') + 1] if '--depth' in a else None
    errs, warns, info = check(fdir, depth)
    if '--json' in a:
        print(json.dumps({'errors': errs, 'warnings': warns, **info}, ensure_ascii=False, indent=2))
    else:
        for e in errs:
            print('ERROR  ' + e)
        for w in warns[:40]:
            print('PERINGATAN  ' + w)
        if len(warns) > 40:
            print(f'… {len(warns) - 40} peringatan lain')
        print(f"Analisa {os.path.basename(fdir)} [{info.get('depth', '?')}]: {info.get('ac', 0)} AC, {info.get('risks', 0)} risiko, "
              f"{info.get('pending', 0)} PENDING — {len(errs)} error, {len(warns)} peringatan. "
              + ('SIAP ke M2.' if not errs else 'BELUM siap ke M2.'))
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
