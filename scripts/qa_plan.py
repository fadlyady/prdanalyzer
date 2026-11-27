#!/usr/bin/env python3
"""Plan eksekusi per run (skema qa-plan/v1) — kesepakatan tertulis: hanya yang direncanakan & disetujui user yang dijalankan.

Aturan (keputusan user 26-27 Nov 2026):
  - 1 run = 1 role. TC yang menyebut beberapa role (skenario sama) masuk ke plan setiap role; TC role lain = NOT IN SCOPE run ini.
  - Izin mutasi ditanyakan SEKALI di awal: plan mendaftar setiap langkah create/update/delete/ubah status. Mutasi yang tidak
    dideklarasikan tetap diblokir walau mode full. Ubah/hapus data yang SUDAH ADA (bukan buatan run) hanya bila datanya tertulis
    di skenario TC (mutation.allowUntagged + mutation.data yang muncul di teks TC).
  - TC yang tidak siap (Status bukan Ready / Blocked by Q-PM) tidak dijalankan -> BLOCKED.
  - Setiap langkah plan menunjuk langkah TC (tcStep) atau baris Expected (tcExpected); langkah TC yang tidak diimplementasikan = error.

  python3 scripts/qa_plan.py init <02-testcases.md> --platform web|android --role <role> [--mode safe|full|full_external|ask]
                                  [--granularity plan|tc|action] [--tc ID,ID] [--include-draft] [--out <plan.json>] [--force]
  python3 scripts/qa_plan.py validate <plan.json>   -> skema, langkah vs TC, deklarasi mutasi & data, drift file TC
  python3 scripts/qa_plan.py summary <plan.json>    -> ringkasan scope, mutasi, aksi device, langkah manual (bahan persetujuan)
  python3 scripts/qa_plan.py migrate <plan-lama.json> --testcases <02-testcases.md> --role <role>   (plan mobile lama -> v1)
Setujui: node scripts/qa_plan_approve.mjs <plan.json>   (dialog di komputer user; plan berubah = wajib setujui ulang)
"""
import hashlib, json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse, roles_of, depends_of, not_ready_reason  # noqa: E402

ACTIONS = ['navigate', 'click', 'dblclick', 'fill', 'select', 'check', 'uncheck', 'press', 'keyboard', 'upload', 'hover', 'reload', 'scroll', 'wait_for_selector']
MOB_ACTIONS = ['tap', 'long_press', 'double_tap', 'type', 'clear', 'scroll', 'swipe', 'back', 'hide_keyboard', 'press_key', 'wait']
MOB_ASSERTS = ['visible', 'not_visible', 'contains_text', 'screen_title', 'enabled', 'disabled', 'count_at_least', 'toast_contains', 'seen_text', 'not_seen_text']
MOB_DEVICE = ['rotate_landscape', 'rotate_portrait', 'background', 'kill_relaunch', 'network_off', 'network_on', 'font_scale', 'dark_mode_on',
              'dark_mode_off', 'revoke_permission', 'grant_permission', 'permission_dialog', 'camera_video', 'save_latest_video', 'idle_wait', 'activate_app', 'restore']
MOB_KINDS = ['do', 'assert', 'anyOf', 'ifVisible', 'device', 'home', 'capture', 'remember', 'manual', 'inspect', 'ensureApp']
RISK = ['navigation', 'create', 'state_change', 'update', 'delete', 'external', 'session_end', 'financial']
MUT_WORDS = re.compile(r'\b(simpan|hapus|kirim|ubah|edit|aktifkan|nonaktifkan|tambah|buat|submit|delete|save|send|archive|arsipkan|closing|handover|assign)\b', re.I)
PLATFORM_PREFIX = {'WEB': 'web', 'MOB': 'android', 'MOBILE': 'android', 'AND': 'android', 'ANDROID': 'android', 'IOS': 'ios'}


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def rel(p):
    return os.path.relpath(os.path.abspath(p), ROOT)


def opt(args, k, d=None):
    return args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else d


