#!/usr/bin/env python3
"""Self-check test case terhadap kontrak eksekutor (standards/executor-contract.md) — dijalankan saat TC dibuat.

  python3 scripts/qa_tc_selfcheck.py <02-testcases.md> [--json]
  python3 scripts/qa_tc_selfcheck.py --keywords          # kata kunci mutasi engine (dibaca dari policy.js)

Error (exit 1): role tidak dikenal di project.yaml; Depends on ke ID yang tidak ada.
Peringatan: label [MUTATION] lebih ringan dari klasifikasi engine; langkah bermutasi tanpa label; update/delete tanpa nama data
atau TAG; external tanpa penerima {{secret:…}} atau tanpa Integrasi; langkah manual dengan Mode auto; Blocked by berformat
yang tidak dikenali parser; alias role yang menjadi awalan role lain tanpa platform_accounts; `Resources` lebih kecil dari langkah
yang memakai kuota (penanda [USES:<jenis>] / [USES:<jenis>x2] di langkah atau precondition, dan kata kunci per jenis di
resources.yaml › kinds.<jenis>.step_keywords milik project); langkah memanipulasi request di TC yang dijalankan runner UI. Hanya membaca.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse, roles_of, depends_of  # noqa: E402
from exec_plan import MANUAL_RE, read_yaml, platforms_of, parse_resources  # noqa: E402

POLICY = os.path.join(ROOT, 'mcp', 'browser-qa', 'src', 'policy.js')
RISK = ['financial', 'session_end', 'external', 'delete', 'update', 'state_change', 'create']  # urutan policy.js
BLOCK_OK = re.compile(r'^(—|-|–|none|tidak ada)$|\bbinding\s+layer\b|\bbinding\s+(android|ios|mobile)\s+saja\b|^Q-\d+$|^assumption$|^data\b', re.I)
USES_RX = re.compile(r'\[USES:([\w.-]+)(?:\s*[x×*]\s*(\d+))?\]', re.I)
REF_RX = re.compile(r'\bseperti\s+([A-Z]{2,}(?:-[A-Z0-9]+)+-\d{3}[A-Z]?)\b')
# istilah QA umum (bukan nama aplikasi) untuk langkah yang mengubah/mengirim ulang request — tidak bisa dikerjakan runner UI
REQ_RX = re.compile(r'\bpayload\b|\breplay\b|kirim\s+ulang\s+(permintaan|request)|\bintercept|panel\s+network|\bcurl\b|\bpostman\b|'
                    r'(ubah|ganti|manipulasi)\s+\S+(\s+\S+)?\s+(di|pada)\s+(payload|request|header)', re.I)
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


def usage_of(tc, kinds, by_id, seen=None):
    """{jenis: (jumlah, [langkah])} dari penanda [USES:x] (langkah & precondition), kata kunci kinds.<x>.step_keywords di langkah,
    dan langkah "seperti <ID TC lain>" (pemakaian TC itu ikut dihitung)."""
    seen = (seen or set()) | {tc['id']}; out = {}
    def add(k, n, where):
        c, w = out.get(k, (0, [])); out[k] = (c + n, w + [where])
    for i, s in enumerate(tc.get('steps') or [], 1):
        marks = USES_RX.findall(s)
        for k, n in marks:
            add(k.lower(), int(n or 1), f'langkah {i}')
        marked = {k.lower() for k, _ in marks}
        refs = [r for r in REF_RX.findall(s) if r in by_id and r not in seen]
        for k, spec in ({} if refs else kinds).items():  # langkah "seperti <TC>" dihitung dari TC rujukan, bukan kata kunci
            if k in marked:
                continue
            kws = (spec or {}).get('step_keywords') or []
            if any(re.search(x, s, re.I) for x in kws):
                add(k, 1, f'langkah {i}')
        for ref in REF_RX.findall(s):
            if ref in by_id and ref not in seen:
                for k, (n, _) in usage_of(by_id[ref], kinds, by_id, seen).items():
                    add(k, n, f'langkah {i} (seperti {ref})')
    for p in tc.get('precondition') or []:
        for k, n in USES_RX.findall(p):
            add(k.lower(), int(n or 1), 'precondition')
    return out


def check(md_path):
    tcs = parse(open(md_path, encoding='utf-8').read())
    fdir = os.path.dirname(os.path.abspath(md_path))
    project = read_yaml(os.path.join(os.path.dirname(os.path.dirname(fdir)), 'project.yaml'))
    roles = set((project.get('roles') or {}).keys())
    pa = project.get('platform_accounts') or {}
    kw = keywords(); ids = {t['id'] for t in tcs}
    kinds = (read_yaml(os.path.join(os.path.dirname(os.path.dirname(fdir)), 'resources.yaml')).get('kinds') or {})
    by_id = {t['id']: t for t in tcs}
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
            warns.append(f'{tid}: ada langkah manual (OTP/pesan) tetapi Mode auto — gunakan Mode semi; tambahkan asersi sesudah langkah manual agar bisa PASSED (D-048).')
        mode = str(t.get('mode', '')).strip().lower()
        ui = [p for p in platforms_of(t) if p in ('web', 'android', 'ios')]
        req = [i for i, s in enumerate(t.get('steps') or [], 1) if REQ_RX.search(s)]
        if req and ui and mode != 'manual':
            warns.append(f'{tid} langkah {", ".join(map(str, req))}: memanipulasi/mengirim ulang request — runner UI ({"/".join(ui)}) tidak bisa '
                         'mengerjakannya. Set Mode: manual (dijalankan lewat lembar manual) atau pindahkan ke Platforms: api.')
        if kinds:
            declared = {}
            for k, n, _who in parse_resources(t.get('resources')):
                declared[k] = declared.get(k, 0) + n
            for k, (n, where) in usage_of(t, kinds, by_id).items():
                if k not in kinds:
                    warns.append(f'{tid}: penanda [USES:{k}] tidak ada di resources.yaml › kinds.'); continue
                if declared.get(k, 0) < n:
                    warns.append(f'{tid}: Resources {k}:{declared.get(k, 0):g} lebih kecil dari pemakaian di langkah ({n}: {", ".join(where)}) — '
                                 'hitung setiap submit yang memakai kuota, termasuk persiapan state.')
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
