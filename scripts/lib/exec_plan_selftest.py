#!/usr/bin/env python3
"""Selftest rencana eksekusi (exec_plan.py, qa_exec_plan.py, qa_resource.py, qa_manual_results.py). Semua di folder sementara."""
import json, os, shutil, subprocess, sys, tempfile
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import exec_plan as XP  # noqa: E402
from tc_parser import parse  # noqa: E402

P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)


def tc(i, typ='POS', prio='P2', extra='', steps=('Buka halaman.', 'Klik "Simpan".'), exp=('[UI] Tampil "OK".',), role='owner'):
    s = '\n'.join(f'  {n}. {x}' for n, x in enumerate(steps, 1)); e = '\n'.join(f'  - {x}' for x in exp)
    return (f'### WEB-X-{typ}-{i:03d}: Kasus {i}\n- **Covers**: AC-1{i:02d}\n- **Priority**: {prio} | **Type**: Functional | **Status**: Ready\n'
            f'- **Platforms**: web\n- **Role**: {{{{role:{role}}}}}\n{extra}- **Steps**:\n{s}\n- **Expected**:\n{e}\n')


ANALYSIS = '| X-RSK-001 | risiko | High | Medium | High | 3 | Financial | uji | AC-102–AC-103 |\n'
PROJECT = {'roles': {'owner': {'accounts': ['OWNER_1']}, 'vip': {'accounts': ['VIP_1']}},
           'platform_accounts': {'web': {'owner': 'OWNER_1', 'vip': 'VIP_1'}}}

# ---------- kelas & wave ----------
md = (tc(1, extra='- **Tags**: smoke\n') + tc(2, prio='P1') + tc(3) + tc(4, 'NEG') + tc(5, 'BVA') + tc(6, 'NEG', 'P4') + tc(7, 'EXP', 'P3')
      + tc(8, extra='- **Integrasi**: meta\n') + tc(9, steps=('Kirim pesan. [MUTATION:external]',)) + tc(10, steps=('Bayar. [MUTATION:financial]',))
      + tc(11, extra='- **Integrasi**: payment-gateway\n- **Exec class**: core (alasan: fitur ini adalah integrasinya)\n'))
tcs = parse(md); pl = XP.build(tcs, PROJECT, {}, ANALYSIS)
W = {r['id'].split('-', 2)[2]: (r['class'], r['wave']) for r in pl.rows}
ok(W['POS-001'] == ('smoke', 'W0'), 'tag smoke -> W0 smoke')
ok(W['POS-002'] == ('core', 'W1') and W['POS-003'] == ('core', 'W1'), 'P1 / AC berisiko High (AC-102–AC-103 diekspansi) -> core W1')
ok(W['NEG-004'] == ('negative', 'W3') and W['BVA-005'] == ('edge', 'W3') and W['NEG-006'] == ('extended', 'W3'), 'NEG/BVA/non-POS P4 -> W3')
ok(W['EXP-007'] == ('exploratory', 'W5'), 'EXP -> W5')
ok(W['POS-008'][1] == 'W4' and W['POS-009'][1] == 'W4', 'Integrasi / [MUTATION:external] -> W4 integration')
ok(W['POS-010'] == ('happy', 'W2'), '[MUTATION:financial] saja tidak menjadikan integrasi')
ok(W['POS-011'] == ('core', 'W1') and not pl.errors, 'Integrasi dengan core (alasan: …) diterima')
ok([r['wave'] for r in pl.rows] == sorted(r['wave'] for r in pl.rows), 'urutan mengikuti wave W0 → W5')

# ---------- validasi ----------
bad = parse(tc(1, extra='- **Integrasi**: meta\n- **Exec class**: core\n') + tc(2, extra='- **Depends on**: WEB-X-POS-099\n')
            + tc(3, extra='- **Tags**: smoke\n- **Depends on**: WEB-X-NEG-004\n') + tc(4, 'NEG') + tc(5, extra='- **Exec class**: kilat\n'))
e = ' | '.join(XP.build(bad, PROJECT, {}, '').errors)
ok('tanpa alasan pengecualian' in e and 'WEB-X-POS-099 tidak ada' in e and 'smoke tidak boleh' in e and 'tidak dikenal' in e,
   'check: integrasi tanpa alasan, Depends on hilang, smoke→non-smoke, kelas tak dikenal')
