#!/usr/bin/env python3
"""Plan eksekusi web (skema qa-plan/v1) — kunci agar yang dijalankan hanya yang direncanakan & disetujui user.

  python3 scripts/qa_plan.py init <02-testcases.md> [--out <plan.json>] [--mode ask|full|full_external|safe] [--granularity tc|plan|action] [--tc ID,ID]
      -> kerangka plan dari test case web (action "TODO" diisi AI dari qa_snapshot; mutasi dari penanda [MUTATION:x]).
  python3 scripts/qa_plan.py validate <plan.json>   -> cek skema, action/target, deklarasi mutasi, drift terhadap file test case
  python3 scripts/qa_plan.py summary <plan.json>    -> ringkasan scope & mutasi (bahan persetujuan)
Setujui: node scripts/qa_plan_approve.mjs <plan.json>   (dialog di komputer user; plan berubah = wajib setujui ulang)
"""
import hashlib, json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse  # noqa: E402

ACTIONS = ['navigate', 'click', 'dblclick', 'fill', 'select', 'check', 'uncheck', 'press', 'keyboard', 'upload', 'hover', 'reload', 'scroll', 'wait_for_selector']
RISK = ['navigation', 'create', 'state_change', 'update', 'delete', 'external', 'session_end', 'financial']
NON_WEB = re.compile(r'^(MOB|MOBILE|AND|ANDROID|IOS|API|DB|BE|SVC)[-_]', re.I)


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def rel(p):
    return os.path.relpath(os.path.abspath(p), ROOT)


def opt(args, k, d=None):
    return args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else d


def is_web(tc):
    plat = (tc.get('platforms') or '').lower()
    if plat:
        return 'web' in plat or 'browser' in plat
    return not NON_WEB.match(tc['id'])


