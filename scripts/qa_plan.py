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
                                  [--wave W0,W1] [--day N] [--layers ui[,db,api,log]] [--surface <nama surface web>]
      Wave/urutan dibaca dari baris "- **Eksekusi**: W1 · #012 · …" (qa_exec_plan.py build): TC diurutkan sesuai #, wave lain
      di luar --wave (atau di luar hari --day N dari jadwal rencana eksekusi) -> NOT IN SCOPE run ini. --layers (default ui): layer non-UI yang dipilih tetapi tidak dijalankan runner UI
      dicatat di layers_selected_not_run (status maksimal PARTIAL); layer tidak dipilih = layers_not_in_scope.
  python3 scripts/qa_plan.py validate <plan.json>   -> skema, langkah vs TC, deklarasi mutasi & data, drift file TC
  python3 scripts/qa_plan.py summary <plan.json>    -> ringkasan scope, mutasi, aksi device, langkah manual (bahan persetujuan)
  python3 scripts/qa_plan.py ready <plan.json> [--alias A] [--no-readiness]
                                  -> GERBANG "plan siap batch" (fase 2 tanpa AI): validate + target di registry verified/probed
                                     + readiness data/env + persetujuan. Lolos = langsung jalankan runner; tidak lolos = daftar
                                     target yang perlu dieksplorasi (fase 1) saja. Exit 0 = siap.
  python3 scripts/qa_plan.py migrate <plan-lama.json> --testcases <02-testcases.md> --role <role>   (plan mobile lama -> v1)
  python3 scripts/qa_plan.py add-teardown <plan.json> [--flow <kunci flow registry>] [--alias <ALIAS>]
                                  -> tambah kasus teardown (mis. nonaktifkan data terjadwal) untuk data mutation.lifecycle="scheduled"

