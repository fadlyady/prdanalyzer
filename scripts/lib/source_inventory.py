#!/usr/bin/env python3
"""Inventaris sumber (D-053, learning L1): setiap AC, aturan, contoh, dan skenario uji resmi di dokumen sumber dicatat satu
baris dan dipetakan ke AC (M1) dan TC (M2), supaya cakupan dicek dari SUMBER, bukan hanya dari AC analisa.

Format tabel di <prefix>_<fitur>_01-source-inventory.md:
  | SRC-ID | Sumber | Jenis | Isi ringkas | AC | TC | Catatan |
  Jenis: ac · aturan · contoh · skenario-uji · tabel · mockup · lainnya
  AC   : AC-xx[, AC-yy] | out-of-scope: <alasan> | dev-only: <alasan> | duplikat SRC-xxx | bukan-requirement: <alasan>
  TC   : wajib untuk jenis contoh & skenario-uji (ID TC dipisah koma) — diisi di M2
"""
import os, re

HEAD = ['SRC-ID', 'Sumber', 'Jenis', 'Isi ringkas', 'AC', 'TC', 'Catatan']
JENIS = ('ac', 'aturan', 'contoh', 'skenario-uji', 'tabel', 'mockup', 'lainnya')
EXEMPT_RX = re.compile(r'^\s*(out-of-scope|dev-only|bukan-requirement)\s*:\s*(.*)$|^\s*duplikat\s+(SRC-\d+)\s*$', re.I)
NEED_TC = ('contoh', 'skenario-uji')
AC_RX = re.compile(r'\bAC-[\w.]+')
TC_RX = re.compile(r'[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+-\d{3}[A-Za-z]?')
PLACEHOLDER = ('', '—', '-', '(isi)', 'isi', 'tbd', 'todo')


def _cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def parse(text):
    """Baris inventaris: list of dict (src, sumber, jenis, isi, ac, tc, catatan, line)."""
    rows, hdr = [], None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip().startswith('|'):
            hdr = None if not line.strip() else hdr
            continue
        c = _cells(line)
        if c and c[0].upper() == 'SRC-ID':
            hdr = [x.lower() for x in c]; continue
        if hdr is None or all(re.fullmatch(r':?-{2,}:?', x or '-') for x in c) or not re.match(r'^SRC-\d+', c[0] or ''):
            continue
        g = lambda name: c[hdr.index(name)] if name in hdr and hdr.index(name) < len(c) else ''
        rows.append({'src': c[0], 'sumber': g('sumber'), 'jenis': g('jenis').lower(), 'isi': g('isi ringkas'),
                     'ac': g('ac'), 'tc': g('tc'), 'catatan': g('catatan'), 'line': n})
    return rows


def classify_ac(value):
    """('ac', [AC..]) | ('exempt', alasan) | ('empty', None) | ('bad', value)."""
    v = (value or '').strip()
    if v.lower() in PLACEHOLDER:
        return 'empty', None
    m = EXEMPT_RX.match(v)
    if m:
        reason = (m.group(2) or m.group(3) or '').strip()
        return ('exempt', reason) if reason else ('bad', v)
    acs = AC_RX.findall(v)
    return ('ac', acs) if acs else ('bad', v)


def check_analysis(rows, analysis_ac_ids):
    """Sisi M1: setiap baris dipetakan; AC yang dirujuk ada di analisa; jenis dikenal; ID unik."""
    errs, warns, seen = [], [], set()
    for r in rows:
        if r['src'] in seen:
            errs.append(f"{r['src']}: ID ganda di inventaris.")
        seen.add(r['src'])
        if r['jenis'] and r['jenis'] not in JENIS:
            warns.append(f"{r['src']}: jenis \"{r['jenis']}\" tidak dikenal ({', '.join(JENIS)}).")
        kind, val = classify_ac(r['ac'])
        if kind == 'empty':
            errs.append(f"{r['src']} ({r['sumber']}): belum dipetakan ke AC (isi AC-xx atau out-of-scope/dev-only/bukan-requirement: alasan).")
        elif kind == 'bad':
            errs.append(f"{r['src']}: kolom AC \"{val}\" tidak dikenali (AC-xx, atau pengecualian dengan alasan).")
        elif kind == 'ac':
            lost = [a for a in val if a not in analysis_ac_ids]
            if lost:
                errs.append(f"{r['src']}: {', '.join(lost)} tidak ada di tabel AC analisa.")
    return errs, warns


