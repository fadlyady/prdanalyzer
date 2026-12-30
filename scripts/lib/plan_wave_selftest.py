#!/usr/bin/env python3
"""Selftest qa_plan.py init --wave/--layers: urutan dari baris Eksekusi, wave lain NOT IN SCOPE, layer dipilih vs tidak. Data di tmp."""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)

def tc(i, eks, exp=('[UI] a [PRD §1]',)):
    e = '\n'.join(f'  - {x}' for x in exp)
    return (f'### WEB-X-POS-{i:03d}: Kasus {i}\n- **Priority**: P2 | **Type**: Functional | **Status**: Ready\n- **Platforms**: web\n'
            f'- **Role**: {{{{role:owner}}}}\n' + (f'- **Eksekusi**: {eks}\n' if eks else '') + f'- **Steps**:\n  1. Klik "Simpan".\n- **Expected**:\n{e}\n')

TMP = tempfile.mkdtemp(prefix='qa-pw-')
try:
    fd = os.path.join(TMP, 'projects', 'zp', 'features', 'fx'); os.makedirs(fd)
    md = os.path.join(fd, '02-testcases.md')
    open(md, 'w').write(tc(1, 'W1 · #003 · 5 mnt · hari 2', ('[UI] a [PRD §1]', '[DB] b [DB t]', '[API] c [API x]')) + tc(2, 'W0 · #001 · 4 mnt · hari 1')
                        + tc(3, 'W4 · #009 · 7 mnt') + tc(4, 'W0 · #002 · 4 mnt'))
    env = {**os.environ, 'QA_DATA_ROOT': TMP}
    run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_plan.py'), 'init', md, '--platform', 'web', '--role', 'owner', *a],
                                    capture_output=True, text=True, env=env)
    out = os.path.join(TMP, 'p1.json'); r = run('--wave', 'W0,W1', '--layers', 'ui,db', '--out', out)
    p = json.load(open(out))
    ok(r.returncode == 0 and [t['id'] for t in p['testcases']] == ['WEB-X-POS-002', 'WEB-X-POS-004', 'WEB-X-POS-001'], 'TC diurutkan sesuai # di baris Eksekusi')
    ok([t['wave'] for t in p['testcases']] == ['W0', 'W0', 'W1'] and p['waves'] == ['W0', 'W1'], 'wave & waves tercatat di plan')
    ok(any(n['id'] == 'WEB-X-POS-003' and 'wave W4' in n['reason'] for n in p['not_in_scope']), 'wave di luar --wave -> NOT IN SCOPE dengan alasan')
    t1 = next(t for t in p['testcases'] if t['id'] == 'WEB-X-POS-001')
    ok(t1.get('layers_selected_not_run') == ['DB'] and t1.get('layers_not_in_scope') == ['API'] and p['layers'] == ['ui', 'db'], 'layer dipilih (DB) vs tidak dipilih (API)')
    out2 = os.path.join(TMP, 'p2.json'); run('--out', out2); p2 = json.load(open(out2))
    ok(len(p2['testcases']) == 4 and 'waves' not in p2 and p2['layers'] == ['ui'], 'tanpa --wave: semua wave; layer default ui')
    out4 = os.path.join(TMP, 'p4.json'); run('--day', '1', '--out', out4); p4 = json.load(open(out4))
    ok([t['id'] for t in p4['testcases']] == ['WEB-X-POS-002', 'WEB-X-POS-004', 'WEB-X-POS-003'] and any('hari 2' in n['reason'] for n in p4['not_in_scope']),
       '--day 1: TC hari lain NOT IN SCOPE; TC tanpa info hari tetap ikut')
    # lint kualitas plan (CS-33)
    p2['testcases'][0]['steps'] = [{'id': 'S1', 'tcStep': 1, 'action': 'click', 'target': {'text': 'Hapus'}, 'mutation': {'category': 'delete', 'record': 'QAAUTO x'}},
                                   {'id': 'S2', 'tcStep': 1, 'action': 'click', 'target': {'text': 'Lihat detail'}}]
    json.dump(p2, open(out2, 'w'))
    v = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_plan.py'), 'validate', out2], capture_output=True, text=True, env=env).stdout
    ok('tidak ada check di plan' in v, 'lint: TC P2 tanpa check diberi peringatan LOW CONFIDENCE')
    ok('biasanya memunculkan dialog konfirmasi' in v, 'lint: delete tanpa langkah konfirmasi berikutnya diberi peringatan')
    open(md, 'a').write(tc(6, 'W1 · #004 · 3 mnt', ('[API] hanya API [API x]',)))
    out6 = os.path.join(TMP, 'p6.json'); run('--wave', 'W1', '--layers', 'ui', '--out', out6); p6 = json.load(open(out6))
    ok('WEB-X-POS-006' not in [t['id'] for t in p6['testcases']] and any(n['id'] == 'WEB-X-POS-006' and 'layer API' in n['reason'] for n in p6['not_in_scope']),
       'TC tanpa expected [UI] dan layernya tidak dipilih -> NOT IN SCOPE (bukan masuk plan UI)')
    out7 = os.path.join(TMP, 'p7.json'); run('--wave', 'W1', '--layers', 'ui,api', '--out', out7); p7 = json.load(open(out7))
    ok('WEB-X-POS-006' in [t['id'] for t in p7['testcases']], 'layer API dipilih -> TC API tetap masuk plan')
    open(md, 'a').write(tc(7, 'W1 · #005 · 3 mnt').replace('- **Steps**', '- **Mode**: manual\n- **Steps**'))
    out8 = os.path.join(TMP, 'p8.json'); run('--wave', 'W1', '--out', out8); p8 = json.load(open(out8))
    ok(any(n['id'] == 'WEB-X-POS-007' and 'Mode manual' in n['reason'] for n in p8['not_in_scope']), 'TC Mode manual -> NOT IN SCOPE plan runner (lembar manual)')
    open(md, 'a').write(tc(5, ''))
    out3 = os.path.join(TMP, 'p3.json'); run('--out', out3); p3 = json.load(open(out3))
    ok([t['id'] for t in p3['testcases']][:2] == ['WEB-X-POS-001', 'WEB-X-POS-002'], 'TC tanpa baris Eksekusi (data lama): urutan file dipertahankan')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