def cmd_init(args):
    src = args[0]; tcs = [t for t in parse(open(src, encoding='utf-8').read()) if is_web(t)]
    only = [x.strip() for x in (opt(args, '--tc') or '').split(',') if x.strip()]
    if only:
        tcs = [t for t in tcs if t['id'] in only]
    if not tcs:
        sys.exit('Tidak ada test case web di file ini (cek field Platforms / prefix ID).')
    feature = os.path.basename(os.path.dirname(os.path.abspath(src)))
    out = opt(args, '--out') or os.path.join(os.path.dirname(os.path.abspath(src)), 'plans', f'{feature}.web.plan.json')
    plan = {
        'schema': 'qa-plan/v1', 'platform': 'web', 'feature': feature,
        'source': {'testcases': rel(src), 'sha256': sha(src)},
        'mode': opt(args, '--mode', 'ask'), 'approval_granularity': opt(args, '--granularity', 'tc'),
        'created_at': datetime.now().isoformat(timespec='seconds'),
        'notes': 'Isi setiap "action" & "target" dari qa_snapshot (role+name/testId/placeholder/text/path). Deklarasikan setiap mutasi di "mutation". Langkah tanpa mutasi tidak boleh memutasi data.',
        'testcases': [], 'teardown': [], 'charters': [],
    }
    for t in tcs:
        steps = []
        for i, s in enumerate(t.get('steps') or [], 1):
            m = re.search(r'\[MUTATION(?::([a-z_]+))?\]', s, re.I)
            st = {'id': f'S{i}', 'desc': re.sub(r'\s*\[MUTATION[^\]]*\]', '', s).strip(), 'action': 'TODO', 'target': {}}
            if m:
                st['mutation'] = {'category': (m.group(1) or 'create').lower(), 'allowUntagged': False}
            steps.append(st)
        plan['testcases'].append({'id': t['id'], 'title': t.get('title', ''), 'priority': t.get('priority', ''), 'role': re.sub(r'^\{\{role:|\}\}$', '', t.get('role') or ''),
                                  'steps': steps, 'expected': t.get('expected') or []})
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out) and '--force' not in args:
        sys.exit(f'{rel(out)} sudah ada (pakai --force untuk menimpa).')
    json.dump(plan, open(out, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    todo = sum(len(t['steps']) for t in plan['testcases'])
    print(f'Kerangka plan: {rel(out)} — {len(plan["testcases"])} TC web, {todo} langkah perlu diisi action/target.')


def validate(plan_path):
    errs, warns = [], []
    try:
        plan = json.load(open(plan_path, encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        return None, [f'bukan JSON valid: {e}'], []
    if plan.get('schema') != 'qa-plan/v1': errs.append('schema harus qa-plan/v1')
    if plan.get('mode') not in ('safe', 'ask', 'full', 'full_external'): errs.append('mode harus safe|ask|full|full_external')
    if plan.get('approval_granularity') not in ('plan', 'tc', 'action'): errs.append('approval_granularity harus plan|tc|action')
    ids = set()
    src = (plan.get('source') or {}).get('testcases')
    src_ids = None
    if src and os.path.exists(os.path.join(ROOT, src)):
        sp = os.path.join(ROOT, src); src_ids = {t['id'] for t in parse(open(sp, encoding='utf-8').read())}
        if (plan.get('source') or {}).get('sha256') != sha(sp):
            warns.append(f'file test case berubah sejak plan dibuat ({src}) — pastikan langkah plan masih sesuai.')
    elif src:
        warns.append(f'file sumber {src} tidak ditemukan.')
    cases = [('tc', c) for c in plan.get('testcases') or []] + [('teardown', c) for c in plan.get('teardown') or []] + [('charter', c) for c in plan.get('charters') or []]
    for kind, c in cases:
        cid = c.get('id')
        if not cid: errs.append('kasus tanpa id'); continue
        if cid in ids: errs.append(f'id ganda {cid}')
        ids.add(cid)
        if kind == 'tc' and src_ids is not None and cid not in src_ids: errs.append(f'{cid} tidak ada di file test case sumber')
        if kind == 'charter':
            if not all(a in ACTIONS for a in c.get('allowed_actions') or ['x']): errs.append(f'{cid}: allowed_actions tidak valid')
            continue
        if kind == 'tc' and not c.get('steps'): errs.append(f'{cid}: tidak ada langkah')
        sids = set()
        for s in c.get('steps') or []:
            sid = s.get('id'); loc = f'{cid}/{sid}'
            if not sid or sid in sids: errs.append(f'{cid}: step id kosong/ganda')
            sids.add(sid)
            if s.get('action') not in ACTIONS: errs.append(f'{loc}: action "{s.get("action")}" belum diisi/tidak valid')
            t = s.get('target') or {}
            if s.get('action') == 'navigate' and not (t.get('path') or t.get('urlVar')): errs.append(f'{loc}: navigate butuh target.path / target.urlVar')
            elif s.get('action') not in ('reload', 'keyboard', 'scroll', 'navigate') and not t: errs.append(f'{loc}: target kosong')
            if t.get('url'): errs.append(f'{loc}: jangan simpan URL lengkap di plan — pakai path atau urlVar')
            m = s.get('mutation')
            if m:
                if m.get('category') not in RISK: errs.append(f'{loc}: mutation.category tidak valid')
                if m.get('category') == 'financial': warns.append(f'{loc}: finansial tetap diblokir kecuali QA_FINANCIAL_SANDBOX=true')
                if m.get('category') == 'external' and plan.get('mode') not in ('full_external', 'ask'): errs.append(f'{loc}: external butuh mode full_external/ask')
                if m.get('allowUntagged'): warns.append(f'{loc}: mengizinkan data TANPA TAG ({m.get("category")})')
                if plan.get('mode') == 'safe' and m.get('category') != 'navigation': warns.append(f'{loc}: mode safe -> mutasi ini akan diblokir (PARTIAL)')
            elif re.search(r'\b(simpan|hapus|kirim|ubah|edit|aktifkan|nonaktifkan|tambah|buat|submit|delete|save)\b', s.get('desc', ''), re.I):
                warns.append(f'{loc}: deskripsi terdengar seperti mutasi tetapi tidak dideklarasikan ("{s.get("desc", "")[:50]}")')
    return plan, errs, warns


def summary(plan):
    muts = {}
    untagged = []
    for c in (plan.get('testcases') or []) + (plan.get('teardown') or []):
        for s in c.get('steps') or []:
            m = s.get('mutation')
            if m and m.get('category') != 'navigation':
                muts[m['category']] = muts.get(m['category'], 0) + 1
                if m.get('allowUntagged'): untagged.append(f"{c['id']}/{s['id']}")
    return {'feature': plan.get('feature'), 'mode': plan.get('mode'), 'granularity': plan.get('approval_granularity'),
            'testcases': [c['id'] for c in plan.get('testcases') or []], 'teardown': [c['id'] for c in plan.get('teardown') or []],
            'charters': [c['id'] for c in plan.get('charters') or []], 'mutations_by_category': muts, 'untagged_allowed': untagged}


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'init':
        return cmd_init(args)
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
