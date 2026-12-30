#!/usr/bin/env python3
"""
qa_feature — titik masuk M0 Intake: tahu profil aktif & folder kerja fitur (Pondasi D4).

  python3 scripts/qa_feature.py where                 # profil aktif, lokasi profil, rahasia, work
  python3 scripts/qa_feature.py list                  # fitur yang terdaftar di profil aktif
  python3 scripts/qa_feature.py init <nama-fitur> [--depth lite|standard|full]
        # buat projects/<slug>/features/<fitur>/ + <prefix>_<fitur>_00-scope.md + runs/index.json (kedalaman default: standard)
  python3 scripts/qa_feature.py rename-artifacts <fitur> [--apply] [--undo <manifest>]
        # ubah nama artefak lama (00-scope.md ...) -> <prefix>_<fitur>_<nama> (D-028). Tanpa --apply = dry-run.
Opsi: --alias <ALIAS> untuk profil selain QA_ACTIVE_PROFILE.
Nama fitur dinormalisasi menjadi slug (huruf kecil, tanda hubung) dan tidak boleh memuat nama aplikasi.
"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
import qa_paths  # noqa: E402
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

def active_alias(argv):
    if '--alias' in argv:
        return argv[argv.index('--alias') + 1]
    alias = os.environ.get('QA_ACTIVE_PROFILE', '')
    envf = qa_paths.env_file()
    if not alias and os.path.exists(envf):
        for line in open(envf, encoding='utf-8'):
            if line.strip().startswith('QA_ACTIVE_PROFILE='):
                alias = line.split('=', 1)[1].strip().strip('"\'')
    return alias or None

def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def runner_name():
    try:
        return subprocess.run(['git', 'config', 'user.name'], capture_output=True, text=True, cwd=ROOT).stdout.strip() or 'QA'
    except Exception:
        return 'QA'

def rename_artifacts(argv, work):
    """Migrasi nama artefak lama -> berprefiks. Dry-run default; --apply menulis manifest di .backup/ untuk --undo."""
    import shutil
    from datetime import datetime
    if '--undo' in argv:
        man = argv[argv.index('--undo') + 1]
        rows = [l.rstrip('\n').split('\t') for l in open(man, encoding='utf-8')][1:]
        for kind, a, b in reversed(rows):
            if kind == 'mv' and os.path.exists(b) and not os.path.exists(a):
                os.rename(b, a); print('kembali', os.path.relpath(a, ROOT))
            elif kind == 'edit' and os.path.exists(b):
                shutil.copy2(b, a); print('pulihkan', os.path.relpath(a, ROOT))
        return 0
    if len(argv) < 2 or argv[1].startswith('--'):
        print('Usage: qa_feature.py rename-artifacts <fitur> [--apply] | --undo <manifest>'); return 1
    fd = argv[1] if os.path.isdir(argv[1]) else os.path.join(work or '', argv[1])
    fd = os.path.abspath(fd)
    if not os.path.isdir(fd):
        print('Fitur tidak ditemukan:', fd); return 1
    moves = []
    for key, base in qa_paths.PATHS['artifacts'].items():
        old, new = os.path.join(fd, base), os.path.join(fd, qa_paths.prefixed(fd, base))
        if os.path.exists(old) and not os.path.exists(new):
            moves.append((old, new))
    apply = '--apply' in argv
    rel = lambda p: os.path.relpath(p, qa_paths.DATA_ROOT)
    for a, b in moves:
        print(('mv ' if apply else '(dry-run) ') + f'{rel(a)}  ->  {os.path.basename(b)}')
    # file yang memuat path lama (index run, plan, scope) -> path baru; plan berubah = persetujuan perlu diulang
    refs = [os.path.join(fd, 'runs', 'index.json')] + sorted(os.path.join(fd, 'plans', f) for f in os.listdir(os.path.join(fd, 'plans'))
                                                             if f.endswith('.json') and not f.endswith(('.approval.json', '.approved.json'))) if os.path.isdir(os.path.join(fd, 'plans')) else [os.path.join(fd, 'runs', 'index.json')]
    edits = []
    for f in refs:
        if not os.path.isfile(f):
            continue
        s = open(f, encoding='utf-8').read(); s2 = s
        for a, b in moves:
            s2 = s2.replace(rel(a), rel(b))
        if s2 != s:
            edits.append((f, s2)); print(('ubah ' if apply else '(dry-run) ubah ') + rel(f) + (' — plan berubah: setujui ulang' if '/plans/' in f else ''))
    if not moves:
        print('Tidak ada artefak bernama lama.'); return 0
    if not apply:
        print(f'{len(moves)} file akan diganti nama, {len(edits)} file rujukan diperbarui. Jalankan dengan --apply.'); return 0
    ts = datetime.now().strftime('%Y%m%d_%H%M%S'); bdir = os.path.join(qa_paths.DATA_ROOT, '.backup', f'rename-{os.path.basename(fd)}-{ts}')
    os.makedirs(bdir, exist_ok=True); man = os.path.join(bdir, 'manifest.tsv'); rows = []
    for f, s2 in edits:
        bk = os.path.join(bdir, os.path.basename(os.path.dirname(f)) + '__' + os.path.basename(f)); shutil.copy2(f, bk)
        open(f, 'w', encoding='utf-8').write(s2); rows.append(('edit', f, bk))
    for a, b in moves:
        os.rename(a, b); rows.append(('mv', a, b))
    with open(man, 'w', encoding='utf-8') as m:
        m.write('jenis\tlama\tbaru_atau_cadangan\n'); m.writelines(f'{k}\t{a}\t{b}\n' for k, a, b in rows)
    print(f'Selesai. Batalkan dengan: python3 scripts/qa_feature.py rename-artifacts --undo {os.path.relpath(man, ROOT)}'); return 0


def main(argv):
    cmd = argv[0] if argv else 'where'
    alias = active_alias(argv)
    if not alias:
        print('Profil aktif belum diset. Isi QA_ACTIVE_PROFILE=<ALIAS> di .env (lihat projects/README.md).'); return 1
    prof, sec, work = qa_paths.project_dir(alias), qa_paths.secrets_file(alias), qa_paths.features_dir(alias)
    if cmd == 'where':
        print(json.dumps({'alias': alias, 'project': os.path.relpath(prof, ROOT), 'project_exists': os.path.isdir(prof),
                          'profile': os.path.relpath(prof, ROOT), 'profile_exists': os.path.isdir(prof),
                          'secrets_file_exists': os.path.isfile(sec), 'features': os.path.relpath(work, ROOT), 'work': os.path.relpath(work, ROOT)}, indent=2)); return 0
    if cmd == 'list':
        feats = sorted(d for d in os.listdir(work) if os.path.isdir(os.path.join(work, d)) and not d.startswith(('_', '.'))) if os.path.isdir(work) else []  # _audit dll. bukan fitur
        for f in feats:
            fd = os.path.join(work, f)
            print(f'{f}\t' + ' '.join(os.path.basename(qa_paths.artifact(fd, k)) for k in ('scope', 'analysis', 'testcases_md', 'exec_plan_md') if os.path.exists(qa_paths.artifact(fd, k))))
        return 0
    if cmd == 'init':
        if len(argv) < 2 or argv[1].startswith('--'):
            print('Usage: qa_feature.py init <nama-fitur> [--depth lite|standard|full]'); return 1
        depth = (argv[argv.index('--depth') + 1] if '--depth' in argv else 'standard').lower()
        if depth not in ('lite', 'standard', 'full'):
            print('--depth harus lite, standard, atau full'); return 1
        f = slug(argv[1]); d = os.path.join(work, f)
        for sub in ('00-source', 'runs', 'reports', 'plans', os.path.join('test-data', 'files')):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        scope = qa_paths.artifact(d, 'scope')
        if not os.path.exists(scope):
            tpl = open(os.path.join(qa_paths.path('feature_template'), '00-scope.md'), encoding='utf-8').read()
            tpl = tpl.replace('{{feature}}', f).replace('{{alias}}', alias).replace('{{date}}', date.today().isoformat()).replace('{{runner}}', runner_name()).replace('{{depth}}', depth.title())
            open(scope, 'w', encoding='utf-8').write(tpl)
        ov = os.path.join(d, 'test-data', 'sets.yaml')
        if not os.path.exists(ov):
            open(ov, 'w', encoding='utf-8').write('# Data uji KHUSUS fitur ini (overlay di atas projects/<slug>/data/sets.yaml; nilai di sini menang).\n'
                                                 '# Data lintas fitur / yang dirujuk selector registry tetap di sets.yaml project. Tanpa PII asli; orang/nomor -> .secrets.\nstaging:\n')
        idx = os.path.join(d, 'runs', 'index.json')
        if not os.path.exists(idx):
            json.dump({'alias': alias, 'feature': f, 'runs': []}, open(idx, 'w'), indent=2)
        print(f'Fitur siap: {os.path.relpath(d, ROOT)} (kedalaman {depth.title()}; run & laporan baru otomatis masuk ke sini)'); return 0
    if cmd == 'rename-artifacts':
        return rename_artifacts(argv, work)
    print(__doc__); return 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
