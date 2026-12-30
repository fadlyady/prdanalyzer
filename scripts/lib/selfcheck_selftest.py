#!/usr/bin/env python3
"""Selftest qa_tc_selfcheck.py (kontrak eksekutor) dan qa_env_check.py (tanpa membocorkan nilai). Data di tmp."""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)

def tc(i, body, role='owner', extra=''):
    return (f'### WEB-X-POS-{i:03d}: Kasus {i}\n- **Priority**: P2 | **Type**: Functional | **Status**: Ready\n- **Platforms**: web\n'
            f'- **Role**: {{{{role:{role}}}}}\n{extra}- **Steps**:\n{body}\n- **Expected**:\n  - [UI] ok [PRD §1]\n')

TMP = tempfile.mkdtemp(prefix='qa-sc-')
try:
    pd = os.path.join(TMP, 'projects', 'zp'); fd = os.path.join(pd, 'features', 'fx'); os.makedirs(fd)
    open(os.path.join(pd, 'project.yaml'), 'w').write(
        'alias: ZP\nslug: zp\nplatforms: [web]\nroles:\n  owner: { accounts: [OWNER_1] }\n  owner_vip: { accounts: [OWNER_VIP_1] }\n'
        'databases:\n  main: { prefix: DB_MAIN }\n')
    md = (tc(1, '  1. Klik tombol "Kirim". [MUTATION:create]')
          + tc(2, '  1. Klik tombol "Simpan".')
          + tc(3, '  1. Ubah nama data. [MUTATION:update]')
          + tc(4, '  1. Ubah nama data "{{TAG}} Produk A". [MUTATION:update]')
          + tc(5, '  1. Buka menu Laporan.', role='kasir')
          + tc(6, '  1. Klik "Bayar". [MUTATION:financial]', extra='- **Depends on**: WEB-X-POS-099\n')
          + tc(7, '  1. Baca kode OTP dari WhatsApp lalu masukkan.', extra='- **Mode**: auto\n')
          + tc(8, '  1. Klik "Lanjut".', extra='- **Blocked by**: Q-03 (menunggu desain)\n')
          + tc(9, '  1. Klik "Lanjut".', extra='- **Blocked by**: Q-03 (binding layer DB/LOG saja)\n')
          + tc(10, '  1. Buka menu sidebar "Kirim broadcast".\n  2. Isi nama dengan "Promo baru".')
          + tc(11, '  1. Ajukan transaksi pertama. [USES:trx]\n  2. Ajukan transaksi kedua. [USES:trx]', extra='- **Resources**: trx:1@owner\n')
          + tc(12, '  1. Lakukan transaksi seperti WEB-X-POS-011.\n  2. Proses token.', extra='- **Resources**: trx:2@owner; tok:1@owner\n')
          + tc(13, '  1. Kirim ulang permintaan tersebut dengan nominal lain.', extra='- **Mode**: auto\n'))
    open(os.path.join(pd, 'resources.yaml'), 'w').write('version: 1\nkinds:\n  trx: { quota_per_day: 5 }\n  tok: { step_keywords: ["[Pp]roses token"] }\n')
    tcf = os.path.join(fd, '02-testcases.md'); open(tcf, 'w').write(md)
    env = {**os.environ, 'QA_DATA_ROOT': TMP}
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_tc_selfcheck.py'), tcf], capture_output=True, text=True, env=env)
    o = r.stdout
    ok('WEB-X-POS-001 langkah 1: label create lebih ringan dari klasifikasi engine external' in o, 'label lebih ringan dari engine (Kirim=external)')
    ok('WEB-X-POS-001: langkah external tanpa penerima' in o and 'WEB-X-POS-001: langkah external tetapi field Integrasi kosong' in o, 'external: penerima & Integrasi')
    ok('WEB-X-POS-002 langkah 1: tombol "simpan" diklasifikasi engine sebagai create tetapi tanpa [MUTATION' in o, 'tombol bermutasi tanpa label')
    ok('WEB-X-POS-003 langkah 1: update tanpa nama data/TAG' in o and 'WEB-X-POS-004 langkah' not in o, 'update tanpa nama data/TAG; dengan {{TAG}} lolos')
    ok('WEB-X-POS-005: role "kasir" tidak ada' in o and r.returncode == 1, 'role tak dikenal = error')
    ok('WEB-X-POS-006: Depends on WEB-X-POS-099 tidak ada' in o, 'Depends on hilang = error')
    ok('WEB-X-POS-007: ada langkah manual' in o, 'langkah manual dengan Mode auto')
    ok('WEB-X-POS-008: Blocked by' in o and 'WEB-X-POS-009: Blocked by' not in o, 'Blocked by tak dikenali parser vs format binding layer')
    ok('WEB-X-POS-011: Resources trx:1 lebih kecil dari pemakaian di langkah (2' in o, 'Resources < penanda [USES:x] di langkah -> peringatan')
    ok('WEB-X-POS-012: Resources' not in o, 'langkah "seperti <TC>" memakai pemakaian TC rujukan + kata kunci project; Resources cukup -> lolos')
    ok('WEB-X-POS-013 langkah 1: memanipulasi/mengirim ulang request' in o, 'langkah manipulasi request di TC web -> peringatan Mode manual / Platforms api')
    ok('role "owner" adalah awalan role lain' in o, 'alias role awalan tanpa platform_accounts')
    ok('WEB-X-POS-010' not in o, 'judul menu pada langkah Buka & nilai data berkutip tidak dianggap tombol')
    kw = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_tc_selfcheck.py'), '--keywords'], capture_output=True, text=True).stdout
    ok(kw.startswith('financial') and 'external' in kw and 'kirim' in kw, 'kata kunci dibaca dari policy.js (satu sumber)')
    # env check: nilai rahasia tidak pernah muncul
    os.makedirs(os.path.join(TMP, '.secrets'))
    palsu = 'NilaiUji' + '-91827-ZZ'  # nilai buatan; tidak boleh muncul di keluaran
    open(os.path.join(TMP, '.secrets', 'ZP.env'), 'w').write(
        f'E2E_BASE_URL_STAGING=https://staging.contoh.test\nUSER_OWNER_1=qa1\nPASS_OWNER_1={palsu}\nUSER_OWNER_VIP_1=<isi>\nDB_MAIN_HOST=db.contoh.test\n')
    open(os.path.join(TMP, 'projects', '_registry.yaml'), 'w').write('ZP: zp\n')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_env_check.py'), '--alias', 'ZP', '--json'], capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    ok(palsu not in out and 'staging.contoh.test' not in out and 'db.contoh.test' not in out, 'env check tidak menampilkan nilai rahasia/host')
    d = json.loads(r.stdout); C = {c['check']: c for c in d['checks']}
    ok(C.get('akun owner (OWNER_1)', {}).get('ok') and not C.get('akun owner_vip (OWNER_VIP_1)', {}).get('ok', True), 'akun terisi vs placeholder')
    ok(C.get('key URL target', {}).get('ok'), 'key URL terdeteksi dari nama')
    ok(any(k.startswith('database main (DB_MAIN_*) -> MCP database-qa-1') for k in C), 'database dipetakan ke slot MCP database-qa-N')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
