#!/usr/bin/env python3
"""
QA Guard Scan — penjaga commit agnostik (P8 Pondasi Workflow).

Menolak commit yang memuat:
  1. Nilai rahasia: setiap nilai di .env, .secrets/*.env, mcp/database-qa/.env.docker
  2. Istilah terlarang lokal: .secrets/denylist.txt (identitas aplikasi/organisasi/data uji) dan identitas setiap project
     lokal yang dibaca otomatis dari projects/<slug>/project.yaml (slug, display_name, live_app, detect_keywords yang memuat
     nama produk atau package) — penjaga agnostik: kode/skill/standar yang di-commit tidak boleh menyebut aplikasi tertentu
  3. Pola rahasia umum: private key, token cloud, JWT, password berisi nilai
  4. Email dengan domain di luar allowlist contoh
  5. Path terlarang: rahasia, profil aplikasi, artefak kerja, evidence, build

Daftar istilah & nilai sengaja TIDAK ditulis di file ini agar skrip tetap agnostik.

Usage:
  python3 scripts/qa_guard_scan.py --staged        # dipakai pre-commit hook
  python3 scripts/qa_guard_scan.py --all           # semua file yang di-track
  python3 scripts/qa_guard_scan.py <path> [...]    # file tertentu
Exit code 1 bila ada temuan.
"""
import os, re, subprocess, sys

ROOT = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True).stdout.strip() or os.getcwd()