def check_testcases(rows, tcs):
    """Sisi M2: AC yang dirujuk punya TC; baris contoh/skenario-uji menyebut TC yang ada dan TC itu menutup AC-nya."""
    errs, warns = [], []
    live = [t for t in tcs if (t.get('status') or '').strip().lower() != 'deprecated']
    by_id = {t['id']: t for t in live}
    covered = {}
    for t in live:
        for a in set(AC_RX.findall(t.get('covers') or '')):
            covered.setdefault(a, []).append(t['id'])
    for r in rows:
        kind, val = classify_ac(r['ac'])
        if kind != 'ac':
            continue
        miss = [a for a in val if a not in covered]
        if miss:
            errs.append(f"{r['src']} ({r['sumber']}): {', '.join(miss)} belum punya TC.")
        if r['jenis'] in NEED_TC:
            ids = TC_RX.findall(r['tc'] or '')
            if not ids:
                errs.append(f"{r['src']} ({r['jenis']}: {r['isi'][:60]}): kolom TC kosong — skenario/contoh resmi wajib punya TC sendiri.")
                continue
            unknown = [i for i in ids if i not in by_id]
            if unknown:
                errs.append(f"{r['src']}: TC {', '.join(unknown)} tidak ada (atau Deprecated) di 02-testcases.md.")
            elif not any(set(AC_RX.findall(by_id[i].get('covers') or '')) & set(val) for i in ids):
                warns.append(f"{r['src']}: TC {', '.join(ids)} tidak mencantumkan {', '.join(val)} di Covers.")
    return errs, warns


# ---------------- pemindaian kandidat dari dokumen sumber ----------------
TAG_RX = re.compile(r'<[^>]+>')
HEAD_RX = re.compile(r'^\s*(#{1,6})\s+(.*)$')
BOLD_HEAD_RX = re.compile(r'^\s*\*\*([^*]{3,120})\*\*\s*:?\s*$')
TEST_HEAD_RX = re.compile(r'test|testing|skenario|scenario|kasus uji|pengujian|critical', re.I)
EXAMPLE_HEAD_RX = re.compile(r'\bcontoh\b|\bexample\b|\bsample\b', re.I)
AC_LINE_RX = re.compile(r'\bAC\s*-?\s*\d+\b(?!\s*[,:]\s*(?:\d|<|http|mockup|\[?mockup))', re.I)
ITEM_RX = re.compile(r'^\s*(?:[-*•]|\d+[.)])\s+(.{8,})$')


def scan_text(text, fname):
    out, head, kind_head = [], '', None
    for n, raw in enumerate(text.splitlines(), 1):
        line = TAG_RX.sub(' ', raw).replace('&amp;', '&').strip()
        if not line:
            continue
        m = HEAD_RX.match(line) or BOLD_HEAD_RX.match(line)
        if m:
            head = (m.group(2) if m.re is HEAD_RX else m.group(1)).strip()
            kind_head = 'skenario-uji' if TEST_HEAD_RX.search(head) else 'contoh' if EXAMPLE_HEAD_RX.search(head) else None
            if kind_head == 'contoh' and m.re is BOLD_HEAD_RX:
                out.append((fname, n, 'contoh', head))
            continue
        if AC_LINE_RX.search(line) and re.search(r'\bAC\s*-?\s*\d+\b\s*\S', line):
            out.append((fname, n, 'ac', line)); continue
        mi = ITEM_RX.match(line)
        if mi and kind_head == 'skenario-uji':
            out.append((fname, n, 'skenario-uji', mi.group(1)))
    return out


def scan_dir(src_dir):
    """Kandidat dari file teks di 00-source/ (md/txt). Dokumen biner diekstrak dulu ke *_text.md."""
    cands = []
    if not os.path.isdir(src_dir):
        return cands
    for f in sorted(os.listdir(src_dir)):
        if f.lower().endswith(('.md', '.txt')):
            cands += scan_text(open(os.path.join(src_dir, f), encoding='utf-8', errors='replace').read(), f)
    return cands


def draft(cands, header):
    lines = [header, '', '| ' + ' | '.join(HEAD) + ' |', '| ' + ' | '.join('---' for _ in HEAD) + ' |']
    for i, (f, n, kind, text) in enumerate(cands, 1):
        t = re.sub(r'\s+', ' ', text).replace('|', '/')[:160]
        lines.append(f'| SRC-{i:03d} | {f}:{n} | {kind} | {t} | (isi) | | |')
    return '\n'.join(lines) + '\n'


def unreferenced(cands, rows):
    """Kandidat pindaian yang file:baris-nya tidak dirujuk baris inventaris mana pun (peringatan; baris dokumen bisa bergeser)."""
    refs = ' '.join(r['sumber'] for r in rows)
    return [c for c in cands if f'{c[0]}:{c[1]}' not in refs]
