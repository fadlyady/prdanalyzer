#!/usr/bin/env python3
"""Selftest kesepakatan eksekusi: qa_plan.py (1 run = 1 role, kriteria masuk, data yang sudah ada harus tertulis di skenario,
langkah plan <-> langkah TC) dan qa_feature_summary.py (gabungan run per role). Workspace uji: projects/ZZ_SELFTEST_PLAN/ (dihapus)."""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
DROOT = tempfile.mkdtemp(prefix='qa-plansum-'); os.environ['QA_DATA_ROOT'] = DROOT  # data uji di folder sementara
PROJ = os.path.join(DROOT, 'projects', 'ZZ_SELFTEST_PLAN'); W = os.path.join(PROJ, 'features'); F = os.path.join(W, 'feat')
P = N = 0


def ok(c, m):
    global P, N
    P, N = P + (1 if c else 0), N + (0 if c else 1)
    print(f"{'PASS' if c else 'FAIL'}  {m}")


def run(*a):
    return subprocess.run(['python3', *a], cwd=ROOT, capture_output=True, text=True, env={**os.environ, 'QA_ACTIVE_PROFILE': 'ZZ_SELFTEST_PLAN', 'QA_DATA_ROOT': DROOT})


shutil.rmtree(PROJ, ignore_errors=True); os.makedirs(os.path.join(F, 'runs'))
TC = """# t
### ALL-T-FLT-POS-001: Filter (dua role)
- **Priority**: P1 | **Type**: Functional | **Status**: Ready
- **Platforms**: web, android
- **Role**: {{role:owner}}, {{role:agent}}
- **Blocked by**: —
- **Steps**:
  1. Buka daftar pelanggan.
  2. Cari "Contoh A".
- **Expected**:
  - [UI] Baris "Contoh A" tampil
  - [DB] Tidak ada perubahan

### WEB-T-ACT-POS-002: Aktifkan data yang sudah ada
- **Priority**: P2 | **Type**: Functional | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:owner}}
- **Blocked by**: —
- **Steps**:
  1. Cari "Pelanggan Lama".
  2. Klik "Aktifkan". [MUTATION:state_change]
- **Expected**:
  - [UI] Muncul "Berhasil"

### WEB-T-DRF-POS-003: Draft
- **Priority**: P3 | **Type**: Functional | **Status**: Draft
- **Platforms**: web
- **Role**: {{role:owner}}
- **Steps**:
  1. X
- **Expected**:
  - [UI] Y

### WEB-T-Q-POS-004: Menunggu PM
- **Priority**: P2 | **Type**: Functional | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:agent}}
- **Blocked by**: Q-07
- **Steps**:
  1. X
- **Expected**:
  - [UI] Y
"""
open(os.path.join(F, '02-testcases.md'), 'w').write(TC)
tcf = os.path.join(F, '02-testcases.md')  # absolut: data uji di QA_DATA_ROOT sementara
r = run('scripts/qa_plan.py', 'init', tcf, '--platform', 'web')
ok(r.returncode != 0 and '1 run = 1 role' in (r.stdout + r.stderr), 'plan: file multi-role tanpa --role -> ditolak (1 run = 1 role)')
r = run('scripts/qa_plan.py', 'init', tcf, '--platform', 'web', '--role', 'owner', '--mode', 'full')
pf = os.path.join(F, 'plans', 'feat.web.owner.plan.json'); plan = json.load(open(pf))
ids = [t['id'] for t in plan['testcases']]
ok(ids == ['ALL-T-FLT-POS-001', 'WEB-T-ACT-POS-002'], f'plan owner: TC multi-role & owner masuk ({ids})')
ok([b['id'] for b in plan['blocked']] == ['WEB-T-DRF-POS-003'], 'plan owner: TC Draft -> blocked (tidak dijalankan)')
ok([n['id'] for n in plan['not_in_scope']] == ['WEB-T-Q-POS-004'], 'plan owner: TC role agent -> NOT IN SCOPE run ini')
ok(plan['testcases'][1]['steps'][1].get('mutation', {}).get('category') == 'state_change', 'plan: penanda [MUTATION] -> deklarasi mutasi')
r = run('scripts/qa_plan.py', 'init', tcf, '--platform', 'web', '--role', 'agent')
pa = json.load(open(os.path.join(F, 'plans', 'feat.web.agent.plan.json')))
ok([b['id'] for b in pa['blocked']] == ['WEB-T-Q-POS-004'], 'plan agent: Blocked by Q-PM -> blocked')
# isi plan owner
s = plan['testcases']
s[0]['steps'][0].update(action='navigate', target={'path': '/customers'}); s[0]['steps'][1].update(action='fill', target={'placeholder': 'Cari'}, value='Pelanggan Lama')
s[1]['steps'][0].update(action='fill', target={'placeholder': 'Cari'}, value='Pelanggan Lama'); s[1]['steps'][1].update(action='click', target={'name': 'Aktifkan'})
s[1]['steps'][1]['mutation'].update(allowUntagged=True, data='Pelanggan Lain')
json.dump(plan, open(pf, 'w'), indent=2)
r = run('scripts/qa_plan.py', 'validate', pf)
ok(r.returncode == 1 and 'tidak tertulis di skenario' in r.stdout, 'validate: ubah data yang sudah ada yang TIDAK tertulis di skenario -> error')
s[1]['steps'][1]['mutation']['data'] = 'Pelanggan Lama'; json.dump(plan, open(pf, 'w'), indent=2)
r = run('scripts/qa_plan.py', 'validate', pf)
ok(r.returncode == 0, f'validate: data tertulis di skenario -> VALID ({r.stdout.strip().splitlines()[-1]})')
s[1]['steps'].pop(0); json.dump(plan, open(pf, 'w'), indent=2)
r = run('scripts/qa_plan.py', 'validate', pf)
ok(r.returncode == 1 and 'tidak diimplementasikan' in r.stdout, 'validate: langkah TC tidak diimplementasikan -> error')
s[1]['steps'].insert(0, {'id': 'S1', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari'}}); plan['role'] = 'agent'; json.dump(plan, open(pf, 'w'), indent=2)
r = run('scripts/qa_plan.py', 'validate', pf)
ok(r.returncode == 1 and 'bukan role run ini' in r.stdout, 'validate: TC role lain di plan -> error (1 run = 1 role)')
plan['role'] = 'owner'; plan['allowMutation'] = True; json.dump(plan, open(pf, 'w'), indent=2)
r = run('scripts/qa_plan.py', 'validate', pf)
ok(r.returncode == 1 and 'field lama' in r.stdout, 'validate: field izin lama (allowMutation) -> error')
del plan['allowMutation']; json.dump(plan, open(pf, 'w'), indent=2)
sm = json.loads(run('scripts/qa_plan.py', 'summary', pf).stdout)
ok(sm['existing_data_changes'] and 'Pelanggan Lama' in sm['existing_data_changes'][0], 'summary: data yang sudah ada tampil di bahan persetujuan')
# ---- ringkasan fitur gabungan ----
def mkrun(rid, role, platform, items, when):
    d = os.path.join(F, 'runs', rid); os.makedirs(d, exist_ok=True)
    json.dump({'run_role': role, 'environment': 'Staging Android' if platform == 'android' else 'Staging', 'roles': {role: items}}, open(os.path.join(d, 'report_data.json'), 'w'))
    return {'run_id': rid, 'path': os.path.relpath(d, DROOT), 'type': 'mobile' if platform == 'android' else None, 'finished_at': when}
runs = [mkrun('r1', 'owner', 'web', [{'id': 'ALL-T-FLT-POS-001', 'status': 'FAILED'}, {'id': 'WEB-T-ACT-POS-002', 'status': 'PASSED'}, {'id': 'WEB-T-Q-POS-004', 'status': 'NOT IN SCOPE'}], '2026-11-27T01:00:00'),
        mkrun('r2', 'owner', 'web', [{'id': 'ALL-T-FLT-POS-001', 'status': 'PASSED'}], '2026-11-27T02:00:00'),
        mkrun('r3', 'agent', 'web', [{'id': 'ALL-T-FLT-POS-001', 'status': 'PASSED (LOW CONFIDENCE)'}], '2026-11-27T03:00:00')]
json.dump({'runs': runs}, open(os.path.join(F, 'runs', 'index.json'), 'w'))
r = run('scripts/qa_feature_summary.py', F, '--no-docx')
files = sorted(f for f in os.listdir(os.path.join(F, 'reports')) if f.endswith('.json'))
S = json.load(open(os.path.join(F, 'reports', files[-1]))); row = {t['id']: t for t in S['testcases']}
ok(row['ALL-T-FLT-POS-001']['status'] == 'BLOCKED' and 'belum ada run role owner (android)' in row['ALL-T-FLT-POS-001']['notes'],
   'summary fitur: pasangan role×platform belum dijalankan (android) -> BLOCKED')
web_owner = [d for d in row['ALL-T-FLT-POS-001']['detail'] if d['role'] == 'owner' and d['platform'] == 'web'][0]
ok(web_owner['status'] == 'PASSED' and web_owner['run_id'] == 'r2', 'summary fitur: memakai hasil TERBARU per role (r2 menggantikan FAILED r1)')
ok(row['WEB-T-ACT-POS-002']['status'] == 'PASSED', 'summary fitur: TC satu role lolos -> PASSED')
ok(row['WEB-T-Q-POS-004']['status'] == 'BLOCKED' and 'Q-07' in row['WEB-T-Q-POS-004']['notes'], 'summary fitur: TC menunggu PM tanpa hasil -> BLOCKED + alasan (NOT IN SCOPE run lain diabaikan)')
ok(S['verdict']['verdict'] in ('CONDITIONAL GO', 'NO-GO', 'INSUFFICIENT DATA') and S['verdict']['verdict'] != 'GO', f"summary fitur: verdict tidak GO selama ada role belum diuji ({S['verdict']['verdict']})")
shutil.rmtree(DROOT, ignore_errors=True)
print(f'\n{P} PASS, {N} FAIL'); sys.exit(1 if N else 0)
