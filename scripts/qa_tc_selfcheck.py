#!/usr/bin/env python3
"""Self-check test case terhadap kontrak eksekutor (standards/executor-contract.md) — dijalankan saat TC dibuat.

  python3 scripts/qa_tc_selfcheck.py <02-testcases.md> [--json]
  python3 scripts/qa_tc_selfcheck.py --keywords          # kata kunci mutasi engine (dibaca dari policy.js)

Error (exit 1): role tidak dikenal di project.yaml; Depends on ke ID yang tidak ada.
Peringatan: label [MUTATION] lebih ringan dari klasifikasi engine; langkah bermutasi tanpa label; update/delete tanpa nama data
atau TAG; external tanpa penerima {{secret:…}} atau tanpa Integrasi; langkah manual dengan Mode auto; Blocked by berformat
yang tidak dikenali parser; alias role yang menjadi awalan role lain tanpa platform_accounts. Hanya membaca.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse, roles_of, depends_of  # noqa: E402
from exec_plan import MANUAL_RE, read_yaml, platforms_of  # noqa: E402

POLICY = os.path.join(ROOT, 'mcp', 'browser-qa', 'src', 'policy.js')
RISK = ['financial', 'session_end', 'external', 'delete', 'update', 'state_change', 'create']  # urutan policy.js
BLOCK_OK = re.compile(r'^(—|-|–|none|tidak ada)$|\bbinding\s+layer\b|\bbinding\s+(android|ios|mobile)\s+saja\b|^Q-\d+$|^assumption$|^data\b', re.I)
TAG_RX = re.compile(r'\{\{\s*TAG\s*\}\}|QAAUTO|\{\{data\.|"[^"]+"|“[^”]+”|\{\{capture\.', re.I)


def keywords():
    src = open(POLICY, encoding='utf-8').read()
    block = re.search(r'CATEGORY_KEYWORDS\s*=\s*\[(.*?)\];', src, re.S).group(1)
    out = []
    for cat, kws in re.findall(r"\[\s*'(\w+)'\s*,\s*\[([^\]]*)\]\s*\]", block):
        out.append((cat, re.findall(r"'([^']+)'", kws)))
    return out


def classify(text, kw):
    low = text.lower()
    for cat, words in kw:
        for w in words:
            if re.search(r'(?<![a-z])' + re.escape(w) + r'(?![a-z])', low):
                return cat, w
    return None, None


CLICK_RX = re.compile(r'\b(?:klik|tekan|tap|pilih tombol)\s+(?:tombol\s+|ikon\s+|menu\s+)?(?:"([^"]{1,40})"|“([^”]{1,40})”)', re.I)
NAV_RX = re.compile(r'^\s*(buka|lihat|amati)\b', re.I)


def quoted_targets(step):
    """Teks elemen yang DIKLIK ('Klik tombol "Simpan"') — itulah yang diklasifikasi engine; judul menu & nilai data diabaikan."""
    return CLICK_RX.findall(step)


def check(md_path):
    tcs = parse(open(md_path, encoding='utf-8').read())
    fdir = os.path.dirname(os.path.abspath(md_path))
    project = read_yaml(os.path.join(os.path.dirname(os.path.dirname(fdir)), 'project.yaml'))
    roles = set((project.get('roles') or {}).keys())
    pa = project.get('platform_accounts') or {}
    kw = keywords(); ids = {t['id'] for t in tcs}
    errs, warns = [], []
    prefix_roles = sorted(r for r in roles for o in roles if o != r and o.startswith(r + '_'))
    for r in set(prefix_roles):
        for pf in ('web', 'android'):
            if pf in (project.get('platforms') or ['web']) and not (pa.get(pf) or {}).get(r):
                warns.append(f'role "{r}" adalah awalan role lain — tetapkan akunnya di project.yaml › platform_accounts.{pf}.')
    for t in tcs:
        tid = t['id']
        for r in roles_of(t.get('role')):
            if not re.fullmatch(r'[a-z0-9_]+', r):
                errs.append(f'{tid}: alias role "{r}" harus huruf kecil/angka/garis bawah.')
            elif roles and r not in roles:
                errs.append(f'{tid}: role "{r}" tidak ada di project.yaml › roles.')
        for d in depends_of(t):
            if d not in ids:
                errs.append(f'{tid}: Depends on {d} tidak ada.')
        b = (t.get('blocked_by') or '').strip()
        if b and not all(BLOCK_OK.search(p.strip()) or re.fullmatch(r'Q-\d+', p.strip()) for p in re.split(r';', b) if p.strip()):
            inner = re.findall(r'\(([^)]*)\)', b)
            if inner and not any(re.search(r'binding\s+(layer|android|ios|mobile)', x, re.I) for x in inner):
                warns.append(f'{tid}: Blocked by "{b[:60]}" — keterangan dalam kurung tidak dikenali parser; TC ditahan penuh.')
        manual = False; ext = False
        for i, s in enumerate(t.get('steps') or [], 1):
            lab = re.search(r'\[MUTATION:([a-z_]+)\]', s, re.I)
            label = lab.group(1).lower() if lab else None
            targets = ' '.join(a or b2 for a, b2 in quoted_targets(s))
            eng, word = classify(targets, kw) if targets else (None, None)
            nav = bool(NAV_RX.search(s))  # langkah navigasi ("Buka menu …"): di plan dideklarasikan sebagai navigation
            if nav:
                eng = None
            if eng and not label:
                warns.append(f'{tid} langkah {i}: tombol "{word}" diklasifikasi engine sebagai {eng} tetapi tanpa [MUTATION:…].')
            if eng and label and label in RISK and RISK.index(eng) < RISK.index(label):
                warns.append(f'{tid} langkah {i}: label {label} lebih ringan dari klasifikasi engine {eng} ("{word}").')
            if label in ('update', 'delete', 'state_change') and not TAG_RX.search(s):
                warns.append(f'{tid} langkah {i}: {label} tanpa nama data/TAG — engine hanya mengizinkan data ber-TAG atau yang disebut.')
            if label == 'external' or eng == 'external':
                ext = True
            if MANUAL_RE.search(s):
                manual = True
        if ext:
            txt = ' '.join([t.get('test_data') or ''] + (t.get('steps') or []) + (t.get('precondition') or []))
            if not re.search(r'\{\{\s*secret:', txt):
                warns.append(f'{tid}: langkah external tanpa penerima {{{{secret:…}}}} — engine memblokir external bila penerima di layar tidak ada di QA_TEST_RECIPIENTS. Bila langkahnya mengirim ke sistem luar tanpa penerima orang (mis. template ke Meta), pakai [MUTATION:create] + field Integrasi.')
            if str(t.get('integrasi', '')).strip() in ('', '—', '-'):
                warns.append(f'{tid}: langkah external tetapi field Integrasi kosong.')
        if manual and str(t.get('mode', '')).strip().lower() == 'auto':
            warns.append(f'{tid}: ada langkah manual (OTP/pesan) tetapi Mode auto — hasil maksimal PASSED (LOW CONFIDENCE).')
        for pf in platforms_of(t):
            if pf not in ('web', 'android', 'ios', 'api', 'db'):
                warns.append(f'{tid}: platform "{pf}" tidak dikenal.')
    return errs, warns, len(tcs)


def main(a):
    if '--keywords' in a:
        for cat, words in keywords():
            print(f'{cat:<13} ' + ', '.join(words))
        return 0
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
        print(f'Self-check {n} TC terhadap kontrak eksekutor: {len(errs)} error, {len(warns)} peringatan.')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
