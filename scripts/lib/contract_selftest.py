#!/usr/bin/env python3
"""Self-test "plan sebagai kontrak" (2026-12-01) sisi Python: validator plan (kunci nilai, rujukan, data pribadi literal,
siklus hidup data), add-teardown dari registry selector, readiness tahap TC & sebelum eksekusi. Profil sementara CTEST dibuat
lalu dihapus. Jalankan: python3 scripts/lib/contract_selftest.py"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
# Data uji ditulis ke folder sementara (QA_DATA_ROOT), tidak pernah ke repo.
DROOT = tempfile.mkdtemp(prefix='qa-ctest-'); os.environ['QA_DATA_ROOT'] = DROOT
ALIAS = 'CTEST'; ENV = {**os.environ, 'QA_ACTIVE_PROFILE': ALIAS, 'QA_DATA_ROOT': DROOT}
P = {'pass': 0, 'fail': 0}


def ok(c, m):
    P['pass' if c else 'fail'] += 1; print(f"{'PASS' if c else 'FAIL'}  {m}")


def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, env=ENV, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


created = []


def _art(feat, key):
    """Path artefak fitur uji lewat qa_paths (nama berprefiks, D-028)."""
    sys.path.insert(0, HERE); import qa_paths as _Q  # noqa: E402
    return _Q.artifact(os.path.join(DROOT, 'projects', ALIAS, 'features', feat), key)
def mk(path, text):
    full = os.path.join(DROOT, path); os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(text); created.append(full); return full


sec = mk(f'.secrets/{ALIAS}.env', 'E2E_BASE_URL_STAGING=http://localhost:1\nUSER_OWNER_1=x\nPASS_OWNER_1=y\nQA_TEST_RECIPIENTS=628999000111:Andi Uji Coba\n'
         'QA_TEST_RECIPIENT_ALLOWLIST=grupQA\nQA_MUTATION_MAX=full_external\nQA_REVIEWER_NAME=QA\n')
mk(f'projects/{ALIAS}/data/sets.yaml', 'staging:\n  ct:\n    ada:\n      value: "Nilai A"\n    skipme:\n      value: "<SKIP 2026-12-01: belum ada>"\n    kosong:\n      value: "<isi saat M3>"\n')
reg = {'schema': 'qa-selectors/v1', 'alias': ALIAS, 'platform': 'web', 'call_rules': [], 'ui_patterns': {}, 'known_issues': [],
       'pages': {'list': {'paths': ['/list'], 'elements': {
           'search': {'label': 'Cari', 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'confidence': 'verified'},
           'gear': {'label': 'Gear', 'action': 'click', 'target': {'selector': 'tbody tr button[aria-haspopup="dialog"]'}, 'confidence': 'inspected'},
           'toggle': {'label': 'Aktifkan', 'action': 'click', 'target': {'role': 'switch'}, 'mutation': {'category': 'state_change'}, 'confidence': 'candidate'}}}},
       'flows': {'teardown.scheduled': {'steps': ['nav:/list', 'list.search', 'list.gear', 'list.toggle'], 'values': {'list.search': '{{record}}'},
                                        'teardown': 'nonaktif', 'checks': {'list.toggle': [{'assert': 'text_visible', 'expected': 'Nonaktif'}]}}}}
mk(f'projects/{ALIAS}/knowledge/web/selectors/registry.json', json.dumps(reg))
tc_md = mk(f'projects/{ALIAS}/features/feat/02-testcases.md', """# TC

### WEB-CT-NEG-001: Upload dan kirim
- **Priority**: P2 | **Type**: Negative | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:owner}}
- **Blocked by**: —
- **Test data**: {{data.ct.ada}}, {{data.ct.skipme}}, {{secret:QA_TEST_RECIPIENTS}}, file ct_tidak_ada.csv
- **Steps**:
  1. Buka /list.
  2. Isi nama.
- **Expected**:
  - [UI] tampil

### WEB-CT-POS-002: Lengkap
- **Priority**: P2 | **Type**: Positive | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:owner}}
- **Blocked by**: —
- **Test data**: {{data.ct.ada}}
- **Steps**:
  1. Buka /list.
- **Expected**:
  - [UI] tampil