cyc = parse(tc(1, extra='- **Depends on**: WEB-X-POS-002\n') + tc(2, extra='- **Depends on**: WEB-X-POS-001\n'))
ok(any(x.startswith('Siklus') for x in XP.build(cyc, PROJECT, {}, '').errors), 'check: siklus Depends on')

# ---------- dependensi & sesi ----------
dep = parse(tc(1, 'NEG', extra='- **Depends on**: WEB-X-POS-002\n') + tc(2, extra='- **Integrasi**: meta\n') + tc(3, 'NEG') + tc(4, 'NEG', role='vip'))
pl = XP.build(dep, PROJECT, {}, '')
o = {r['id']: r for r in pl.rows}
ok(o['WEB-X-NEG-001']['wave'] == 'W4' and o['WEB-X-NEG-001']['order'] > o['WEB-X-POS-002']['order'] and pl.shifts,
   'Depends on ke TC W4 menggeser TC W3 ke W4 (dengan alasan) dan urutan topologis')
ok(o['WEB-X-NEG-004']['session'] == 'web · vip · VIP_1', 'sesi = platform · role · akun dari project.yaml')

# ---------- estimasi ----------
t = parse(tc(1, steps=('Buka.', 'Baca kode OTP dari WhatsApp lalu masukkan.', 'Bayar. [MUTATION:financial]'),
             exp=('[UI] a', '[DB] b', '[API] c')))[0]
c = XP.coefficients({})
ok(XP.est_manual(t, c, XP.LAYERS) == 2 + 5 + 3 * 0.75 + 3 * 0.5 + 2 + 1, 'Est = prep + group_prep + langkah + expected + manual + mutasi')
ok(XP.est_manual(t, c, ['ui']) == 2 + 5 + 3 * 0.75 + 1 * 0.5 + 2 + 1, '--layers ui: expected DB/API tidak dihitung (D-032)')
ok(XP.coefficients({'estimation': {'step': 1.5}})['step'] == 1.5, 'koefisien ditimpa project.yaml › estimation')

# ---------- sumber daya & jadwal ----------
RES = {'kinds': {'otp': {'quota_per_day': 2, 'cooldown_min': 3, 'reset': '00:00'}},
       'one_shot': [{'account': 'OWNER_1', 'state': 'belum verified', 'needed_by': ['WEB-X-NEG-005'], 'changed_by': ['WEB-X-POS-004']}]}
rs = parse(''.join(tc(i, extra='- **Resources**: otp:1@owner\n') for i in (1, 2, 3)) + tc(4) + tc(5, 'NEG'))
pl = XP.build(rs, PROJECT, RES, '')
o = {r['id']: r for r in pl.rows}
ok(sorted(o[f'WEB-X-POS-00{i}']['day'] for i in (1, 2, 3)) == [1, 1, 2] and any('kuota otp@OWNER_1 habis' in s for s in pl.shifts),
   'kuota otp 2/hari: TC ke-3 digeser ke hari 2 dengan alasan')
ok(o['WEB-X-POS-004']['order'] > o['WEB-X-NEG-005']['order'] and o['WEB-X-POS-004']['wave'] == 'W3',
   'status akun sekali jalan: changed_by dijadwalkan setelah needed_by')
pl2 = XP.build(rs, PROJECT, RES, '', used_today={('otp', 'OWNER_1'): 2})
ok(all(r['day'] >= 2 for r in pl2.rows if r['resources']), 'pemakaian hari ini dari ledger mengurangi kuota hari 1')
ok(any(r.get('wait') == 3 for r in pl.rows), 'jeda cooldown dihitung pada pemakaian kedua di hari yang sama')

