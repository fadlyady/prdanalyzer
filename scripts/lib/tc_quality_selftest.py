#!/usr/bin/env python3
"""Selftest inventaris sumber (D-053), mutu test case qa_tc_quality.py (D-054–D-057) dan cek analisa terkait. Data di tmp."""
import os, shutil, subprocess, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)

ANALYSIS = """# Analisa fx
> Versi: 1.1 | Sumber: prd.md | Alias: ZP | Kedalaman: Standard | Tanggal: 2026-12-30

| AC-ID | Aktor/Role | Precondition | Pemicu | Expected per layer | Sumber | Risiko | Prioritas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AC-01 | owner | saldo cukup | bayar | [UI] sukses; [DB] `order_status` lunas; [API] `ERR_PAY-4001` tidak muncul | [PRD §1] | — | P2 |
| AC-02 | owner | — | refund | [UI] saldo kembali | [PRD §2] | — | P3 |
| AC-03 | owner | — | batas | `[PENDING Q-01]` | [PRD §3] | — | P3 |
"""
INV = """| SRC-ID | Sumber | Jenis | Isi ringkas | AC | TC | Catatan |
| --- | --- | --- | --- | --- | --- | --- |
| SRC-001 | prd.md:3 | ac | Bayar sukses | AC-01 | | |
| SRC-002 | prd.md:9 | skenario-uji | Refund dua kali | AC-02 | | |
| SRC-003 | prd.md:10 | skenario-uji | Lock internal | dev-only: unit test DEV | | |
| SRC-004 | prd.md:11 | aturan | Rumus diskon | (isi) | | |
| SRC-005 | prd.md:12 | aturan | Fitur lain | AC-99 | | |
"""
def tc(i, extra, steps='  1. Buka menu Bayar.', exp='  - [UI] sukses [PRD §1]', layers='UI', status='Ready', covers='AC-01'):
    return (f'### WEB-PAY-X-POS-{i:03d}: Kasus {i}\n- **Covers**: {covers}\n- **Priority**: P2 | **Type**: Functional | **Status**: {status}\n'
            f'- **Platforms**: web\n- **Layers**: {layers}\n- **Role**: {{{{role:owner}}}}\n{extra}- **Steps**:\n{steps}\n- **Expected**:\n{exp}\n')