""")

try:
    # ---- readiness tahap TC ----
    code, out = run('scripts/qa_readiness.py', 'tc', tc_md)
    req = open(_art('feat', 'data_req'), encoding='utf-8').read()
    ok(code == 1 and 'Kurang' in req and 'Di-skip' in req and 'ct_tidak_ada.csv' in req, f'readiness tc: data kurang/di-skip/file hilang terdeteksi ({out.strip()[:90]})')
    ok('628999000111' not in req and 'Andi Uji Coba' not in req, 'readiness tc: nilai .secrets tidak ditulis ke laporan')
    run('scripts/qa_readiness.py', 'tc', tc_md, '--mark-blocked')
    tc_after = open(tc_md, encoding='utf-8').read()
    ok('Blocked by**: data data.ct.skipme' in tc_after.split('WEB-CT-POS-002')[0] and tc_after.split('WEB-CT-POS-002')[1].count('Blocked by**: —') == 1,
       'readiness tc --mark-blocked: hanya TC terdampak diberi Blocked by data')

    # ---- validator plan ----
    def plan_with(steps, **extra):
        p = {'schema': 'qa-plan/v1', 'platform': 'web', 'feature': 'feat', 'role': 'owner', 'mode': 'full_external', 'approval_granularity': 'plan',
             'source': {'testcases': f'projects/{ALIAS}/features/feat/02-testcases.md', 'sha256': 'x'},
             'testcases': [{'id': 'WEB-CT-POS-002', 'steps': steps}], **extra}
        f = os.path.join(DROOT, f'projects/{ALIAS}/features/feat/plans/t.plan.json'); os.makedirs(os.path.dirname(f), exist_ok=True)
        json.dump(p, open(f, 'w'), ensure_ascii=False); return f
    nav = {'id': 'S1', 'tcStep': 1, 'action': 'navigate', 'target': {'path': '/list'}}
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}}]))
    ok(code == 1 and 'wajib punya "value"' in out, 'validate: fill tanpa value ditolak (kunci nilai)')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': 'Andi Uji Coba'}]))
    ok(code == 1 and 'secara literal' in out and 'Andi' not in out, 'validate: nama penerima .secrets literal ditolak (nilai tidak dicetak)')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': 'hubungi 081198765432'}]))
    ok(code == 1 and 'nomor telepon literal' in out, 'validate: nomor telepon literal ditolak')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': '{{data.ct.ada}}'}]))
    ok(code == 1 and 'belum diganti' in out, 'validate: {{data.*}} yang belum diresolve ditolak')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': '{{secret:QA_TIDAK_ADA#1.name}}'}]))
    ok(code == 1 and 'QA_TIDAK_ADA tidak ada' in out, 'validate: key .secrets yang dirujuk harus ada')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': '{{tanggal}}'}]))
    ok(code == 1 and 'tidak dikenal' in out, 'validate: rujukan tidak dikenal ditolak')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': '{{lit:1}} {{lit:nama}}'}]))
    ok('tidak dikenal' not in out, 'validate: {{lit:X}} (teks literal parameter template) diterima')
    good = [nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': '{{secret:QA_TEST_RECIPIENTS#1.name}} {{date:+35d|id-long}}',
                  'check': [{'assert': 'toast_seen', 'expected': 'Berhasil'}]},
            {'id': 'S3', 'tcStep': 1, 'action': 'click', 'target': {'role': 'button', 'name': 'Simpan'}, 'optional': False,
             'mutation': {'category': 'external', 'record': 'QAAUTO CT {{TAG}}', 'lifecycle': 'scheduled'}}]
    pf = plan_with(good)
    code, out = run('scripts/qa_plan.py', 'validate', pf)
    ok(code == 0 and 'tanpa teardown' in out, f'validate: plan dengan rujukan sah VALID + peringatan data terjadwal tanpa teardown ({out.strip().splitlines()[-1]})')
    code, out = run('scripts/qa_plan.py', 'validate', plan_with(good[:2] + [{**good[2], 'check': [{'assert': 'kira-kira'}]}]))
    ok(code == 1 and 'check tidak valid' in out, 'validate: check dengan assert tidak dikenal ditolak')
    pf = plan_with(good)
    code, out = run('scripts/qa_plan.py', 'add-teardown', pf)
    p = json.load(open(pf))
    td = (p.get('teardown') or [{}])[0]
    ok(code == 0 and td.get('record') == 'QAAUTO CT {{TAG}}' and [s['action'] for s in td['steps']] == ['navigate', 'fill', 'click', 'click'], 'add-teardown: kasus teardown dari flow registry')
    ok(td['steps'][1].get('value') == 'QAAUTO CT {{TAG}}' and td['steps'][3]['mutation'] == {'category': 'state_change', 'allowUntagged': False, 'record': 'QAAUTO CT {{TAG}}', 'teardown': 'nonaktif'},
       'add-teardown: nilai {{record}} & mutasi state_change(nonaktif) pada record yang sama')
    code, out = run('scripts/qa_plan.py', 'validate', pf)
    ok(code == 0 and 'tanpa teardown' not in out, 'validate: setelah teardown ditambahkan, peringatan hilang')
    code, out = run('scripts/qa_plan.py', 'summary', pf)
    s = json.loads(out)
    ok(s['external_steps'] == 1 and s['secret_refs'] == ['QA_TEST_RECIPIENTS'] and s['scheduled_data'] == ['WEB-CT-POS-002/S3'], 'summary: langkah external, key .secrets dirujuk, data terjadwal')

    # ---- readiness sebelum eksekusi ----
    code, out = run('scripts/qa_readiness.py', 'run', pf)
    rd = open(pf[:-5] + '.readiness.md' if pf.endswith('.json') else pf + '.readiness.md', encoding='utf-8').read()
    ok('Kredensial role owner' in rd and 'Key dirujuk plan: QA_TEST_RECIPIENTS' in rd and 'Penerima data uji' in rd and 'Tanggal {{date:+35d' in rd and 'Senin' not in 'x',
       f'readiness run: kredensial, key dirujuk, penerima, pratinjau tanggal ({out.strip()[:80]})')
    if os.environ.get('CT_DEBUG'): print(rd)
    ok('628999000111' not in rd and 'Andi Uji Coba' not in rd and 'perlu probe' in rd.lower(), 'readiness run: tanpa nilai .secrets; target belum terbukti didaftar untuk probe')
    # ---- gerbang plan siap batch (qa_plan.py ready) ----
    gate_ok = plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'fill', 'target': {'placeholder': 'Cari nama'}, 'value': 'QAAUTO x {{TAG}}', 'check': [{'assert': 'text_visible', 'expected': 'x'}]}])
    code, out = run('scripts/qa_plan.py', 'ready', gate_ok, '--no-readiness')
    ok(code == 1 and '[OK] target selector terbukti' in out and '[BELUM] persetujuan plan' in out and 'BELUM SIAP' in out,
       'gerbang ready: target verified lolos, plan belum disetujui -> BELUM SIAP (exit 1)')
    import hashlib as _h
    ap = {'decision': 'approved', 'approved_by': 'QA', 'plan_sha256': _h.sha256(open(gate_ok, 'rb').read()).hexdigest(), 'expires_at': '2999-01-01T00:00:00Z'}
    apf = gate_ok.replace('.json', '.approval.json'); json.dump(ap, open(apf, 'w')); created.append(apf)
    code, out = run('scripts/qa_plan.py', 'ready', gate_ok, '--no-readiness')
    ok(code == 0 and 'SIAP BATCH' in out and 'run_plan.mjs' in out, 'gerbang ready: semua syarat terpenuhi -> SIAP BATCH + perintah runner (exit 0)')
    gate_new = plan_with([nav, {'id': 'S2', 'tcStep': 1, 'action': 'click', 'target': {'role': 'switch'}, 'mutation': {'category': 'state_change', 'record': 'QAAUTO x {{TAG}}'}},
                          {'id': 'S3', 'tcStep': 1, 'action': 'click', 'target': {'text': 'Tombol baru'}}])
    code, out = run('scripts/qa_plan.py', 'ready', gate_new, '--no-readiness')
    ok(code == 1 and 'BELUM_TERBUKTI' in out and 'BARU' in out and 'FASE 1 hanya untuk target berikut' in out and 'qa_probe_targets' in out,
       'gerbang ready: target candidate/baru -> daftar eksplorasi terarah (fase 1) saja')
    # ---- overlay data uji per fitur (features/<fitur>/test-data/sets.yaml) ----
    mk(f'projects/{ALIAS}/features/feat/test-data/sets.yaml', 'staging:\n  ct:\n    kosong:\n      value: "Nilai fitur"\n  ft:\n    baru:\n      value: "X"\n')
    sys.path.insert(0, HERE); import qa_paths as QP  # noqa: E402
    os.environ['QA_ACTIVE_PROFILE'] = ALIAS
    s_proj = QP.load_sets(ALIAS)[0]; s_feat, files = QP.load_sets(ALIAS, os.path.join(DROOT, f'projects/{ALIAS}/features/feat'))
    ok(s_proj['ct']['kosong']['value'] == '<isi saat M3>' and 'ft' not in s_proj, 'overlay data: tanpa fitur -> hanya sets.yaml project')
    ok(s_feat['ct']['kosong']['value'] == 'Nilai fitur' and s_feat['ct']['ada']['value'] == 'Nilai A' and s_feat['ft']['baru']['value'] == 'X' and len(files) == 2,
       'overlay data: nilai fitur menimpa project, key project lain tetap, key baru fitur ikut')
    code, out = run('scripts/qa_readiness.py', 'tc', tc_md)
    req = open(_art('feat', 'data_req'), encoding='utf-8').read()
    ok('test-data/sets.yaml' in req, 'readiness tc: laporan menyebut file overlay fitur sebagai sumber data')
    # ---- perbaikan 2026-12-09: mark-blocked per blok TC, idempoten; placeholder .secrets = Kurang; marker [MUTATION:<jenis>] ----
    with open(sec, 'a', encoding='utf-8') as fh:
        fh.write('USER_PH_1=user@example.com\nPASS_PH_1=your-password-here\nQA_PH_KEY=https://staging.example.com\n')
    tc2 = mk(f'projects/{ALIAS}/features/feat2/02-testcases.md', """# TC2

