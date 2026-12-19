#!/usr/bin/env python3
"""Selftest engine template TC (D-030): ekspor/verify mengikuti template, domain nilai, status hasil uji,
dan perubahan template TANPA perubahan prompt. Semua di folder sementara."""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix='qa-tpl-'); TPL = os.path.join(TMP, 'templates')
shutil.copytree(os.path.join(ROOT, 'agents', 'shared', 'templates', 'testcase'), TPL)
ENV = {**os.environ, 'QA_TEMPLATE_DIR': TPL, 'QA_DATA_ROOT': TMP, 'QA_ACTIVE_PROFILE': 'ZTPL'}
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)
def run(*a):
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'tc_template.py'), *a], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr
TC = """# TC contoh

### WEB-ORD-CHK-POS-001: Checkout berhasil
- **Priority**: P1 | **Type**: Functional | **Status**: Ready
- **Description**: Pembeli menyelesaikan checkout.
- **Tags**: smoke, checkout
- **Platforms**: web
- **Precondition**:
  1. Saldo cukup.
- **Steps**:
  1. Buka keranjang.
  2. Klik "Bayar". [MUTATION:financial]
- **Expected**:
  - [UI] Muncul "Pembayaran berhasil". [PRD §1]
- **X component**: Halaman keranjang

### WEB-ORD-CHK-NEG-002: Saldo kurang ditolak
- **Priority**: P2 | **Type**: Negative | **Status**: Draft
- **Platforms**: web
- **Steps**:
  1. Klik "Bayar".
- **Expected**:
  - [UI] Muncul "Saldo tidak cukup". [PRD §2]
"""
try:
    md = os.path.join(TMP, 'tc.md'); open(md, 'w').write(TC); x = os.path.join(TMP, 'tc.xlsx')
    json.dump({'tc': {'WEB-ORD-CHK-POS-001': {'label': 'PASSED'}}}, open(os.path.join(TMP, 'st.json'), 'w'))
    c, o = run('check'); ok(c == 0, 'template & mapping repo sinkron')
    c, o = run('export', md, '--out', x, '--results', os.path.join(TMP, 'st.json'), '--project', 'PX'); ok(c == 0, 'ekspor OK')
    import openpyxl
    ws = openpyxl.load_workbook(x).worksheets[0]; h = [v.value for v in ws[1]]
    tpl_h = [v.value for v in openpyxl.load_workbook(os.path.join(TPL, 'qatest-v1', 'template.xlsx')).worksheets[0][1]]
    ok(h[:len(tpl_h)] == tpl_h and h[-1] == 'Status Hasil Uji', 'header = template + kolom Status Hasil Uji di kanan')
    ok(ws.max_row == 3, 'baris contoh template dibuang, 2 TC tertulis')
    r1 = dict(zip(h, [v.value for v in ws[2]])); r2 = dict(zip(h, [v.value for v in ws[3]]))
    ok(r1['priority'] == 'Critical' and r1['type'] == 'Critical Path' and r1['status'] == 'ready', 'P1/smoke/Ready -> Critical/Critical Path/ready')
    ok(json.loads(r1['tags']) == ['smoke', 'checkout', 'W0'], 'tags JSON + wave ditambahkan')
    ok(r2['type'] == 'Edge Case' and r2['status'] == 'draft' and r2['description'] == 'Saldo kurang ditolak', 'NEG -> Edge Case; description kosong -> judul')
    ok(r1['steps'] in (None, '') and r1['automation_spec'] in (None, '') and r1['is_automated'] is False, 'steps & automation_spec kosong, is_automated False (K4/K7)')
    ok(r1['Status Hasil Uji'] == 'PASSED' and r2['Status Hasil Uji'] == 'Belum dijalankan', 'status hasil uji per TC (D-038)')
    c, o = run('verify', md, x); ok(c == 0, 'verify OK')
    wb = openpyxl.load_workbook(x); wb.worksheets[0]['G2'] = 'High'; wb.save(x)
    c, o = run('verify', md, x); ok(c == 1 and 'priority berbeda' in o, 'verify menangkap Excel yang diubah')
    # ---- template berubah: tambah kolom 'component' ----
    tx = os.path.join(TPL, 'qatest-v1', 'template.xlsx'); wb = openpyxl.load_workbook(tx); ws = wb.worksheets[0]
    ws.cell(row=1, column=16, value='component'); [ws.cell(row=r, column=16, value='Header room') for r in range(2, 6)]; wb.save(tx)
    c, o = run('check'); ok(c == 1 and 'component' in o, 'template berubah -> check merah + kolom baru disebut')
    c, o = run('inspect', tx); ok('x_component' in o and 'component' in o.split('PERHATIAN')[-1], 'inspect mengusulkan kolom baru sebagai from: ai')
    import yaml
    mp = os.path.join(TPL, 'qatest-v1', 'template.map.yaml'); m = yaml.safe_load(open(mp))
    m['columns'].append({'header': 'component', 'from': 'ai', 'field': 'x_component', 'instruction': 'Komponen/halaman UI yang diuji'})
    import hashlib; m['template_sha256'] = hashlib.sha256(open(tx, 'rb').read()).hexdigest(); yaml.safe_dump(m, open(mp, 'w'), allow_unicode=True, sort_keys=False)
    c, o = run('check'); ok(c == 0, 'mapping dikonfirmasi -> check OK')
    c, o = run('describe'); ok('x_component' in o and 'Komponen/halaman UI' in o, 'describe memberi instruksi kolom baru ke skill')
    c, o = run('export', md, '--out', x); ws = openpyxl.load_workbook(x).worksheets[0]; h = [v.value for v in ws[1]]
    ok(c == 0 and ws.cell(row=2, column=h.index('component') + 1).value == 'Halaman keranjang', 'kolom baru terisi dari field X component tanpa ubah skill/prompt')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
