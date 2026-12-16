#!/usr/bin/env python3
"""Pemeriksa kemampuan lingkungan eksekusi — hanya NAMA & STATUS, nilai rahasia tidak pernah ditampilkan.

  python3 scripts/qa_env_check.py [--need web,android,db] [--alias <ALIAS>] [--json]

Memeriksa: Python (PyYAML, openpyxl), Node & modul MCP, Chrome + port CDP 9222, adb + perangkat, Appium (4723),
binary database-qa, key wajib di .secrets/<ALIAS>.env (URL, akun per role di project.yaml, DB_<FUNGSI>_*, penerima uji).
--need: exit 1 bila kemampuan yang dibutuhkan untuk platform itu tidak tersedia.
"""
import glob, json, os, re, shutil, socket, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
import qa_paths  # noqa: E402

PLACEHOLDER = re.compile(r'^(|<.*>|changeme|xxx+|your[-_].*|.*example\.com.*)$', re.I)
CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
          '/usr/bin/chromium-browser', r'C:\Program Files\Google\Chrome\Application\chrome.exe']


def port_open(port, host='127.0.0.1'):
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def env_keys(path):
    """{KEY: terisi?} — nilai dibaca hanya untuk menilai terisi/placeholder, tidak dikembalikan."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    for line in open(path, encoding='utf-8', errors='ignore'):
        m = re.match(r'\s*([A-Z][A-Z0-9_]*)\s*=\s*(.*)$', line)
        if m:
            out[m.group(1)] = not PLACEHOLDER.match(m.group(2).strip().strip('"\''))
    return out


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=8).stdout
    except Exception:  # noqa: BLE001
        return ''


def checks(alias=None):
    R = []  # (platform, nama, ok, catatan)
    def add(pf, n, ok, note=''):
        R.append({'platform': pf, 'check': n, 'ok': bool(ok), 'note': note if (not ok or not str(note).startswith(('npm ', 'pip '))) else ''})
    for mod in ('yaml', 'openpyxl'):
        try:
            __import__(mod); add('semua', f'python: {mod}', True)
        except ImportError:
            add('semua', f'python: {mod}', False, 'pip install -r requirements.txt')
    node = shutil.which('node'); add('semua', 'node', node, run(['node', '--version']).strip() if node else 'tidak ditemukan')
    add('web', 'mcp/browser-qa node_modules (playwright)', os.path.isdir(os.path.join(ROOT, 'mcp', 'browser-qa', 'node_modules', 'playwright')),
        'npm install di mcp/browser-qa')
    chrome = next((c for c in CHROME if os.path.exists(c)), None) or shutil.which('google-chrome') or shutil.which('chromium')
    add('web', 'Chrome terpasang', chrome, '' if chrome else 'tidak ditemukan di lokasi umum')
    add('web', 'CDP port 9222', port_open(9222), 'aktif' if port_open(9222) else 'belum aktif (dibuka oleh qa_init_browser)')
    adb = shutil.which('adb')
    devs = [l for l in run(['adb', 'devices']).splitlines()[1:] if l.strip().endswith('device')] if adb else []
    add('android', 'adb', adb, '' if adb else 'Android platform-tools belum terpasang')
    add('android', 'perangkat terhubung', devs, f'{len(devs)} perangkat')
    add('android', 'Appium port 4723', port_open(4723), '' if port_open(4723) else 'jalankan appium')
    add('android', 'mcp/mobile-qa node_modules', os.path.isdir(os.path.join(ROOT, 'mcp', 'mobile-qa', 'node_modules')), '')
    dbbin = os.path.join(ROOT, 'mcp', 'database-qa', 'bin', 'postgres-mcp-go')
    add('db', 'binary database-qa', os.path.exists(dbbin), '' if os.path.exists(dbbin) else 'npm run mcp:db:build')
    alias = alias or qa_paths.active_alias()
    sec = qa_paths.secrets_file(alias) if alias else None
    add('semua', 'profil aktif', alias, alias or 'QA_ACTIVE_PROFILE belum diset')
    add('semua', 'file rahasia profil', sec and os.path.exists(sec), f'.secrets/{alias}.env' if alias else '')
    keys = env_keys(sec)
    pdir = qa_paths.project_dir(alias) if alias else None
    proj = {}
    if pdir and os.path.exists(os.path.join(pdir, 'project.yaml')):
        import yaml
        proj = yaml.safe_load(open(os.path.join(pdir, 'project.yaml'), encoding='utf-8')) or {}
    urls = [k for k in keys if re.search(r'URL', k)]
    add('web', 'key URL target', any(keys[k] for k in urls), ', '.join(sorted(urls)[:4]) or 'tidak ada key *URL*')
    for role, spec in (proj.get('roles') or {}).items():
        accs = (spec or {}).get('accounts') or []
        for acc in accs:
            ok_ = keys.get(f'USER_{acc}') and keys.get(f'PASS_{acc}')
            add('semua', f'akun {role} ({acc})', ok_, '' if ok_ else f'USER_{acc}/PASS_{acc} belum ada atau masih placeholder')
        if not accs:
            add('semua', f'akun {role}', False, 'project.yaml › roles.accounts kosong')
    for i, (name, db) in enumerate((proj.get('databases') or {}).items(), 1):
        pre = (db or {}).get('prefix', '')
        have = [k for k in keys if pre and k.startswith(pre + '_') and keys[k]]
        slot = f' -> MCP database-qa-{i}' if i <= 3 else ' -> tidak punya server MCP (maks 3 slot)'
        add('db', f'database {name} ({pre}_*){slot}', have and i <= 3, f'{len(have)} key terisi')
    rec = [k for k in ('QA_TEST_RECIPIENT_ALLOWLIST', 'QA_TEST_RECIPIENTS') if keys.get(k)]
    add('semua', 'penerima uji (TC external)', rec, ', '.join(rec) or 'belum ada — TC external akan diblokir engine')
    return R


NEED = {'web': ['python: yaml', 'node', 'mcp/browser-qa node_modules (playwright)', 'Chrome terpasang', 'key URL target', 'file rahasia profil'],
        'android': ['python: yaml', 'node', 'adb', 'perangkat terhubung', 'Appium port 4723', 'mcp/mobile-qa node_modules', 'file rahasia profil'],
        'db': ['binary database-qa', 'file rahasia profil']}


def main(a):
    alias = a[a.index('--alias') + 1] if '--alias' in a else None
    R = checks(alias)
    need = [x for x in (a[a.index('--need') + 1].split(',') if '--need' in a else []) if x]
    missing = [r['check'] for p in need for r in R if r['check'] in NEED.get(p, []) and not r['ok']]
    if '--json' in a:
        print(json.dumps({'checks': R, 'need': need, 'missing': missing}, ensure_ascii=False, indent=2))
    else:
        for r in R:
            print(f"{'OK   ' if r['ok'] else 'KURANG'} [{r['platform']:<7}] {r['check']:<44} {r['note']}")
        if need:
            print(('Siap untuk ' + ', '.join(need)) if not missing else ('Belum siap untuk ' + ', '.join(need) + ': ' + ', '.join(missing)))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