### WEB-CT2-NEG-001: Sudah diblokir Q, butuh data yang di-skip
- **Priority**: P2 | **Type**: Negative | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:owner}}
- **Blocked by**: Q-01
- **Test data**: {{data.ct.skipme}}
- **Steps**:
  1. Buka /list.
- **Expected**:
  - [UI] tampil

### WEB-CT2-POS-002: Tidak butuh data kurang
- **Priority**: P2 | **Type**: Positive | **Status**: Ready
- **Platforms**: web
- **Role**: {{role:owner}}
- **Blocked by**: —
- **Test data**: {{data.ct.ada}}
- **Steps**:
  1. Buka /list.
- **Expected**:
  - [UI] tampil

### WEB-CT2-NEG-003: Akun & key masih placeholder
- **Priority**: P2 | **Type**: Negative | **Status**: Ready
- **Platforms**: web, android
- **Role**: {{role:ph}}
- **Blocked by**: —
- **Test data**: {{secret:QA_PH_KEY}}
- **Steps**:
  1. Klik tombol Simpan. [MUTATION:update]
  2. Klik tombol Kirim. [MUTATION]
  3. Klik tombol Hapus.
- **Expected**:
  - [UI] tampil
""")
    run('scripts/qa_readiness.py', 'tc', tc2, '--mark-blocked')
    t1 = open(tc2, encoding='utf-8').read(); b = t1.split('### ')
    ok('Blocked by**: Q-01; data data.ct.skipme' in b[1] and 'Blocked by**: —' in b[2] and 'data ' in b[3].split('Blocked by**:')[1].split('\n')[0],
       'mark-blocked: TC ber-Q-xx ditambah "; data ...", TC berikutnya tidak tersentuh, TC placeholder ikut diblokir')
    run('scripts/qa_readiness.py', 'tc', tc2, '--mark-blocked')
    t2 = open(tc2, encoding='utf-8').read()
    ok(t2 == t1 and t2.count('data data.ct.skipme') == 1, 'mark-blocked: dijalankan ulang tidak menggandakan klausa (idempoten)')
    req2 = open(_art('feat2', 'data_req'), encoding='utf-8').read()
    ok('role:ph' in req2 and 'secret:QA_PH_KEY' in req2 and 'placeholder' in req2 and 'your-password-here' not in req2 and 'staging.example.com' not in req2,
       'readiness tc: akun & key bernilai placeholder dinilai Kurang, nilai tidak ditulis ke laporan')
    code, out = run('agents/skills/mobile-qa-execution/scripts/parse_mobile_testcase.py', tc2, '--platform', 'android')
    try:
        js = json.loads(out[out.index('{'):]); tcs = js.get('testcases') or []
        mt = next((t for t in tcs if t.get('id') == 'WEB-CT2-NEG-003'), None)
    except Exception:
        mt = None
    ok(mt is not None and mt.get('mutation_steps') == [1, 2] and mt.get('suspected_mutation_steps') == [3],
       'parser mobile: [MUTATION:<jenis>] & [MUTATION] dikenali; langkah mutasi tanpa marker tetap dicurigai')
finally:
    shutil.rmtree(DROOT, ignore_errors=True)  # hanya folder sementara

print(f"\n{P['pass']} PASS, {P['fail']} FAIL"); sys.exit(1 if P['fail'] else 0)