def platforms_of(tc):
    raw = (tc.get('platforms') or '').lower()
    if raw:
        out = set()
        for p in re.split(r'[,/;\s]+', raw):
            if p in ('web', 'browser'): out.add('web')
            elif p in ('android', 'mobile', 'mob'): out.add('android')
            elif p == 'ios': out.add('ios')
        return out
    pre = re.split(r'[-_]', tc['id'], maxsplit=1)[0].upper()
    if pre in PLATFORM_PREFIX: return {PLATFORM_PREFIX[pre]}
    if pre in ('API', 'DB', 'BE', 'SVC', 'JOB', 'CLI'): return set()
    return {'web'}  # format lama tanpa Platforms & prefix: dianggap web (perilaku runner lama)


def layer_of(line):
    m = re.match(r'^\s*\[([A-Za-z]+)', line or '')
    return (m.group(1).upper() if m else 'UI')


def tc_text(tc):
    return ' '.join([tc.get('title', ''), *(tc.get('steps') or []), *(tc.get('precondition') or []), *(tc.get('expected') or []),
                     tc.get('test_data') or '', tc.get('description') or '']).lower()


def iter_steps(steps, prefix=''):
    """Semua langkah termasuk cabang ifVisible then/else (android)."""
    for s in steps or []:
        yield s
        if isinstance(s, dict):
            for k in ('then', 'else'):
                if isinstance(s.get(k), list):
                    yield from iter_steps(s[k])


