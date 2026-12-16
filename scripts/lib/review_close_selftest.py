#!/usr/bin/env python3
"""Selftest CS-34: qa_review --pending (run DRAFT terlihat, REVIEWED tidak) & konverter M7 menolak DRAFT kecuali --allow-draft."""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp(prefix='qa_review_close_')
env = {**os.environ, 'QA_DATA_ROOT': TMP, 'PYTHONDONTWRITEBYTECODE': '1'}
P = F = 0


def ok(c, m):
    global P, F
    print(('PASS  ' if c else 'FAIL  ') + m)
    P += bool(c); F += (not c)


def mkrun(name, status):
    d = os.path.join(TMP, 'projects', 'demo', 'features', 'fitur-x', 'runs', name)
    os.makedirs(d, exist_ok=True)
    json.dump({'review_status': status, 'run_validity': 'VALID',
               'roles': {'owner': [{'id': 'TC-1', 'status': 'FAILED'}, {'id': 'TC-2', 'status': 'PASSED'}]}},
              open(os.path.join(d, 'report_data.json'), 'w'))


mkrun('run_fitur-x_20261216_010101', 'DRAFT')
mkrun('run_fitur-x_20261216_020202', 'REVIEWED')
out = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_review.py'), '--pending'], capture_output=True, text=True, env=env).stdout
ok('run_fitur-x_20261216_010101' in out, '--pending menampilkan run DRAFT')
ok('run_fitur-x_20261216_020202' not in out, '--pending tidak menampilkan run REVIEWED')
ok('| 2 | 1 |' in out, '--pending menghitung TC & yang perlu dicek (FAILED/LOW/PARTIAL/BLOCKED)')
b = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_review.py'), '--pending', '--brief'], capture_output=True, text=True, env=env).stdout
ok(b.startswith('1 run belum direview'), '--brief satu baris untuk awal sesi')

S = os.path.join(ROOT, 'agents', 'skills', 'convert-with-calculation', 'scripts')
md = os.path.join(TMP, 'summary.md')
open(md, 'w').write('# Ringkasan\n\n**Verdict:** [DRAFT — belum semua run direview] NO-GO — 1 failed\n')
r = subprocess.run([sys.executable, os.path.join(S, 'md_to_pdf.py'), md, os.path.join(TMP, 'o.pdf'), '--no-calc'], capture_output=True, text=True, env=env)
ok(r.returncode == 3 and 'DITOLAK' in r.stderr and not os.path.exists(os.path.join(TMP, 'o.pdf')), 'konverter menolak laporan DRAFT (exit 3)')
r = subprocess.run([sys.executable, os.path.join(S, 'md_to_pdf.py'), md, os.path.join(TMP, 'o.pdf'), '--no-calc', '--allow-draft'], capture_output=True, text=True, env=env)
ok(r.returncode == 0 and os.path.exists(os.path.join(TMP, 'o_DRAFT.pdf')), '--allow-draft: output diberi akhiran _DRAFT')
open(md, 'w').write('# Analisa\n\nStatus template Meta: [Draft] -> Approved\n')
r = subprocess.run([sys.executable, os.path.join(S, 'md_to_pdf.py'), md, os.path.join(TMP, 'a.pdf'), '--no-calc'], capture_output=True, text=True, env=env)
ok(r.returncode == 0 and os.path.exists(os.path.join(TMP, 'a.pdf')), 'teks "[Draft]" biasa (status Meta) tidak dianggap DRAFT')

# registerRun: pembaruan entri (qa_review) tidak menghapus path (bug ditemukan simulasi F3)
node = ("const Q=require(process.argv[1]);const L={mode:'work',runsDir:process.argv[2],alias:'A',feature:'f'};"
        "Q.registerRun(process.argv[3],L,{run_id:'r1',path:process.argv[2]+'/r1'});Q.registerRun(process.argv[3],L,{run_id:'r1',review_status:'REVIEWED'});")
rdir = os.path.join(TMP, 'projects', 'demo', 'features', 'f', 'runs')
subprocess.run(['node', '-e', node, os.path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'), rdir, ROOT], env=env, check=True)
e = json.load(open(os.path.join(rdir, 'index.json')))['runs'][0]
ok(e.get('path') and e.get('review_status') == 'REVIEWED', 'registerRun: update review mempertahankan path run di index')

print(f'\n{P} PASS, {F} FAIL')
sys.exit(1 if F else 0)