# ---------- CLI end-to-end ----------
TMP = tempfile.mkdtemp(prefix='qa-xp-'); ENV = {**os.environ, 'QA_DATA_ROOT': TMP}
try:
    fd = os.path.join(TMP, 'projects', 'zproj', 'features', 'fx'); os.makedirs(fd)
    open(os.path.join(TMP, 'projects', 'zproj', 'project.yaml'), 'w').write(
        'slug: zproj\nroles:\n  owner: { accounts: [OWNER_1] }\nplatform_accounts:\n  web: { owner: OWNER_1 }\n')
    import yaml
    yaml.safe_dump(RES, open(os.path.join(TMP, 'projects', 'zproj', 'resources.yaml'), 'w'))
    body = md.replace('{{role:vip}}', '{{role:owner}}')
    open(os.path.join(fd, '02-testcases.md'), 'w').write('# TC fx\n\n' + body)
    open(os.path.join(fd, '01-analysis.md'), 'w').write(ANALYSIS)
    run = lambda *a: subprocess.run([sys.executable, *a], capture_output=True, text=True, env=ENV)
    S = lambda n: os.path.join(ROOT, 'scripts', n)
    r = run(S('qa_exec_plan.py'), 'check', fd); ok(r.returncode == 0, 'check OK pada suite valid')
    r = run(S('qa_exec_plan.py'), 'build', fd, '--layers', 'ui'); ok(r.returncode == 0, 'build OK')
    xp = os.path.join(fd, 'zproj_fx_03-execution-plan.xlsx')
    ok(os.path.exists(xp) and os.path.exists(xp.replace('.xlsx', '.md')), 'keluaran berprefiks <slug>_<fitur>_03-execution-plan.md/.xlsx')
    from openpyxl import load_workbook
    wb = load_workbook(xp); ok(wb.sheetnames == ['Ringkasan', 'Urutan Eksekusi', 'Riwayat Hasil'], 'xlsx: Ringkasan, Urutan Eksekusi, Riwayat Hasil')
    src = open(os.path.join(fd, '02-testcases.md')).read()
    ok('- **Eksekusi**: W0 · #001 · ' in src and src.count('- **Eksekusi**:') == len(tcs), 'writeback baris Eksekusi ke setiap TC')
    run(S('qa_exec_plan.py'), 'build', fd)
    ok(open(os.path.join(fd, '02-testcases.md')).read().count('- **Eksekusi**:') == len(tcs), 'build ulang tidak menggandakan baris Eksekusi')
    ok(json.load(open(os.path.join(fd, 'reports', 'exec_plan_options.json')))['layers'] == 'ui', 'opsi --layers disimpan & dipakai ulang')
    ws = wb['Urutan Eksekusi']; h = [x.value for x in ws[1]]; col = lambda n: h.index(n) + 1
    for i, (res, dur) in enumerate([('PASSED', 10), ('FAILED', 12), ('PASSED', 8), ('BLOCKED', None), ('PASSED', 11), ('PASSED', 9)], 2):
        ws.cell(i, col('Hasil'), res); ws.cell(i, col('Durasi aktual (mnt)'), dur); ws.cell(i, col('Penguji'), 'QA')
    ws.cell(8, col('Catatan'), 'belum diimpor'); wb.save(xp)
    r = run(S('qa_manual_results.py'), 'import', xp)
    idx = json.load(open(os.path.join(fd, 'runs', 'index.json')))
    rd = os.path.join(TMP, idx['runs'][0]['path'])
    ok(r.returncode == 0 and idx['runs'][0]['executor'] == 'manual' and os.path.exists(os.path.join(rd, 'report_data.json')),
       'impor manual -> run standar terdaftar di runs/index.json')
    ok('FAILED tanpa Kategori gagal' in r.stdout, 'FAILED tanpa kategori diberi peringatan')
    r = run(S('qa_manual_results.py'), 'import', xp); ok('sudah diimpor' in r.stdout, 'impor ulang baris yang sama dilewati')
    run(S('qa_exec_plan.py'), 'build', fd, '--no-writeback')
    wb = load_workbook(xp); ws = wb['Urutan Eksekusi']; rows = [dict(zip(h, x)) for x in ws.iter_rows(min_row=2, values_only=True)]
    ok(rows[0]['Status terakhir'] == 'PASSED' and rows[1]['Status terakhir'] == 'FAILED', 'status terakhir dari run manual tampil di Urutan Eksekusi')
    ok(rows[0]['Hasil'] == 'PASSED' and rows[6]['Catatan'] == 'belum diimpor', 'isian manual dipertahankan saat build ulang')
    ok(wb['Riwayat Hasil'].max_row == 7, 'Riwayat Hasil berisi 6 hasil manual')
    json.dump({'skip': {rows[1]['ID TC'] if 'ID TC' in rows[1] else list(rows[1].values())[4]: 'keputusan user (selftest)'}}, open(os.path.join(fd, 'runs', 'tc_skip.json'), 'w'))
    r = run(S('qa_exec_plan.py'), 'build', fd, '--no-writeback')
    ok('tidak dijadwalkan karena keputusan user' in r.stdout, 'TC di runs/tc_skip.json tidak dijadwalkan (peringatan berisi daftar)')
    os.remove(os.path.join(fd, 'runs', 'tc_skip.json'))
    r = run(S('qa_exec_plan.py'), 'calibrate', fd, '--apply')
    ok(r.returncode == 0 and 'estimation: {' in open(os.path.join(TMP, 'projects', 'zproj', 'project.yaml')).read(), 'calibrate --apply (≥5 sampel) menulis project.yaml › estimation')
    r = run(S('qa_resource.py'), 'use', fd, 'otp:1@owner'); r2 = run(S('qa_resource.py'), 'budget', fd)
    ok('OWNER_1' in r2.stdout and '1' in r2.stdout, 'qa_resource use + budget')
    open(os.path.join(fd, '02-testcases.md'), 'a').write('\n' + tc(20, extra='- **Resources**: sms:1@owner\n'))
    r = run(S('qa_resource.py'), 'validate', fd); ok(r.returncode == 1 and 'sms' in r.stdout, 'validate: jenis Resources tak dikenal = error')
    open(os.path.join(fd, '02-testcases.md'), 'a').write('\n' + tc(21, extra='- **Depends on**: WEB-X-POS-099\n'))
    r = run(S('qa_exec_plan.py'), 'build', fd); ok(r.returncode == 1 and 'TIDAK dibuat' in r.stdout, 'build menolak bila ada error check')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
