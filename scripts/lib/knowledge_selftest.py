#!/usr/bin/env python3
"""Selftest qa_knowledge.py coverage: status OK/STALE/MANUAL/KOSONG, rute belum terekam, run tak terpetakan. Data di tmp."""
import json, os, shutil, subprocess, sys, tempfile
from datetime import datetime, timedelta
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)

TMP = tempfile.mkdtemp(prefix='qa-kn-')
try:
    pd = os.path.join(TMP, 'projects', 'zp'); fd = os.path.join(pd, 'features', 'fx'); os.makedirs(fd)
    open(os.path.join(pd, 'project.yaml'), 'w').write(
        'slug: zp\nsurfaces:\n  web-admin: { platform: web, knowledge: knowledge/web/web-admin/ }\n'
        '  web-agent: { platform: web, knowledge: knowledge/web/web-agent/ }\n  web-kasir: { platform: web, knowledge: knowledge/web/web-kasir/, live_app: kasir-host }\n')
    fresh = (datetime.now() - timedelta(days=2)).strftime('%Y%m%d_%H%M%S')
    old = (datetime.now() - timedelta(days=90)).strftime('%Y%m%d_%H%M%S')
    rd = os.path.join(pd, 'knowledge', 'web', 'live-analyzer', 'web-admin', fresh); os.makedirs(rd)
    open(os.path.join(rd, 'menu.md'), 'w').write('Route: `/orders` dan `/orders/new`\n')
    os.makedirs(os.path.join(pd, 'knowledge', 'web', 'live-analyzer', 'kasir-host', old))
    os.makedirs(os.path.join(pd, 'knowledge', 'web', 'live-analyzer', 'lain-host', fresh))
    os.makedirs(os.path.join(pd, 'knowledge', 'web', 'web-agent')); open(os.path.join(pd, 'knowledge', 'web', 'web-agent', 'a.png'), 'wb').write(b'x')
    open(os.path.join(fd, '01-analysis.md'), 'w').write(
        'Surface web-admin, web-agent, web-kasir.\n1. Buka halaman Pesanan (`/orders`).\n2. Buka halaman Retur (`/returns`).\n'
        '- [API] `POST /orders/submit` mengembalikan 201.\n')
    run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_knowledge.py'), 'coverage', fd, *a],
                                    capture_output=True, text=True, env={**os.environ, 'QA_DATA_ROOT': TMP})
    r = run('--json'); d = json.loads(r.stdout); S = {s['surface']: s for s in d['surfaces']}
    ok(S['web-admin']['status'] == 'OK', 'run live segar -> OK')
    ok(S['web-agent']['status'] == 'MANUAL', 'hanya screenshot -> MANUAL')
    ok(S['web-kasir']['status'] == 'STALE', 'run lewat batas umur (live_app) -> STALE')
    ok(S['web-admin']['missing_routes'] == ['/returns'], 'rute navigasi yang belum terekam terdeteksi; endpoint [API] diabaikan')
    ok(any('lain-host' in x for x in d['recommendations']), 'run live tak terpetakan dilaporkan')
    ok(d['needs_inspection'] and run('--strict').returncode == 1, '--strict exit 1 bila perlu inspeksi')
    ok(json.loads(run('--json', '--max-age-days', '120').stdout)['surfaces'][2]['status'] == 'OK', '--max-age-days mengubah batas')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