FORBIDDEN_PATHS = [
    r'(^|/)\.env$', r'(^|/)\.env\.(?!example$|docker\.example$)[^/]+$', r'(^|/)\.secrets/', r'(^|/)\.backup/',
    # projects/: hanya template, README, dan _registry contoh yang boleh di-commit; folder project (nama produk, data, run) lokal
    r'^projects/(?!_template/|README\.md$|_registry\.example\.yaml$)[^/]+',
    r'^runner-skill/(browser|mobile)-execution/_unassigned-runs/(?!\.gitkeep$)', r'^runner-skill/mobile-execution/system-knowledge/',
    r'^runner-skill/doc-analyzer/inbox/(?!\.gitkeep$)', r'^runner-skill/doc-analyzer/master-context/(?!\.gitkeep$|README\.md$)',
    r'^runner-skill/testcase-support/fixtures/(?!README\.md$|\.gitkeep$|qa_sample_)',
    # nama lama (sebelum restrukturisasi 2026-12-01) tetap dijaga bila folder dibuat ulang
    r'^profiles/(?!_template/)[^/]+/', r'^work/(?!\.gitkeep$|README\.md$)',
    r'(^|/)automate-result/(?!\.gitkeep$)', r'(^|/)probe-results?/(?!\.gitkeep$)', r'(^|/)build-apk/(?!\.gitkeep$)', r'(^|/)builds/(?!\.gitkeep$)',
    r'(^|/)result-testcase/(?!\.gitkeep$)', r'(^|/)adhoc-document/(?!\.gitkeep$)', r'(^|/)otherTasks/(?!\.gitkeep$)',
    r'(^|/)strukturmenu/.*\.(png|jpe?g|json|md|xml)$', r'(^|/)testcase-support/.*\.(xlsx|docx)$',
    r'\.(apk|aab|ipa|mp4|mov|har)$', r'_logcat\.txt$', r'(^|/)mutation_ledger\.jsonl$',
]
ALLOWED_EMAIL_DOMAINS = {'example.com', 'example.org', 'example.net', 'contoh.com', 'domain.com', 'test.com', 'mail.com', 'anthropic.com', 'users.noreply.github.com'}
GENERIC = [
    ('private-key', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')),
    ('aws-key', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('github-token', re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}\b')),
    ('jwt', re.compile(r'\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b')),
    ('env-secret', re.compile(r'^\s*[A-Z0-9_]*(PASS|PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)[A-Z0-9_]*\s*=\s*["\']?(?!["\']|\s*$|your[-_]|xxx|\*{3}|<|\$\{)[^\s"\']{6,}')),
    ('literal-secret', re.compile(r'(?i)\b(password|passwd|pwd|secret|token|api_?key)\b\s*[:=]\s*["\'](?!your[-_]|xxx|\*{3}|<|\$\{|example)[^"\'\s]{6,}["\']')),
]
EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b')
NON_SECRET_KEYS = {'QA_ACTIVE_PROFILE', 'QA_DATA_TAG_PREFIX', 'QA_DEFAULT_MOBILE_ROLE', 'QA_MUTATION_MODE', 'QA_REQUIRE_DATA_TAG',
                   'QA_TAG_CONTEXT_WINDOW', 'QA_FINANCIAL_SANDBOX', 'QA_ALLOW_ANCHORED_COORDINATE_MUTATION', 'E2E_ENV', 'MOBILE_QUIET_NOTIFICATIONS',
                   # kunci kebijakan guard (nilai enum/angka, bukan rahasia) — mis. dialog/enforce/observe memicu temuan palsu
                   'QA_APPROVAL_CHANNEL', 'QA_APPROVAL_TIMEOUT_SEC', 'QA_PLAN_APPROVAL_TTL_HOURS', 'QA_NETWORK_GUARD', 'QA_NETWORK_GUARD_POST',
                   'QA_NETWORK_MUTATION_WINDOW_MS', 'QA_MUTATION_MAX', 'QA_RESOURCE_ID_KEYS', 'QA_ALLOW_MODE_WITHOUT_PLAN'}
PLACEHOLDER = re.compile(r'(?i)^(x+|\*+|your[-_].*|example.*|changeme|placeholder|true|false|safe|full|full_external|off|staging|delete,update|\d{1,5}|https?://(staging\.)?example\.com.*)$')

def read_env_values():
    vals = set()
    files = [os.path.join(ROOT, '.env'), os.path.join(ROOT, 'mcp/database-qa', '.env.docker')]
    sd = os.path.join(ROOT, '.secrets')
    if os.path.isdir(sd):
        files += [os.path.join(sd, f) for f in os.listdir(sd) if f.endswith('.env')]
    for f in files:
        if not os.path.isfile(f):
            continue
        for line in open(f, encoding='utf-8', errors='ignore'):
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            k, v = k.strip(), v.strip().strip('"\'')
            if k in NON_SECRET_KEYS or k.endswith('_PORT'):
                continue
            if len(v) >= 6 and not PLACEHOLDER.match(v):
                vals.add(v)
    return vals

def secret_matchers(vals):
    """[(nilai, fungsi cocok)]. Nilai pendek (<8) atau numerik saja dicocokkan sebagai TOKEN UTUH agar nomor/angka
    dummy di kode tidak dianggap bocor (mis. PIN 6 digit di dalam nomor telepon contoh); nilai lain dicocokkan substring."""
    out = []
    for v in vals:
        if len(v) < 8 or v.isdigit():
            rx = re.compile(r'(?<![0-9A-Za-z])' + re.escape(v) + r'(?![0-9A-Za-z])')
            out.append((v, lambda line, rx=rx: rx.search(line) is not None))
        else:
            out.append((v, lambda line, v=v: v in line))
    return out

def read_generic_terms():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib', 'guard_generic_terms.txt')
    if not os.path.isfile(p):
        return set()
    return {l.strip().lower() for l in open(p, encoding='utf-8') if l.strip() and not l.startswith('#')}

def filter_testdata(vals, generic):
    """Buang nilai TC lokal yang hampir pasti generik: satu kata < 8 karakter, atau istilah UI umum."""
    out = set()
    for v in vals:
        if (' ' not in v and len(v) < 8) or v.lower() in generic:
            continue
        out.add(v)
    return out

def read_denylist():
    p = os.path.join(ROOT, '.secrets', 'denylist.txt')
    if not os.path.isfile(p):
        return []
    return [l.strip().lower() for l in open(p, encoding='utf-8') if l.strip() and not l.startswith('#')]

COMMON_WORDS = {'customer', 'dashboard', 'admin', 'portal', 'mobile', 'service', 'simulasi', 'chat', 'apps', 'aplikasi', 'website',
                'store', 'shop', 'seller', 'merchant', 'partner', 'internal', 'staging', 'project', 'produk', 'sample', 'contoh'}


def read_project_identity():
    """Istilah identitas project lokal dari projects/*/project.yaml (selain _template): slug, display_name, live_app,
    detect_keywords yang memuat package (ada titik) atau token khas nama produk (≥5 huruf, bukan kata umum)."""
    terms = set()
    base = os.path.join(ROOT, 'projects')
    for slug in (sorted(os.listdir(base)) if os.path.isdir(base) else []):
        f = os.path.join(base, slug, 'project.yaml')
        if slug.startswith(('_', '.')) or not os.path.isfile(f):
            continue
        try:
            import yaml
            y = yaml.safe_load(open(f, encoding='utf-8')) or {}
        except Exception:  # noqa: BLE001
            continue
        name = str(y.get('display_name') or '').strip()
        for v in (y.get('slug') or slug, name):
            if v and len(v) >= 5 and not v.startswith('<'):
                terms.add(str(v).lower())
        ident = {w.lower() for w in re.findall(r'[A-Za-z][A-Za-z0-9]{4,}', f'{name} {slug}') if w.lower() not in COMMON_WORDS}
        ident = {w for w in ident if not any(w != o and o in w for o in ident)} or ident  # buang gabungan (slug) bila tokennya ada
        for s in (y.get('surfaces') or {}).values():
            if isinstance(s, dict) and s.get('live_app'):
                terms.add(str(s['live_app']).lower())
        for k in y.get('detect_keywords') or []:
            k = str(k).strip().lower()
            if '.' in k or any(re.search(r'\b' + re.escape(w) + r'\b', k) for w in ident):
                terms.add(k)
        terms |= {w for w in ident if re.search(r'\b' + re.escape(w) + r'\b', ' '.join(map(str, y.get('detect_keywords') or [])).lower())}
    return sorted(terms)


def read_work_testdata():
    """Nilai dalam kutip dari TC lokal (projects/*/features/**/02-testcases.md): nama/nomor/opsi uji milik aplikasi.
    Dipakai sebagai PERINGATAN (tidak menolak commit) karena sebagian bisa berupa kata UI generik."""
    vals = set()
    wd = os.path.join(ROOT, 'projects')
    for base, _, files in os.walk(wd):
        if '/features/' not in base.replace(os.sep, '/') + '/':
            continue
        for fn in files:
            if fn.endswith('.md') and 'testcase' in fn.lower():
                try:
                    txt = open(os.path.join(base, fn), encoding='utf-8', errors='ignore').read()
                except OSError:
                    continue
                for m in re.finditer(r'["\u201c]([^"\u201c\u201d\n]{4,80})["\u201d]', txt):
                    v = m.group(1).strip()
                    if v and not v.startswith(('{{', 'http')):
                        vals.add(v)
    return vals

def added_lines(path):
    r = subprocess.run(['git', 'diff', '--cached', '-U0', '--', path], capture_output=True, text=True, cwd=ROOT).stdout
    return [l[1:] for l in r.splitlines() if l.startswith('+') and not l.startswith('+++')]

def mask(s):
    s = str(s)
    return (s[:2] + '***' + s[-1:]) if len(s) > 4 else '***'

def file_list(args):
    if '--staged' in args:
        out = subprocess.run(['git', 'diff', '--cached', '--name-only', '--diff-filter=ACMR'], capture_output=True, text=True, cwd=ROOT).stdout
        return [l for l in out.splitlines() if l]
    if '--all' in args:
        out = subprocess.run(['git', 'ls-files'], capture_output=True, text=True, cwd=ROOT).stdout
        return [l for l in out.splitlines() if l]
    return [a for a in args if not a.startswith('--')]

def content_of(path, staged):
    if staged:
        r = subprocess.run(['git', 'show', f':{path}'], capture_output=True, cwd=ROOT)
        data = r.stdout
    else:
        try:
            data = open(os.path.join(ROOT, path), 'rb').read()
        except OSError:
            return None
    if b'\0' in data[:8000]:
        return None  # binary: diperiksa lewat path saja
    return data.decode('utf-8', errors='ignore')

def main(args):
    staged = '--staged' in args
    files = file_list(args)
    secrets, deny = secret_matchers(read_env_values()), read_denylist() + read_project_identity()
    findings = []
    for f in files:
        rel = f.replace('\\', '/')
        for pat in FORBIDDEN_PATHS:
            if re.search(pat, rel):
                findings.append((rel, 0, 'forbidden-path', pat))
                break
        text = content_of(rel, staged)
        if text is None:
            continue
        low = text.lower()
        for i, line in enumerate(text.splitlines(), 1):
            l = line.lower()
            for v, hit in secrets:
                if hit(line):
                    findings.append((rel, i, 'secret-value', mask(v)))
            for t in deny:
                if t in l:
                    findings.append((rel, i, 'denylist-term', mask(t)))
            for name, rx in GENERIC:
                if rx.search(line):
                    findings.append((rel, i, name, mask(rx.search(line).group(0))))
            for m in (EMAIL.finditer(line) if not rel.endswith(('package-lock.json', 'yarn.lock', 'go.sum')) else []):
                dom = m.group(0).split('@', 1)[1].lower()
                if dom not in ALLOWED_EMAIL_DOMAINS and not re.search(r'(^|\.)example\.(com|org|net|internal)$|\.example$|\.invalid$|\.test$', dom):
                    findings.append((rel, i, 'email', mask(m.group(0))))
    # Peringatan: data uji dari TC lokal muncul di baris yang baru ditambahkan (tidak menolak commit)
    if staged:
        tdata = filter_testdata(read_work_testdata(), read_generic_terms())
        warns = []
        for f in files:
            if re.match(r'^(work|projects)/', f):
                continue
            for line in added_lines(f):
                for v in tdata:
                    if re.search(r'(?<![\w])' + re.escape(v) + r'(?![\w])', line):
                        warns.append((f, mask(v)))
        if warns:
            print(f'[QA GUARD] PERINGATAN: {len(set(warns))} nilai dari TC lokal (data uji/label aplikasi) muncul di baris baru:')
            uniq = sorted(set(warns))
            for f, v in uniq[:20]:
                print(f'  {f}  {v}')
            if len(uniq) > 20:
                print(f'  … dan {len(uniq) - 20} lainnya')
            print('  Bila itu data uji/nama aplikasi, ganti dengan contoh generik sebelum push (tambahkan ke .secrets/denylist.txt agar diblokir).')
    if findings:
        print(f'[QA GUARD] DITOLAK: {len(findings)} temuan pada {len({x[0] for x in findings})} file.')
        for f, i, kind, val in findings[:200]:
            print(f'  {f}:{i}  {kind}  {val}')
        print('Perbaiki (ganti dengan alias/placeholder, pindahkan ke profil/work lokal) lalu ulangi.')
        return 1
    print(f'[QA GUARD] OK: {len(files)} file diperiksa, tidak ada rahasia/data aplikasi.')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