TMP = tempfile.mkdtemp(prefix='qa-tq-')
try:
    pd = os.path.join(TMP, 'projects', 'zp'); fd = os.path.join(pd, 'features', 'fx'); os.makedirs(os.path.join(fd, '00-source'))
    open(os.path.join(pd, 'project.yaml'), 'w').write('alias: ZP\nslug: zp\nplatforms: [web]\nroles:\n  owner: { accounts: [OWNER_1] }\n')
    open(os.path.join(fd, '00-scope.md'), 'w').write('| Field | Nilai |\n| --- | --- |\n| Kedalaman | Standard |\n')
    open(os.path.join(fd, '01-analysis.md'), 'w').write(ANALYSIS)
    open(os.path.join(fd, '01-questions.md'), 'w').write('| Q-ID | Pemilik | Pertanyaan |\n| --- | --- | --- |\n| Q-01 | PM/BE | batas? |\n')
    open(os.path.join(fd, '00-source', 'prd.md'), 'w').write(
        '# PRD\n## User story\nAC1 [Web] Bayar sukses\nAC1, 2: <a href="x">Mockup</a>\n## Testing Strategy\n**Critical scenarios**:\n'
        '* Refund dua kali hanya mengembalikan sekali\n* Lock internal tidak dibaca dalam transaksi\n**Contoh 1: alur bayar**\n')
    env = {**os.environ, 'QA_DATA_ROOT': TMP}
    py = lambda script, *a: subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', script), *a], capture_output=True, text=True, env=env)

    # --- pindaian & draf inventaris ---
    r = py('qa_source_inventory.py', 'scan', fd)
    ok('ac 1' in r.stdout and 'skenario-uji 2' in r.stdout and 'contoh 1' in r.stdout, 'scan: AC, skenario uji, contoh tertangkap; baris rujukan mockup diabaikan')
    r = py('qa_source_inventory.py', 'scan', fd, '--write'); invp = os.path.join(fd, 'zp_fx_01-source-inventory.md')
    ok(os.path.exists(invp) and '(isi)' in open(invp).read(), 'scan --write: draf inventaris berprefiks dengan kolom AC (isi)')
    r = py('qa_analysis_check.py', fd); ok('belum dipetakan ke AC' in r.stdout and r.returncode == 1, 'analisa: baris inventaris belum dipetakan = error')
    open(invp, 'w').write(INV)
    r = py('qa_analysis_check.py', fd)
    ok('SRC-004' in r.stdout and 'SRC-005: AC-99 tidak ada' in r.stdout and 'SRC-003' not in r.stdout, 'analisa: (isi)=error, AC tak dikenal=error, dev-only beralasan lolos')
    ok('AC-03: expected hanya PENDING/ASUMSI' in r.stdout, 'analisa: AC yang hanya PENDING diberi peringatan expected sementara (L2)')

    # --- docx versi lama ---
    dp = os.path.join(fd, '01-analysis.docx')
    with zipfile.ZipFile(dp, 'w') as z:
        z.writestr('word/document.xml', '<w:document><w:t>&gt; Versi: 1.0 | Sumber</w:t></w:document>')
    r = py('qa_analysis_check.py', fd); ok('01-analysis.docx masih versi 1.0, Markdown versi 1.1' in r.stdout, 'docx tertinggal versi = peringatan (L6)')

    # --- mutu test case ---
    md = ('## Istilah\n| Istilah | Arti |\n| --- | --- |\n| `order_status` | status pesanan |\n\n'
          + tc(1, '', exp='  - [UI] sukses [PRD §1]\n  - [DB] `order_status` lunas [PRD §1]', layers='UI, DB')
          + tc(2, '- **Blocked by**: Q-01\n', status='Draft', covers='AC-03', exp='  - [UI] Sesuai jawaban Q-01. [PENDING Q-01]')
          + tc(3, '', covers='AC-02', steps='  1. Jalankan refund sesuai contoh 1 TRD.\n  2. Lihat `refund_count` di SG-02.',
               exp='  - [UI] saldo kembali [PRD §2]\n  - [UI] batas 1.000 [PENDING Q-01]')
          + tc(4, '', covers='AC-02', layers='UI, API', steps='  1. Minta DEV memicu refund.')
          + tc(5, '', covers='AC-02', exp='\n'.join(f'  - [UI] cek {i} [PRD §2]' for i in range(11))))
    tcp = os.path.join(fd, 'zp_fx_02-testcases.md'); open(tcp, 'w').write(md)
    r = py('qa_tc_quality.py', tcp); o = r.stdout
    ok('SRC-002' in o and 'kolom TC kosong' in o and r.returncode == 1, 'inventaris: skenario resmi tanpa TC sendiri = error (L1)')
    ok('WEB-PAY-X-POS-002: Expected' in o and 'tanpa nilai sementara' in o, 'expected "sesuai jawaban" tanpa nilai sementara (L2)')
    ok('WEB-PAY-X-POS-002: Draft hanya karena Q-01' in o, 'Draft yang hanya menunggu Q diberi saran Ready + Konfirmasi (L2)')
    ok('WEB-PAY-X-POS-003: Expected berlabel PENDING/ASUMSI tanpa field Konfirmasi' in o, 'expected sementara tanpa field Konfirmasi (L2)')
    ok('hanya merujuk dokumen' in o and 'refund_count (1 TC)' in o and 'notasi internal (SG-xx)' in o and 'order_status (' not in o,
       'bahasa: rujukan dokumen, istilah di luar bagian Istilah, notasi internal; istilah terdaftar lolos (L3)')
    ok('WEB-PAY-X-POS-004: Layers API, UI ≠ label Expected UI' in o, 'Layers ≠ label Expected (L7)')
    ok('WEB-PAY-X-POS-004: langkah butuh pihak lain' in o, 'langkah butuh pihak lain tanpa tag butuh-<pihak> (D-058)')
    ok('WEB-PAY-X-POS-005: 11 baris Expected' in o, 'TC terlalu besar (>10 expected) (D-056)')
    ok('AC-01: layer API di expected AC' in o and 'ERR_PAY-4001' in o, 'klausa/layer AC yang tidak terbawa ke TC (L5)')
    open(invp, 'w').write(INV.replace('| AC-02 | | |', '| AC-02 | WEB-PAY-X-POS-003 | |').replace('(isi)', 'bukan-requirement: catatan').replace('AC-99', 'AC-01'))
    r = py('qa_tc_quality.py', tcp); ok('SRC-002' not in r.stdout and r.returncode == 0, 'inventaris lengkap & TC ada -> tanpa error')
    md2 = md.replace('- **Covers**: AC-02', '- **Covers**: AC-01')
    open(tcp, 'w').write(md2); r = py('qa_tc_quality.py', tcp); ok('AC tanpa TC: AC-02' in r.stdout and r.returncode == 1, 'AC analisa tanpa TC = error')
    # --- review flow (D-060) ---
    open(tcp, 'w').write(md.replace('- **Covers**: AC-02\n', '- **Covers**: AC-02\n- **Tags**: tambahan-20261230\n', 1))
    r = py('qa_flow_review.py', fd, '--stage', 'M2'); frp = os.path.join(fd, 'zp_fx_04-flow-review.md')
    ok(os.path.exists(frp) and 'Sinyal otomatis (checkpoint M2' in open(frp).read() and '20261230 1' in open(frp).read(), 'review flow: sinyal ditulis, TC tambahan dihitung')
    body0 = open(frp).read(); open(frp, 'w').write(body0.replace('## Berjalan baik\n', '## Berjalan baik\n- inventaris membantu\n'))
    r = py('qa_flow_review.py', fd, '--stage', 'M4'); body = open(frp).read()
    ok('inventaris membantu' in body and 'checkpoint M4' in body and body.count('SINYAL:START') == 1, 'review flow: jalan ulang memperbarui sinyal, catatan manusia tetap')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