Plan sebagai kontrak (2026-12-01):
  - fill/select/upload WAJIB punya "value" (kunci nilai). Nilai/target boleh memuat {{TAG}}, {{secret:KEY}}, {{secret:KEY#n.name|phone}},
    {{date:+35d|iso|id-long|dd/mm/yyyy|months-ahead}} — diresolve guard saat run. {{data.*}} wajib sudah diganti nilainya.
    Teks literal berkurung kurawal ganda (parameter template WhatsApp) ditulis {{lit:1}} / {{lit:nama}} -> diketik "{{1}}" / "{{nama}}".
  - Data penerima/orang dari .secrets TIDAK boleh ditulis literal di plan (pakai {{secret:...}}); key yang dirujuk harus ada.
  - mutation: {category, record?, lifecycle? (sent|scheduled|permanent|none), keep?, teardown?}; record = data yang boleh
    diubah/dihapus (pengganti aturan jendela TAG). Langkah boleh punya "optional": true dan "check": [{assert, expected, target?}].
Setujui: node scripts/qa_plan_approve.mjs <plan.json>   (dialog di komputer user; plan berubah = wajib setujui ulang)
"""
import hashlib, json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse, roles_of, depends_of, not_ready_reason, chain_of  # noqa: E402
import qa_paths  # noqa: E402

ACTIONS = ['navigate', 'click', 'dblclick', 'fill', 'select', 'check', 'uncheck', 'press', 'keyboard', 'upload', 'hover', 'reload', 'scroll', 'wait_for_selector']
MOB_ACTIONS = ['tap', 'long_press', 'double_tap', 'type', 'clear', 'scroll', 'swipe', 'back', 'hide_keyboard', 'press_key', 'wait']
MOB_ASSERTS = ['visible', 'not_visible', 'contains_text', 'screen_title', 'enabled', 'disabled', 'count_at_least', 'toast_contains', 'seen_text', 'not_seen_text']
MOB_DEVICE = ['rotate_landscape', 'rotate_portrait', 'background', 'kill_relaunch', 'network_off', 'network_on', 'font_scale', 'dark_mode_on',
              'dark_mode_off', 'revoke_permission', 'grant_permission', 'permission_dialog', 'camera_video', 'save_latest_video', 'idle_wait', 'activate_app', 'restore']
MOB_KINDS = ['do', 'assert', 'anyOf', 'ifVisible', 'device', 'home', 'capture', 'remember', 'manual', 'inspect', 'ensureApp']
RISK = ['navigation', 'create', 'state_change', 'update', 'delete', 'external', 'session_end', 'financial']
MUT_WORDS = re.compile(r'\b(simpan|hapus|kirim|ubah|edit|aktifkan|nonaktifkan|tambah|buat|submit|delete|save|send|archive|arsipkan|closing|handover|assign)\b', re.I)
PLATFORM_PREFIX = {'WEB': 'web', 'MOB': 'android', 'MOBILE': 'android', 'AND': 'android', 'ANDROID': 'android', 'IOS': 'ios'}


REF_RX = re.compile(r'\{\{\s*([^}]+?)\s*\}\}')
REF_OK = re.compile(r'^(TAG|lit:[^}]+|secret:[A-Z0-9_]+(#\d+(\.(name|phone))?)?|date:[+-]?\d+\s*[dwm]?(\s*\|\s*(iso|id-long|dd/mm/yyyy|months-ahead))?)$', re.I)
ASSERTS = ['visible', 'hidden', 'not_visible', 'contains_text', 'text_visible', 'text_not_visible', 'value_equals', 'attribute_equals',
           'count_equals', 'enabled', 'disabled', 'url_contains', 'toast_seen']
LIFECYCLES = ['sent', 'scheduled', 'permanent', 'none']
PHONE_RX = re.compile(r'(?<!\d)(\+?62|0)8\d{7,12}(?!\d)')


def _parse_env(path):
    env = {}
    if not os.path.isfile(path): return env
    for line in open(path, encoding='utf-8'):
        t = line.strip()
        if not t or t.startswith('#') or '=' not in t: continue
        k, v = t.split('=', 1)
        env[k.strip().replace('export ', '')] = v.strip().strip('"').strip("'")
    return env


def secrets_env():
    """Isi .secrets/<profil aktif>.env (dipakai hanya untuk cek nama key & mencari data pribadi literal; nilai tidak pernah dicetak)."""
    base = _parse_env(qa_paths.env_file())
    alias = (os.environ.get('QA_ACTIVE_PROFILE') or base.get('QA_ACTIVE_PROFILE') or '').strip()
    if not alias: return None, {}
    return alias, _parse_env(qa_paths.secrets_file(alias))


def personal_values(env):
    """Nama/nomor orang dari data uji .secrets (QA_TEST_RECIPIENTS, QA_SAMPLE_CUSTOMER, nomor di allowlist)."""
    out = set()
    for item in (env.get('QA_TEST_RECIPIENTS') or '').split(','):
        for part in item.split(':'):
            part = part.strip()
            if len(part) >= 4: out.add(part)
    for key in ('QA_SAMPLE_CUSTOMER',):
        for part in (env.get(key) or '').split(','):
            if len(part.strip()) >= 6: out.add(part.strip())
    for part in (env.get('QA_TEST_RECIPIENT_ALLOWLIST') or '').split(','):
        if re.fullmatch(r'\+?\d{8,}', part.strip()): out.add(part.strip())
    return out


def strings_of(step):
    vals = []
    for k in ('value',):
        if isinstance(step.get(k), str): vals.append(step[k])
    for t in [step.get('target') or {}] + list(step.get('targets') or []):
        if isinstance(t, dict): vals += [v for v in t.values() if isinstance(v, str)]
    m = step.get('mutation') or {}
    if isinstance(m.get('record'), str): vals.append(m['record'])
    for c in step.get('check') or []:
        if isinstance(c, dict) and isinstance(c.get('expected'), str): vals.append(c['expected'])
    return vals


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
    if platform == 'web':
        surf = web_surface(opt(args, '--surface'))
        if surf.get('url_var'):
            plan['urlVar'] = surf['url_var']
        if isinstance(surf.get('login'), dict):
            plan['login'] = {k: str(v) for k, v in surf['login'].items() if k in ('username', 'password', 'submit') and v}
    include_draft = '--include-draft' in args
    waves = [w.strip().upper() for w in (opt(args, '--wave') or '').split(',') if w.strip()]
    layers = [x.strip().upper() for x in (opt(args, '--layers') or 'ui').split(',') if x.strip()]
    day = int(opt(args, '--day')) if opt(args, '--day') else None
    if day:
        plan['day'] = day
    plan['layers'] = [x.lower() for x in layers]
    if waves:
        plan['waves'] = waves
    for t in tcs:
        em = re.search(r'(W[0-5])\s*·\s*#(\d+)', t.get('eksekusi') or '')
        wave, order = (em.group(1), int(em.group(2))) if em else (None, None)
        if waves and wave and wave not in waves:
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': f'wave {wave} di luar run ini ({",".join(waves)})'})
            continue
        dm = re.search(r'hari\s+(\d+)', t.get('eksekusi') or '')
        if day and dm and int(dm.group(1)) != day:
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': f'dijadwalkan hari {dm.group(1)} (run hari {day})'})
            continue
        troles = roles_of(t.get('role'))
        if role not in troles:
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': f'role {", ".join(troles) or "(kosong)"} — jalankan di run role tersebut'})
            continue
        if str(t.get('mode') or '').strip().lower() == 'manual':
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': 'Mode manual — dijalankan QA lewat lembar "Urutan Eksekusi" (qa_manual_results.py), bukan runner'})
            continue
        exp_layers = [layer_of(e) for e in (t.get('expected') or [])]
        if exp_layers and 'UI' not in exp_layers and not (set(exp_layers) & set(layers)):
            nl = ', '.join(sorted(set(exp_layers)))
            plan['not_in_scope'].append({'id': t['id'], 'title': t.get('title', ''), 'reason': f'layer {nl} tidak dipilih run ini (--layers {",".join(layers)})'})
            continue
        why = not_ready_reason(t, platform)
        if why and not (include_draft and why.startswith('Status')):
            plan['blocked'].append({'id': t['id'], 'title': t.get('title', ''), 'priority': t.get('priority', ''), 'reason': why})
            continue
        steps = []
        for i, s in enumerate(t.get('steps') or [], 1):
            m = re.search(r'\[MUTATION(?::([a-z_]+))?\]', s, re.I)
            desc = re.sub(r'\s*\[(MUTATION|USES)[^\]]*\]', '', s).strip()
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
        if wave:
            entry['wave'] = wave; entry['order'] = order
        ch = chain_of(t)
        if ch:
            entry['chain'] = {'name': ch[0], 'pos': ch[1]}  # runner mem-BLOCK anggota bila anggota sebelumnya tidak PASSED (D-049)
        if (t.get('resources') or '').strip():
            entry['resources'] = t['resources'].strip()  # dicatat runner ke runs/resource_usage.jsonl (CS-32)
        if layers_out:
            sel = sorted({x for x in layers_out if x in layers})
            nis = sorted({x for x in layers_out if x not in layers})
            if nis:
                entry['layers_not_in_scope'] = nis
            if sel:
                entry['layers_selected_not_run'] = sel
        plan['testcases'].append(entry)
    if all(isinstance(c.get('order'), int) for c in plan['testcases']) and plan['testcases']:
        plan['testcases'].sort(key=lambda c: c['order'])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out) and '--force' not in args:
        sys.exit(f'{rel(out)} sudah ada (pakai --force untuk menimpa).')
    json.dump(plan, open(out, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    todo = sum(len(t['steps']) for t in plan['testcases'])
    print(f'Kerangka plan: {rel(out)} — role {role}, {len(plan["testcases"])} TC {platform} ({todo} langkah perlu diisi), '
          f'{len(plan["blocked"])} BLOCKED (belum siap), {len(plan["not_in_scope"])} NOT IN SCOPE (role/wave lain).')
    others = [r for r in roles if r != role]
    if others:
        print(f'Role lain di file ini: {", ".join(others)} -> buat plan/run terpisah (--role <role>).')


def _check_mutation(m, loc, plan, src_tc, errs, warns):
    if m.get('category') not in RISK: errs.append(f'{loc}: mutation.category tidak valid')
    if m.get('category') == 'financial': warns.append('\x00FIN ' + loc)  # digabung jadi satu baris di validate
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
    _alias, _env = secrets_env()
    sec_env = _env if _alias else None
    pii = personal_values(_env) if _alias else set()
    try:
        plan = json.load(open(plan_path, encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        return None, [f'bukan JSON valid: {e}'], []
    platform = plan.get('platform')
    if plan.get('schema') != 'qa-plan/v1': errs.append('schema harus qa-plan/v1')
    if platform not in ('web', 'android'): errs.append('platform harus web|android')
    if plan.get('login') is not None and not (isinstance(plan['login'], dict) and all(k in ('username', 'password', 'submit') and isinstance(v, str) for k, v in plan['login'].items())):
        errs.append('login harus objek {username?, password?, submit?} berisi selector (string)')
    if not str(plan.get('role') or '').strip(): errs.append('role wajib diisi (1 run = 1 role)')
    if plan.get('mode') not in ('safe', 'ask', 'full', 'full_external'): errs.append('mode harus safe|ask|full|full_external')
    if plan.get('approval_granularity') not in ('plan', 'tc', 'action'): errs.append('approval_granularity harus plan|tc|action')
    for legacy in ('allowMutation', 'mutationMode', 'dataTag'):
        if legacy in plan: errs.append(f'field lama "{legacy}" tidak dipakai lagi — izin mutasi = "mode" plan yang disetujui di awal')
    role = str(plan.get('role') or '').lower()
    src = (plan.get('source') or {}).get('testcases')
    src_map = None
    if src and os.path.exists(qa_paths.data_path(src)):
        sp = qa_paths.data_path(src); src_map = {t['id']: t for t in parse(open(sp, encoding='utf-8').read())}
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
                    if s.get('action') in ('fill', 'select', 'upload') and 'value' not in s:
                        errs.append(f'{loc}: {s.get("action")} wajib punya "value" (kunci nilai: data di luar plan tidak boleh dipakai)')
                    for ck in s.get('check') or []:
                        if not isinstance(ck, dict) or ck.get('assert') not in ASSERTS:
                            errs.append(f'{loc}: check tidak valid ({ck}) — pakai {{"assert": <{"|".join(ASSERTS)}>, "expected": ...}}')
                    if 'optional' in s and not isinstance(s['optional'], bool): errs.append(f'{loc}: optional harus true/false')
                else:
                    _check_android_step(s, loc, errs, warns)
                    if 'manual' in s or s.get('manualFallback'): warns.append(f'{loc}: langkah MANUAL QA — hasil TC maksimal PASSED (LOW CONFIDENCE)')
                for txt in strings_of(s):
                    for ref in REF_RX.findall(txt):
                        if ref.startswith('data.'):
                            errs.append(f'{loc}: rujukan {{{{{ref}}}}} belum diganti nilainya dari sets.yaml (guard tidak me-resolve data.*)')
                        elif ref.startswith('role:'):
                            continue
                        elif not REF_OK.match(ref):
                            errs.append(f'{loc}: rujukan {{{{{ref}}}}} tidak dikenal (TAG | secret:KEY[#n[.name|phone]] | date:+Nd[|format])')
                        elif ref.lower().startswith('secret:') and sec_env is not None and ref.split(':', 1)[1].split('#')[0] not in sec_env:
                            errs.append(f'{loc}: key {ref.split(":", 1)[1].split("#")[0]} tidak ada di .secrets profil aktif — lengkapi dulu (readiness)')
                    if pii and any(v in txt for v in pii):
                        errs.append(f'{loc}: memuat data orang/penerima dari .secrets secara literal — ganti dengan rujukan {{{{secret:KEY#n.name}}}} / {{{{secret:KEY#n.phone}}}}')
                    elif PHONE_RX.search(txt):
                        errs.append(f'{loc}: memuat nomor telepon literal — simpan di .secrets dan pakai {{{{secret:...}}}}')
                mm = s.get('mutation') or {}
                if mm:
                    if mm.get('lifecycle') and mm['lifecycle'] not in LIFECYCLES: errs.append(f'{loc}: mutation.lifecycle harus {"|".join(LIFECYCLES)}')
                    if 'record' in mm and not (isinstance(mm['record'], str) and mm['record'].strip()): errs.append(f'{loc}: mutation.record harus teks (nama data yang boleh diubah/dihapus)')
                    if mm.get('lifecycle') == 'scheduled' and not mm.get('record'): errs.append(f'{loc}: data terjadwal wajib punya mutation.record (untuk teardown nonaktif)')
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
    sched = [f"{c.get('id')}/{s.get('id')}" for c in (plan.get('testcases') or []) + (plan.get('setup') or []) if isinstance(c, dict)
             for s in c.get('steps') or [] if isinstance(s, dict) and (s.get('mutation') or {}).get('lifecycle') == 'scheduled' and not (s.get('mutation') or {}).get('keep')]
    if sched and not plan.get('teardown'):
        warns.append(f'{len(sched)} data terjadwal tanpa teardown (keputusan user: nonaktifkan di akhir run) — jalankan: python3 scripts/qa_plan.py add-teardown {rel(plan_path)}')
    extra_lints(plan, src_map, platform, errs, warns)
    fin = [w[5:] for w in warns if w.startswith('\x00FIN ')]
    warns[:] = [w for w in warns if not w.startswith('\x00FIN ')]
    if fin:  # satu baris, bukan per langkah (policy.js: financialApproved di dialog atau QA_FINANCIAL_SANDBOX=true)
        warns.append(f'{len(fin)} langkah financial ({", ".join(sorted({x.split("/")[0] for x in fin}))}): hanya jalan bila "finansial" '
                     'dicentang terpisah di dialog persetujuan plan (atau QA_FINANCIAL_SANDBOX=true); tanpa itu langkah diblokir -> PARTIAL')
    if platform == 'android':
        for f in plan.get('supportFiles') or []:
            if '/' in str(f) or '..' in str(f): errs.append(f'supportFiles: "{f}" harus nama file (dicari di test-data/files fitur lalu runner-skill/testcase-support/fixtures/)')
    return plan, errs, warns


CONFIRM_RX = re.compile(r'\b(ya|hapus|konfirmasi|lanjut|ok|setuju|yes|confirm|delete|nonaktifkan|tutup)\b', re.I)


def web_surface(name=None):
    """Surface web dari project.yaml profil aktif (url_var, login). --surface memilih; tanpa itu surface web pertama yang punya login/url_var."""
    try:
        import exec_plan as XP  # noqa: E402
        alias = secrets_env()[0]
        pdir = qa_paths.project_dir(alias) if alias else None
        surfs = (XP.read_yaml(os.path.join(pdir, 'project.yaml')).get('surfaces') or {}) if pdir else {}
    except Exception:  # noqa: BLE001
        return {}
    webs = {k: v for k, v in surfs.items() if isinstance(v, dict) and v.get('platform') == 'web'}
    if name:
        return webs.get(name) or {}
    return next((v for v in webs.values() if v.get('login') or v.get('url_var')), {})


def extra_lints(plan, src_map, platform, errs, warns):
    """Lint kualitas plan (CS-33): akun ambigu, P1/P2 tanpa asersi, aksi berdialog tanpa konfirmasi, manual tanpa instruksi."""
    role = str(plan.get('role') or '').lower()
    try:
        alias = secrets_env()[0]
        pdir = qa_paths.project_dir(alias) if alias else None
        import exec_plan as XP  # noqa: E402
        proj = XP.read_yaml(os.path.join(pdir, 'project.yaml')) if pdir else {}
    except Exception:  # noqa: BLE001
        proj = {}
    accs = (((proj.get('roles') or {}).get(role) or {}).get('accounts')) or []
    mapped = ((proj.get('platform_accounts') or {}).get(platform) or {}).get(role)
    if len(accs) > 1 and not plan.get('account') and not mapped:
        warns.append(f'role {role} punya {len(accs)} akun ({", ".join(accs)}) tetapi plan tanpa "account" dan project.yaml › platform_accounts.{platform}.{role} kosong — runner akan berhenti meminta pilihan akun')
    for c in plan.get('testcases') or []:
        if not isinstance(c, dict) or c.get('charterSlot') or c.get('setupRef'):
            continue
        steps = list(iter_steps(c.get('steps')))
        prio = str(c.get('priority') or '')[:2].upper()
        if platform == 'web' and prio in ('P1', 'P2') and steps and not any((s or {}).get('check') for s in steps):
            warns.append(f"{c.get('id')} ({prio}): tidak ada check di plan — hasil maksimal PASSED (LOW CONFIDENCE); tambahkan asersi teks/ID untuk expected utama")
        for i, s in enumerate(steps):
            if not isinstance(s, dict):
                continue
            cat = (s.get('mutation') or {}).get('category')
            if platform == 'web' and cat in ('delete', 'state_change'):
                nxt = steps[i + 1] if i + 1 < len(steps) else {}
                txt = json.dumps((nxt or {}).get('target') or {}, ensure_ascii=False) + ' ' + str((nxt or {}).get('desc') or '')
                if not CONFIRM_RX.search(txt):
                    warns.append(f"{c.get('id')}/{s.get('id')}: {cat} biasanya memunculkan dialog konfirmasi — langkah berikutnya bukan klik konfirmasi/tutup (risiko blocked-by-overlay)")
            if 'manual' in s and not str(s.get('manual') or '').strip():
                errs.append(f"{c.get('id')}/{s.get('id')}: langkah manual tanpa instruksi — tulis apa yang dilakukan & dilihat penguji")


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
            'external_steps': by_cat.get('external', 0), 'financial_steps': by_cat.get('financial', 0),
            'records': sorted({(s.get('mutation') or {}).get('record') for c in (plan.get('testcases') or []) + (plan.get('setup') or []) if isinstance(c, dict)
                               for s in c.get('steps') or [] if isinstance(s, dict) and (s.get('mutation') or {}).get('record')}),
            'scheduled_data': [f"{c.get('id')}/{s.get('id')}" for c in (plan.get('testcases') or []) + (plan.get('setup') or []) if isinstance(c, dict)
                               for s in c.get('steps') or [] if isinstance(s, dict) and (s.get('mutation') or {}).get('lifecycle') == 'scheduled'],
            'secret_refs': sorted({r.split(':', 1)[1].split('#')[0] for c in (plan.get('testcases') or []) + (plan.get('setup') or []) + (plan.get('teardown') or []) if isinstance(c, dict)
                                   for s in c.get('steps') or [] if isinstance(s, dict) for txt in strings_of(s) for r in REF_RX.findall(txt) if r.startswith('secret:')}),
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


def cmd_add_teardown(args):
    """Teardown data terjadwal (keputusan user 2026-12-01: data terjadwal dinonaktifkan, data tetap ada).
    Langkah diambil dari flow registry selector profil (default flows["teardown.scheduled"]); {{record}} = mutation.record."""
    path_ = args[0]; plan = json.load(open(path_, encoding='utf-8'))
    alias = opt(args, '--alias') or secrets_env()[0]
    if not alias: sys.exit('--alias wajib (atau QA_ACTIVE_PROFILE di .env).')
    sel_dir = qa_paths.selectors_dir(alias, plan.get('platform') if plan.get('platform') == 'android' else 'web')
    if not (os.path.isfile(os.path.join(sel_dir, '_index.json')) or os.path.isfile(os.path.join(sel_dir, 'registry.json'))):
        sys.exit(f'Registry selector tidak ada: {rel(sel_dir)}/')
    reg = qa_paths.load_registry(sel_dir, alias)
    try:
        sets = qa_paths.load_sets(alias, qa_paths.feature_dir_of(path_))[0]  # project + overlay fitur
    except Exception:  # noqa: BLE001
        sets = {}

    def res(v):
        def r(m):
            node = sets
            for k in m.group(1).split('.'):
                node = node.get(k) if isinstance(node, dict) else None
            if isinstance(node, dict): node = node.get('value')
            return str(node) if node is not None else m.group(0)
        return re.sub(r'\{\{data\.([\w.]+)\}\}', r, v) if isinstance(v, str) else v
    made = 0; existing = {t.get('record') for t in plan.get('teardown') or []}
    for c in (plan.get('setup') or []) + (plan.get('testcases') or []):
        for s in c.get('steps') or []:
            m = s.get('mutation') or {}
            if m.get('lifecycle') != 'scheduled' or m.get('keep') or not m.get('record') or m['record'] in existing: continue
            fk = opt(args, '--flow') or m.get('teardown_flow') or 'teardown.scheduled'
            flow = (reg.get('flows') or {}).get(fk)
            if not flow: sys.exit(f'Flow "{fk}" tidak ada di {rel(reg_p)} — tambahkan langkah teardown di registry dulu.')
            steps = []
            for i, ref in enumerate(flow.get('steps') or [], 1):
                if ref.startswith('nav:'):
                    steps.append({'id': f'T{i}', 'desc': f'Buka {ref[4:]}', 'action': 'navigate', 'target': {'path': ref[4:]}}); continue
                pk, _, ek = ref.partition('.')
                el = ((reg.get('pages') or {}).get(pk) or {}).get('elements', {}).get(ek)
                if not el: sys.exit(f'Elemen {ref} (flow {fk}) tidak ada di registry.')
                st = {'id': f'T{i}', 'desc': el.get('label', ek), 'action': el['action'], 'target': {k: res(v) for k, v in (el.get('target') or {}).items()}}
                if ref in (flow.get('values') or {}): st['value'] = flow['values'][ref].replace('{{record}}', m['record'])
                if el.get('mutation'):
                    st['mutation'] = {'category': el['mutation']['category'], 'allowUntagged': False, 'record': m['record'], 'teardown': flow.get('teardown', 'nonaktif')}
                if ref in (flow.get('checks') or {}):
                    st['check'] = [{**ck, 'expected': str(ck.get('expected', '')).replace('{{record}}', m['record'])} for ck in flow['checks'][ref]]
                steps.append(st)
            made += 1
            plan.setdefault('teardown', []).append({'id': f'TD-{made:02d}', 'title': f'Teardown ({flow.get("teardown", "nonaktif")}): {m["record"]}',
                                                    'record': m['record'], 'for': f"{c.get('id')}/{s.get('id')}", 'steps': steps})
            existing.add(m['record'])
    json.dump(plan, open(path_, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    print(f'{made} kasus teardown ditambahkan ke {rel(path_)}. Jalankan validate lalu setujui ulang plan.')


def lease_budget_rows(path_, plan, row):
    """5. lease akun tidak dipegang run lain; 6. kuota akun (resources.yaml) cukup untuk TC plan (CS-32)."""
    if not plan:
        return row(5, 'lease akun', True, 'plan tidak terbaca'), row(6, 'kuota akun', True, '-')
    fdir = os.path.dirname(os.path.dirname(os.path.abspath(path_))); pdir = os.path.dirname(os.path.dirname(fdir))
    sys.path.insert(0, HERE)
    import exec_plan as XP  # noqa: E402
    import qa_resource as QR  # noqa: E402
    project = XP.read_yaml(os.path.join(pdir, 'project.yaml')); res = XP.read_yaml(os.path.join(pdir, 'resources.yaml'))
    pf = plan.get('platform', 'web'); role = plan.get('role', '')
    acc = re.sub(r'^USER_', '', str(plan.get('account') or '')) or XP.account_for(role, pf, project)
    held = [l for l in QR.read_locks(pdir) if l.get('account') == acc and l['state'] == 'aktif']
    ok5 = row(5, f'lease akun {acc}', not held, f"dipakai {held[0].get('owner')} ({held[0].get('feature')}/{held[0].get('plan')})" if held else 'bebas')
    kinds = res.get('kinds') or {}
    need = {}
    for c in plan.get('testcases') or []:
        for k, n, who in XP.parse_resources(c.get('resources')):
            a2 = acc if (not who or who.lower() == role.lower()) else XP.account_for(who, pf, project)
            need[(k, a2)] = need.get((k, a2), 0) + n
    if not need or not kinds:
        return ok5, row(6, 'kuota akun', True, 'tidak ada Resources di plan' if not need else 'resources.yaml belum ada')
    used = XP.usage_in_period(XP.read_ledger(fdir), kinds, datetime.now())
    short = []
    for (k, a2), n in sorted(need.items()):
        q = (kinds.get(k) or {}).get('quota_per_day')
        if q is not None and used.get((k, a2), 0) + n > float(q):
            short.append(f'{k}@{a2} butuh {n:g}, sisa {float(q) - used.get((k, a2), 0):g}')
    return ok5, row(6, 'kuota akun cukup untuk plan', not short, '; '.join(short) or ', '.join(f'{k}@{a2} {n:g}' for (k, a2), n in sorted(need.items())))


def cmd_ready(args):
    """Gerbang plan siap batch (keputusan user 2026-12-01). Hanya membaca file — tanpa browser/HP, tanpa AI."""
    path_ = args[0]
    alias = opt(args, '--alias') or secrets_env()[0]
    if not alias: sys.exit('--alias wajib (atau QA_ACTIVE_PROFILE di .env).')
    plan, errs, warns = validate(path_)
    rows_out = []
    def row(n, name, ok, note):
        rows_out.append((n, name, ok, note)); return ok
    ok1 = row(1, 'validate (kontrak plan)', not errs, f'{len(errs)} error' + (f' — {errs[0]}' if errs else '') + (f' | {len(warns)} peringatan' if warns else ''))
    # 2. cakupan selector
    sys.path.insert(0, HERE)
    import qa_selectors as qs  # noqa: E402
    try:
        cov = qs.coverage(alias, path_) if plan else []
    except SystemExit as e:  # sets.yaml tanpa blok env dsb.
        cov = []; errs.append(str(e))
    bad = [r for r in cov if r['status'] in ('BARU', 'BELUM_TERBUKTI', 'STALE')]
    dyn = [r for r in cov if r['status'] == 'DINAMIS']
    cnt = {}
    for r in cov: cnt[r['status']] = cnt.get(r['status'], 0) + 1
    ok2 = row(2, 'target selector terbukti (verified/probed)', bool(cov) and not bad or (not cov and plan is not None),
              ', '.join(f'{k} {v}' for k, v in sorted(cnt.items())) or 'tidak ada target')
    # 3. readiness data & env
    ok3 = True
    if '--no-readiness' in args:
        row(3, 'readiness data & env', True, 'dilewati (--no-readiness)')
    else:
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(HERE, 'qa_readiness.py'), 'run', path_], capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [''])[-1]
        ok3 = row(3, 'readiness data & env', r.returncode == 0, last[:160])
    # 4. persetujuan (HMAC diverifikasi server/runner saat qa_load_plan)
    ap_p = re.sub(r'\.json$', '', path_) + '.approval.json'
    ok4 = False; note4 = 'belum disetujui — node scripts/qa_plan_approve.mjs ' + rel(path_)
    if os.path.isfile(ap_p):
        try:
            ap = json.load(open(ap_p, encoding='utf-8'))
            sha = hashlib.sha256(open(path_, 'rb').read()).hexdigest()
            exp = ap.get('expires_at')
            if ap.get('plan_sha256') != sha: note4 = 'plan berubah setelah disetujui — setujui ulang'
            elif exp and datetime.fromisoformat(exp.replace('Z', '+00:00')).timestamp() < datetime.now().timestamp(): note4 = f'persetujuan kedaluwarsa ({exp}) — setujui ulang'
            elif ap.get('decision') != 'approved': note4 = 'status persetujuan bukan approved'
            else: ok4 = True; note4 = f"disetujui {ap.get('approved_by', '-')} s/d {exp or '-'}"
        except Exception as e:  # noqa: BLE001
            note4 = f'file persetujuan tidak terbaca ({e})'
    row(4, 'persetujuan plan', ok4, note4)
    ok5, ok6 = lease_budget_rows(path_, plan, row)
    ready = ok1 and ok2 and ok3 and ok4 and ok5 and ok6
    print(f'# Gerbang plan siap batch — {rel(path_)}\n')
    for n, name, ok, note in rows_out:
        print(f"{n}. [{'OK' if ok else 'BELUM'}] {name}: {note}")
    if dyn:
        print(f'\nCatatan: {len(dyn)} target dinamis (posisi/near) di-resolve saat run — tidak butuh registry, confidence maks. LOW.')
    if bad:
        print('\n## FASE 1 hanya untuk target berikut (eksplorasi terarah, read-only)')
        by_page = {}
        for r in bad: by_page.setdefault(r.get('page') or '-', []).append(r)
        for pg, rs in by_page.items():
            print(f'- halaman {pg}:')
            for r in rs[:40]:
                print(f"    {r['tc']}/{r['step']}: {r['status']} {json.dumps(r['target'], ensure_ascii=False)}{' (' + r['element'] + ' ' + str(r['confidence']) + ')' if r['element'] else ''}")
        web = (plan or {}).get('platform', 'web') == 'web'
        print('\nLangkah fase 1: ' + ('qa_probe_targets (read-only) per halaman -> python3 scripts/qa_selectors.py harvest-probe --alias ' + alias + ' --run <run>'
              if web else 'qa_inspect_screen / mcp/mobile-probe -> update_ui_knowledge.py -> python3 scripts/qa_selectors.py sync-mobile --alias ' + alias) + ' -> ulangi gerbang.')
    runner = 'mcp/browser-qa/runner/run_plan.mjs' if (plan or {}).get('platform', 'web') == 'web' else 'mcp/mobile-qa/runner/run_plan.mjs'
    print(f"\n{'SIAP BATCH' if ready else 'BELUM SIAP'}" + (f' — jalankan: node {runner} {rel(path_)}' if ready else ''))
    sys.exit(0 if ready else 1)


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'init':
        return cmd_init(args)
    if cmd == 'add-teardown':
        return cmd_add_teardown(args)
    if cmd == 'migrate':
        return cmd_migrate(args)
    if cmd == 'ready':
        return cmd_ready(args)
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