# rantai state (D-049): anggota berurutan tanpa disela, wave disamakan
_c = parse(tc(1, prio='P1', extra='- **Chain**: S500 · 2\n') + tc(2, prio='P3', extra='- **Chain**: S500 · 1\n') + tc(3, prio='P2'))
_cp = XP.build(_c)
_ids = [r['id'] for r in _cp.rows]
ok(_ids.index('WEB-X-POS-001') == _ids.index('WEB-X-POS-002') + 1, f'rantai: anggota #2 langsung sesudah #1, tidak disela TC lain ({_ids})')
ok(len({r['day'] for r in _cp.rows if r['id'] in ('WEB-X-POS-001', 'WEB-X-POS-002')}) == 1, 'rantai: satu hari')
# TC usang tidak dijadwalkan
_tcs = parse(tc(1) + tc(2).replace('**Status**: Ready', '**Status**: Deprecated'))
_pl = XP.build(_tcs)
ok([r['id'] for r in _pl.rows] == ['WEB-X-POS-001'] and _pl.deprecated == ['WEB-X-POS-002'], 'TC Deprecated tidak dijadwalkan & dicatat di peringatan')
# ledger kuota dibaca lintas fitur satu project (kuota per akun, bukan per fitur)
_fa = os.path.join(TMP, 'projects', 'lx', 'features', 'fa'); _fb = os.path.join(TMP, 'projects', 'lx', 'features', 'fb')
for _d, _n in ((_fa, 2), (_fb, 3)):
    os.makedirs(os.path.join(_d, 'runs'), exist_ok=True)
    open(os.path.join(_d, 'runs', 'resource_usage.jsonl'), 'w').write(json.dumps({'kind': 'otp', 'account': 'OWNER_1', 'n': _n, 't': datetime.now().isoformat(timespec='seconds')}) + '\n')
_u = XP.usage_in_period(XP.read_ledger(_fa), {'otp': {'quota_per_day': 5, 'reset': '00:00'}}, datetime.now())
ok(_u.get(('otp', 'OWNER_1')) == 5, f'pemakaian OTP fitur lain di project yang sama ikut terhitung (5 = 2 + 3; dapat {_u})')
_now = datetime.now().astimezone(); _utc = _now.astimezone(__import__('datetime').timezone.utc)
_u2 = XP.usage_in_period([{'kind': 'wd', 'account': 'A', 'n': 1, 't': _utc.isoformat(timespec='seconds')}], {'wd': {'reset': '00:00'}}, _now.replace(tzinfo=None))
ok(_u2.get(('wd', 'A')) == 1 or _now.hour * 60 + _now.minute < abs(_now.utcoffset().total_seconds()) / 60, 'waktu ber-offset (UTC) dikonversi ke lokal sebelum dibandingkan dengan reset')

print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