def cmd_init(args):
    src = args[0]
    platform = (opt(args, '--platform', 'web') or 'web').lower()
    if platform not in ('web', 'android'):
        sys.exit('--platform harus web atau android')
    all_tcs = parse(open(src, encoding='utf-8').read())
    tcs = [t for t in all_tcs if platform in platforms_of(t)]
    only = [x.strip() for x in (opt(args, '--tc') or '').split(',') if x.strip()]
    if only:
        tcs = [t for t in tcs if t['id'] in only]
    if not tcs:
        sys.exit(f'Tidak ada test case {platform} di file ini (cek field Platforms / prefix ID).')
    roles = sorted({r for t in tcs for r in roles_of(t.get('role'))})
    role = (opt(args, '--role') or '').strip().lower()
    if not role:
        if len(roles) == 1:
            role = roles[0]
        else:
            sys.exit(f'1 run = 1 role. TC di file ini memakai role: {", ".join(roles) or "(kosong)"}. Buat plan per role dengan --role <role>.')
    feature = os.path.basename(os.path.dirname(os.path.abspath(src)))
    slug = re.sub(r'[^a-z0-9_-]+', '-', role)
    out = opt(args, '--out') or os.path.join(os.path.dirname(os.path.abspath(src)), 'plans', f'{feature}.{platform}.{slug}.plan.json')
    plan = {
        'schema': 'qa-plan/v1', 'platform': platform, 'feature': feature, 'role': role, 'account': None,
        'source': {'testcases': rel(src), 'sha256': sha(src)},
        'mode': opt(args, '--mode', 'safe'), 'approval_granularity': opt(args, '--granularity', 'plan'),
        'created_at': datetime.now().isoformat(timespec='seconds'),
        'notes': ('Isi action/target (web: dari qa_snapshot) atau do/assert/target (android: id/label dari ui-knowledge/qa_inspect_screen). '
                  'Setiap langkah menunjuk tcStep (nomor langkah TC, atau "pre" untuk navigasi persiapan) / tcExpected (nomor baris Expected). '
                  'Deklarasikan setiap mutasi di "mutation"; ubah/hapus data yang sudah ada wajib allowUntagged:true + data:"<nama data persis seperti di TC>".'),
        'testcases': [], 'not_in_scope': [], 'blocked': [], 'setup': [], 'teardown': [], 'charters': [],
    }
    if platform == 'android':
        plan.update({'installPolicy': 'use_installed', 'supportFiles': []})
    include_draft = '--include-draft' in args
    for t in tcs:
        troles = roles_of(t.get('role'))
        if role not in troles:
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': f'role {", ".join(troles) or "(kosong)"} — jalankan di run role tersebut'})
            continue
        why = not_ready_reason(t)
        if why and not (include_draft and why.startswith('Status')):
            plan['blocked'].append({'id': t['id'], 'title': t.get('title', ''), 'priority': t.get('priority', ''), 'reason': why})
            continue
        steps = []
        for i, s in enumerate(t.get('steps') or [], 1):
            m = re.search(r'\[MUTATION(?::([a-z_]+))?\]', s, re.I)
            desc = re.sub(r'\s*\[MUTATION[^\]]*\]', '', s).strip()
            st = {'id': f'S{i}', 'tcStep': i, 'desc': desc}
            st.update({'action': 'TODO', 'target': {}} if platform == 'web' else {'do': 'TODO', 'target': {}})
            if m:
                st['mutation'] = {'category': (m.group(1) or 'create').lower(), 'allowUntagged': False}
            steps.append(st)
        layers_out = []
        for j, e in enumerate(t.get('expected') or [], 1):
            lay = layer_of(e)
            if lay != 'UI':
                layers_out.append(lay)
            elif platform == 'android':
                steps.append({'id': f'E{j}', 'tcExpected': j, 'desc': re.sub(r'^\s*\[UI\]\s*', '', e), 'assert': 'TODO', 'target': {}})
        entry = {'id': t['id'], 'title': t.get('title', ''), 'priority': t.get('priority', ''), 'roles': troles,
                 'depends_on': depends_of(t), 'steps': steps, 'expected': t.get('expected') or []}
        if layers_out:
            entry['layers_not_in_scope'] = sorted(set(layers_out))
        plan['testcases'].append(entry)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out) and '--force' not in args:
        sys.exit(f'{rel(out)} sudah ada (pakai --force untuk menimpa).')
    json.dump(plan, open(out, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    todo = sum(len(t['steps']) for t in plan['testcases'])
    print(f'Kerangka plan: {rel(out)} — role {role}, {len(plan["testcases"])} TC {platform} ({todo} langkah perlu diisi), '
          f'{len(plan["blocked"])} BLOCKED (belum siap), {len(plan["not_in_scope"])} NOT IN SCOPE (role lain).')
    others = [r for r in roles if r != role]
    if others:
        print(f'Role lain di file ini: {", ".join(others)} -> buat plan/run terpisah (--role <role>).')


def _check_mutation(m, loc, plan, src_tc, errs, warns):
    if m.get('category') not in RISK: errs.append(f'{loc}: mutation.category tidak valid')
    if m.get('category') == 'financial': warns.append(f'{loc}: finansial tetap diblokir kecuali QA_FINANCIAL_SANDBOX=true')
    if m.get('category') == 'external' and plan.get('mode') not in ('full_external', 'ask'): errs.append(f'{loc}: external butuh mode full_external/ask')
    if m.get('allowUntagged'):
        data = str(m.get('data') or '').strip()
        if not data:
            errs.append(f'{loc}: allowUntagged (ubah/hapus data yang sudah ada) wajib menyebut mutation.data — nama data persis seperti di skenario TC')
        elif src_tc is not None and data.lower() not in tc_text(src_tc):
            errs.append(f'{loc}: data "{data}" tidak tertulis di skenario TC — data di luar skenario tidak boleh diubah/dihapus')
    if plan.get('mode') == 'safe' and m.get('category') != 'navigation':
        warns.append(f'{loc}: mode safe -> mutasi ini tidak dijalankan (PARTIAL)')


def _check_android_step(s, loc, errs, warns):
    kinds = [k for k in MOB_KINDS if k in s] + (['targets'] if 'targets' in s and 'do' in s else [])
    if not any(k in s for k in MOB_KINDS):
        errs.append(f'{loc}: jenis langkah tidak dikenal (pakai salah satu: {", ".join(MOB_KINDS)})'); return
    if s.get('do') == 'TODO' or s.get('assert') == 'TODO':
        errs.append(f'{loc}: langkah belum diisi (TODO)'); return
    if 'do' in s and s['do'] not in MOB_ACTIONS: errs.append(f'{loc}: do "{s["do"]}" tidak valid')
    if 'assert' in s and s['assert'] not in MOB_ASSERTS: errs.append(f'{loc}: assert "{s["assert"]}" tidak valid')
    if 'device' in s and s['device'] not in MOB_DEVICE: errs.append(f'{loc}: device "{s["device"]}" tidak valid')
    tgts = [s.get('target') or {}] + list(s.get('targets') or [])
    if any(isinstance(t, dict) and t.get('xy') for t in tgts):
        if s.get('mutation') or s.get('isMutation'): errs.append(f'{loc}: koordinat mentah (xy) dilarang untuk mutasi')
        else: warns.append(f'{loc}: target koordinat (xy) -> LOW CONFIDENCE')
    if s.get('isMutation') or s.get('mutationType'):
        errs.append(f'{loc}: pakai "mutation": {{"category": ...}} (isMutation/mutationType format lama)')
    del kinds


def validate(plan_path):
    errs, warns = [], []
    try:
        plan = json.load(open(plan_path, encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        return None, [f'bukan JSON valid: {e}'], []
    platform = plan.get('platform')
    if plan.get('schema') != 'qa-plan/v1': errs.append('schema harus qa-plan/v1')
    if platform not in ('web', 'android'): errs.append('platform harus web|android')
    if not str(plan.get('role') or '').strip(): errs.append('role wajib diisi (1 run = 1 role)')
    if plan.get('mode') not in ('safe', 'ask', 'full', 'full_external'): errs.append('mode harus safe|ask|full|full_external')
    if plan.get('approval_granularity') not in ('plan', 'tc', 'action'): errs.append('approval_granularity harus plan|tc|action')
    for legacy in ('allowMutation', 'mutationMode', 'dataTag'):
        if legacy in plan: errs.append(f'field lama "{legacy}" tidak dipakai lagi — izin mutasi = "mode" plan yang disetujui di awal')
    role = str(plan.get('role') or '').lower()
    src = (plan.get('source') or {}).get('testcases')
    src_map = None
    if src and os.path.exists(os.path.join(ROOT, src)):
        sp = os.path.join(ROOT, src); src_map = {t['id']: t for t in parse(open(sp, encoding='utf-8').read())}
        if (plan.get('source') or {}).get('sha256') != sha(sp):
            warns.append(f'file test case berubah sejak plan dibuat ({src}) — pastikan langkah plan masih sesuai.')
    elif src:
        warns.append(f'file sumber {src} tidak ditemukan.')
    else:
        errs.append('source.testcases wajib (plan harus berasal dari file test case)')
    ids = set()
    groups = [('tc', plan.get('testcases') or []), ('setup', plan.get('setup') or []), ('teardown', plan.get('teardown') or []), ('charter', plan.get('charters') or [])]
    for kind, cases in groups:
        for c in cases:
            if not isinstance(c, dict) or c.get('charterSlot') or c.get('setupRef'):
                continue  # penanda urutan (charter/setup inline)
            cid = c.get('id')
            if not cid: errs.append(f'kasus {kind} tanpa id'); continue
            if cid in ids: errs.append(f'id ganda {cid}')
            ids.add(cid)
            src_tc = (src_map or {}).get(cid) if kind == 'tc' else None
            if kind == 'tc' and src_map is not None:
                if src_tc is None: errs.append(f'{cid} tidak ada di file test case sumber'); continue
                tr = roles_of(src_tc.get('role'))
                if role and tr and role not in tr: errs.append(f'{cid}: TC untuk role {", ".join(tr)}, bukan role run ini ({role}) — 1 run = 1 role')
            if kind == 'charter':
                if platform == 'web' and not all(a in ACTIONS for a in c.get('allowed_actions') or ['x']): errs.append(f'{cid}: allowed_actions tidak valid')
                for s in iter_steps(c.get('steps')):
                    if s.get('mutation'): errs.append(f'{cid}: charter tidak boleh memutasi data')
                if platform == 'web': continue
            if kind == 'setup' and not c.get('purpose'):
                errs.append(f'{cid}: setup wajib "purpose" (data apa yang disiapkan & untuk TC mana) — tampil di persetujuan')
            if kind == 'tc' and not c.get('steps'): errs.append(f'{cid}: tidak ada langkah')
            sids, covered, cov_exp, has_trace = set(), set(), set(), False
            for s in iter_steps(c.get('steps')):
                if not isinstance(s, dict): errs.append(f'{cid}: langkah bukan objek'); continue
                sid = s.get('id'); loc = f'{cid}/{sid}'
                if not sid or sid in sids: errs.append(f'{cid}: step id kosong/ganda ({sid})')
                sids.add(sid)
                if 'tcStep' in s or 'tcExpected' in s: has_trace = True
                if 'tcStep' in s: covered.add(str(s['tcStep']))
                if 'tcExpected' in s: cov_exp.add(int(s['tcExpected']) if str(s['tcExpected']).isdigit() else s['tcExpected'])
                if platform == 'web':
                    if s.get('action') not in ACTIONS: errs.append(f'{loc}: action "{s.get("action")}" belum diisi/tidak valid')
                    t = s.get('target') or {}
                    if s.get('action') == 'navigate' and not (t.get('path') or t.get('urlVar')): errs.append(f'{loc}: navigate butuh target.path / target.urlVar')
                    elif s.get('action') not in ('reload', 'keyboard', 'scroll', 'navigate') and not t: errs.append(f'{loc}: target kosong')
                    if t.get('url'): errs.append(f'{loc}: jangan simpan URL lengkap di plan — pakai path atau urlVar')
                else:
                    _check_android_step(s, loc, errs, warns)
                    if 'manual' in s or s.get('manualFallback'): warns.append(f'{loc}: langkah MANUAL QA — hasil TC maksimal PASSED (LOW CONFIDENCE)')
                m = s.get('mutation')
                if m: _check_mutation(m, loc, plan, src_tc, errs, warns)
                elif kind == 'tc' and MUT_WORDS.search(s.get('desc', '')) and not s.get('assert') and s.get('action') != 'navigate':
                    warns.append(f'{loc}: deskripsi terdengar seperti mutasi tetapi tidak dideklarasikan ("{s.get("desc", "")[:50]}")')
                if kind == 'tc' and not ('tcStep' in s or 'tcExpected' in s) and platform == 'android' and not any(k in s for k in ('home', 'capture', 'inspect', 'ensureApp')):
                    errs.append(f'{loc}: tidak menunjuk langkah TC (tcStep) / baris Expected (tcExpected) — langkah di luar skenario tidak boleh')
            if kind == 'tc' and src_tc is not None and (has_trace or platform == 'android'):
                miss = [str(i) for i in range(1, len(src_tc.get('steps') or []) + 1) if str(i) not in covered]
                if miss: errs.append(f'{cid}: langkah TC {", ".join(miss)} tidak diimplementasikan di plan (langkah di luar sistem: pakai {{"manual": ...}})')
                if platform == 'android':
                    ui_rows = [j for j, e in enumerate(src_tc.get('expected') or [], 1) if layer_of(e) == 'UI']
                    no_assert = [str(j) for j in ui_rows if j not in cov_exp]
                    if no_assert: warns.append(f'{cid}: Expected [UI] baris {", ".join(no_assert)} tanpa assertion -> TC maksimal PASSED (LOW CONFIDENCE)')
            elif kind == 'tc' and src_tc is not None and not has_trace:
                warns.append(f'{cid}: plan lama tanpa tcStep — keterlacakan ke langkah TC tidak bisa dicek')
    for b in plan.get('blocked') or []:
        if src_map is not None and b.get('id') not in src_map: warns.append(f'blocked: {b.get("id")} tidak ada di file TC')
    if platform == 'android':
        for f in plan.get('supportFiles') or []:
            if '/' in str(f) or '..' in str(f): errs.append(f'supportFiles: "{f}" harus nama file di mobile-execution/automate-support/')
    return plan, errs, warns


def summary(plan):
    muts, by_cat, untagged, device, manual = [], {}, [], [], []
    for grp in ('testcases', 'setup', 'teardown', 'charters'):
        for c in plan.get(grp) or []:
            if not isinstance(c, dict) or not c.get('id'): continue
            for s in iter_steps(c.get('steps')):
                m = s.get('mutation')
                if m and m.get('category') != 'navigation':
                    by_cat[m['category']] = by_cat.get(m['category'], 0) + 1
                    muts.append({'case': c['id'], 'step': s.get('id'), 'category': m['category'], 'desc': (s.get('desc') or '')[:90],
                                 'existing_data': m.get('data') if m.get('allowUntagged') else None})
                    if m.get('allowUntagged'): untagged.append(f"{c['id']}/{s.get('id')}: {m.get('data')}")
                if s.get('device'): device.append(f"{c['id']}/{s.get('id')}: {s['device']}{' ' + str(s.get('value')) if s.get('value') is not None else ''}")
                if 'manual' in s or s.get('manualFallback'): manual.append(f"{c['id']}/{s.get('id')}: {(s.get('manual') or s.get('manualFallback'))[:80]}")
    return {'feature': plan.get('feature'), 'platform': plan.get('platform'), 'role': plan.get('role'), 'account': plan.get('account'),
            'mode': plan.get('mode'), 'granularity': plan.get('approval_granularity'),
            'testcases': [c['id'] for c in plan.get('testcases') or [] if isinstance(c, dict) and c.get('id')],
            'blocked': plan.get('blocked') or [], 'not_in_scope': [x.get('id') for x in plan.get('not_in_scope') or []],
            'setup': [{'id': c.get('id'), 'purpose': c.get('purpose')} for c in plan.get('setup') or []],
            'teardown': [c.get('id') for c in plan.get('teardown') or []], 'charters': [c.get('id') for c in plan.get('charters') or []],
            'mutations': muts, 'mutations_by_category': by_cat, 'existing_data_changes': untagged,
            'device_actions': device, 'manual_steps': manual, 'support_files': plan.get('supportFiles') or []}


def cmd_migrate(args):
    """Plan mobile format lama (run_plan) -> qa-plan/v1. tcStep/tcExpected wajib dipetakan manual setelahnya."""
    old_path = args[0]; old = json.load(open(old_path, encoding='utf-8'))
    src = opt(args, '--testcases') or old.get('testcaseFile')
    role = (opt(args, '--role') or old.get('role') or '').lower()
    if not src or not os.path.exists(src): sys.exit('--testcases <02-testcases.md> wajib (file sumber TC).')
    if not role: sys.exit('--role wajib.')

    def conv(steps, prefix):
        out = []
        for i, s in enumerate(steps or [], 1):
            s = dict(s); s['id'] = s.get('id') or f'{prefix}{i}'
            if s.pop('isMutation', None) or s.get('mutationType'):
                s['mutation'] = {'category': s.pop('mutationType', None) or 'create', 'allowUntagged': False}
            s.pop('mutationType', None)
            for k in ('then', 'else'):
                if isinstance(s.get(k), list): s[k] = conv(s[k], f"{s['id']}.{k[0]}")
            out.append(s)
        return out
    plan = {'schema': 'qa-plan/v1', 'platform': 'android', 'feature': old.get('feature'), 'role': role, 'account': old.get('suffix'),
            'source': {'testcases': rel(src), 'sha256': sha(src)}, 'mode': 'safe', 'approval_granularity': 'plan',
            'created_at': datetime.now().isoformat(timespec='seconds'), 'migrated_from': rel(old_path),
            'notes': 'Hasil migrasi: isi tcStep/tcExpected tiap langkah, tentukan mode, lalu validate & setujui.',
            'installPolicy': old.get('installPolicy') or 'use_installed', 'supportFiles': old.get('supportFiles') or [],
            'testcases': [], 'not_in_scope': [], 'blocked': [],
            'setup': [{**c, 'purpose': c.get('purpose') or c.get('title') or 'TODO', 'steps': conv(c.get('steps'), 'P')} for c in old.get('setup') or []],
            'teardown': [{**c, 'steps': conv(c.get('steps'), 'T')} for c in old.get('teardown') or []],
            'charters': [{**c, 'steps': conv(c.get('steps'), 'C')} for c in old.get('charters') or []]}
    for k in ('apkFile', 'requireNewerThan', 'featureTitle'):
        if old.get(k) is not None: plan[k] = old[k]
    for c in old.get('testcases') or []:
        if c.get('charterSlot') or c.get('setupRef'): plan['testcases'].append(c); continue
        plan['testcases'].append({**c, 'steps': conv(c.get('steps'), 'S')})
    out = opt(args, '--out') or re.sub(r'\.json$', '', old_path) + '.v1.json'
    json.dump(plan, open(out, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    print(f'Plan v1: {rel(out)} — mode safe. Isi tcStep/tcExpected tiap langkah, lalu: python3 scripts/qa_plan.py validate {rel(out)}')


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'init':
        return cmd_init(args)
    if cmd == 'migrate':
        return cmd_migrate(args)
    plan, errs, warns = validate(args[0])
    if cmd == 'validate':
        for w in warns: print(f'PERINGATAN: {w}')
        for e in errs: print(f'ERROR: {e}')
        print('VALID' if not errs else f'TIDAK VALID ({len(errs)} error)')
        sys.exit(1 if errs else 0)
    if cmd == 'summary':
        if plan is None: sys.exit('; '.join(errs))
        print(json.dumps({**summary(plan), 'errors': errs, 'warnings': warns}, indent=2, ensure_ascii=False))
        return
    print(__doc__); sys.exit(1)


if __name__ == '__main__':
    main()
