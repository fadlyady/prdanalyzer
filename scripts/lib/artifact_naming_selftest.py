#!/usr/bin/env python3
"""Selftest penamaan artefak (D-028): artifact() membaca nama lama, init membuat nama baru, rename --apply lalu --undo kembali identik.
Semua data di QA_DATA_ROOT sementara."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
DROOT = tempfile.mkdtemp(prefix='qa-naming-'); os.environ['QA_DATA_ROOT'] = DROOT
sys.path.insert(0, HERE)
import qa_paths as Q  # noqa: E402
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)
def run(*a):
    return subprocess.run([sys.executable, *a], cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, 'QA_DATA_ROOT': DROOT, 'QA_ACTIVE_PROFILE': 'ZNAME'})
def digest(d):
    h = hashlib.sha256()
    for b, _, fs in sorted(os.walk(d)):
        for f in sorted(fs):
            p = os.path.join(b, f); h.update(os.path.relpath(p, d).encode()); h.update(open(p, 'rb').read())
    return h.hexdigest()
try:
    proj = os.path.join(DROOT, 'projects', 'contohproduk'); os.makedirs(proj)
    open(os.path.join(proj, 'project.yaml'), 'w').write('alias: ZNAME\nslug: contohproduk\n')
    lama = os.path.join(proj, 'features', 'fitur-lama'); os.makedirs(os.path.join(lama, 'runs')); os.makedirs(os.path.join(lama, 'plans'))
    for n in ('00-scope.md', '01-analysis.md', '02-testcases.md'):
        open(os.path.join(lama, n), 'w').write(f'# {n}\n')
    rel_tc = os.path.relpath(os.path.join(lama, '02-testcases.md'), DROOT)
    json.dump({'runs': [{'run_id': 'r1', 'path': 'x', 'testcases': rel_tc}]}, open(os.path.join(lama, 'runs', 'index.json'), 'w'))
    json.dump({'schema': 'qa-plan/v1', 'source': {'testcases': rel_tc}}, open(os.path.join(lama, 'plans', 'a.web.owner.plan.json'), 'w'))

    ok(os.path.basename(Q.artifact(lama, 'testcases_md')) == '02-testcases.md', 'fitur lama: artifact() membaca nama lama')
    ok(os.path.basename(Q.artifact(lama, 'exec_plan_xlsx')) == 'contohproduk_fitur-lama_03-execution-plan.xlsx', 'artefak belum ada: nama baru berprefiks slug')
    open(os.path.join(proj, 'project.yaml'), 'a').write('file_prefix: CP\n')
    ok(Q.prefixed(lama, '02-testcases.xlsx') == 'CP_fitur-lama_02-testcases.xlsx', 'file_prefix di project.yaml menimpa slug')
    open(os.path.join(proj, 'project.yaml'), 'w').write('alias: ZNAME\nslug: contohproduk\n')

    r = run('scripts/qa_feature.py', 'init', 'fitur-baru')
    ok(r.returncode == 0 and os.path.isfile(os.path.join(proj, 'features', 'fitur-baru', 'contohproduk_fitur-baru_00-scope.md')), 'init membuat scope bernama baru')

    before = digest(lama)
    r = run('scripts/qa_feature.py', 'rename-artifacts', lama)
    ok(r.returncode == 0 and '(dry-run)' in r.stdout and os.path.isfile(os.path.join(lama, '02-testcases.md')), 'rename tanpa --apply = dry-run, tidak mengubah apa pun')
    r = run('scripts/qa_feature.py', 'rename-artifacts', lama, '--apply')
    new_tc = os.path.join(lama, 'contohproduk_fitur-lama_02-testcases.md')
    ok(r.returncode == 0 and os.path.isfile(new_tc) and not os.path.exists(os.path.join(lama, '02-testcases.md')), 'rename --apply: nama baru')
    idx = open(os.path.join(lama, 'runs', 'index.json')).read(); plan = open(os.path.join(lama, 'plans', 'a.web.owner.plan.json')).read()
    ok('contohproduk_fitur-lama_02-testcases.md' in idx and 'contohproduk_fitur-lama_02-testcases.md' in plan, 'rujukan di index.json & plan ikut diperbarui')
    ok('setujui ulang' in r.stdout, 'plan yang berubah diberi peringatan persetujuan ulang')
    man = [l for l in r.stdout.split() if l.endswith('manifest.tsv')]
    r2 = run('scripts/qa_feature.py', 'rename-artifacts', '--undo', os.path.join(ROOT, man[0]) if man and not os.path.isabs(man[0]) else (man[0] if man else 'x'))
    shutil.rmtree(os.path.join(DROOT, '.backup'), ignore_errors=True)
    ok(r2.returncode == 0 and digest(lama) == before, 'undo mengembalikan folder identik (nama & isi)')
finally:
    shutil.rmtree(DROOT, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
