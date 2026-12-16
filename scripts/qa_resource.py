#!/usr/bin/env python3
"""Sumber daya terbatas per akun (projects/<slug>/resources.yaml, D-033): validasi, sisa kuota, catat pemakaian.

  python3 scripts/qa_resource.py validate <fitur|folder>
  python3 scripts/qa_resource.py budget <fitur|folder> [--plan]
  python3 scripts/qa_resource.py use <fitur|folder> <jenis>:<n>@<akun|role> [--tc <ID>] [--platform web|android] [--note "<teks>"]
  python3 scripts/qa_resource.py locks <fitur|folder>                 # lease akun aktif (projects/<slug>/.locks, dipasang runner)
  python3 scripts/qa_resource.py release <fitur|folder> --account <AKUN>   # lepas lease yatim (proses sudah berhenti)

validate -> skema resources.yaml, jenis di field Resources TC dikenal, TC di one_shot ada, akun dikenal di project.yaml.
budget   -> per akun & jenis: kuota, terpakai sejak reset terakhir (runs/resource_usage.jsonl), sisa; --plan menambah rencana hari 1.
use      -> menambah satu baris pemakaian ke runs/resource_usage.jsonl (dipakai budget & qa_exec_plan untuk hari ini).
            Runner web & mobile mencatat pemakaian TC yang dijalankan secara otomatis (source=runner).
locks    -> lease aktif/kedaluwarsa. Lease hanya mencegah dua run bersamaan di KOMPUTER YANG SAMA (folder projects/ lokal).
Log naratif (mis. runs/akun-harian.md) tetap boleh dipakai; ledger ini yang dibaca skrip.
"""
import json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import exec_plan as XP  # noqa: E402
import qa_paths  # noqa: E402
from tc_parser import parse  # noqa: E402


def feature_dir(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg)
    fd = os.path.join(qa_paths.features_dir() or '', arg)
    if os.path.isdir(fd):
        return fd
    sys.exit(f'Folder fitur tidak ditemukan: {arg}')


def load(fdir):
    pdir = os.path.dirname(os.path.dirname(fdir))
    rf = os.path.join(pdir, 'resources.yaml')
    return XP.read_yaml(os.path.join(pdir, 'project.yaml')), XP.read_yaml(rf), rf


def known_accounts(project):
    acc = set()
    for r in ((project or {}).get('roles') or {}).values():
        acc |= set((r or {}).get('accounts') or [])
    for pf in ((project or {}).get('platform_accounts') or {}).values():
        if isinstance(pf, dict):
            acc |= set(pf.values())
        elif isinstance(pf, list):
            acc |= set(pf)
    return acc


def validate(fdir):
    project, res, rf = load(fdir)
    errs, warns = [], []
    if not os.path.exists(rf):
        print(f'resources.yaml belum ada ({rf}) — salin dari projects/_template/resources.yaml bila fitur memakai kuota.'); return 0
    kinds = res.get('kinds') or {}
    for k, v in kinds.items():
        if not isinstance(v, dict):
            errs.append(f'kinds.{k} harus mapping'); continue
        for f in ('quota_per_day', 'cooldown_min'):
            if f in v and not isinstance(v[f], (int, float)):
                errs.append(f'kinds.{k}.{f} harus angka')
        if 'reset' in v and not re.match(r'^\d{1,2}:\d{2}$', str(v['reset'])):
            errs.append(f'kinds.{k}.reset harus "HH:MM"')
    accs = known_accounts(project)
    tcf = qa_paths.artifact(fdir, 'testcases_md')
    tcs = parse(open(tcf, encoding='utf-8').read()) if os.path.exists(tcf) else []
    ids = {t['id'] for t in tcs}
    for o in res.get('one_shot') or []:
        if accs and o.get('account') not in accs:
            warns.append(f"one_shot: akun {o.get('account')} tidak ada di project.yaml")
        for k in ('needed_by', 'changed_by'):
            for t in o.get(k) or []:
                if ids and t not in ids:
                    warns.append(f"one_shot {o.get('account')}: {k} {t} tidak ada di test case fitur ini")
    for a in res.get('shared_accounts') or []:
        if accs and a not in accs:
            warns.append(f'shared_accounts: {a} tidak ada di project.yaml')
    for t in tcs:
        for k, n, who in XP.parse_resources(t.get('resources')):
            if k not in kinds:
                errs.append(f"{t['id']}: Resources jenis \"{k}\" tidak ada di resources.yaml")
        if str(t.get('resources') or '').strip() and not XP.parse_resources(t.get('resources')):
            errs.append(f"{t['id']}: format Resources tidak dikenal \"{t['resources']}\" (pakai <jenis>:<n>@<role|akun>)")
    for e in errs:
        print('ERROR  ' + e)
    for w in warns:
        print('PERINGATAN  ' + w)
    print(f'validate: {len(errs)} error, {len(warns)} peringatan ({len(kinds)} jenis, {len(res.get("one_shot") or [])} status sekali jalan).')
    return 1 if errs else 0


def budget(fdir, a):
    project, res, rf = load(fdir)
    kinds = res.get('kinds') or {}
    if not kinds:
        print('Tidak ada kinds di resources.yaml.'); return 0
    now = datetime.now()
    used = XP.usage_in_period(XP.read_ledger(fdir), kinds, now)
    plan_use = {}
    if '--plan' in a:
        sys.path.insert(0, HERE)
        import qa_exec_plan as QE
        plan = QE.make_plan(fdir, [])[0]
        for r in plan.rows:
            if r['day'] == 1:
                for k, n, who in XP.parse_resources(r['resources']):
                    acc = XP.account_for(who, r['platform'], project) if who else r['account']
                    plan_use[(k, acc)] = plan_use.get((k, acc), 0) + n
    accs = sorted({a2 for (_, a2) in list(used) + list(plan_use)})
    print(f'Sisa kuota per {now:%Y-%m-%d %H:%M} (sejak reset terakhir tiap jenis):')
    print(f"  {'Akun':<22}{'Jenis':<14}{'Kuota':>12}{'Terpakai':>12}" + (f"{'Rencana h1':>12}" if plan_use else '') + f"{'Sisa':>12}")
    for acc in accs or ['—']:
        for k, spec in kinds.items():
            q = spec.get('quota_per_day')
            u = used.get((k, acc), 0); p = plan_use.get((k, acc), 0)
            if not u and not p and accs:
                continue
            sisa = '-' if q is None else f'{q - u - p:g}'
            flag = '  <-- KURANG' if q is not None and q - u - p < 0 else ''
            print(f"  {acc:<22}{k:<14}{('-' if q is None else f'{q:g}'):>12}{u:>12g}" + (f'{p:>12g}' if plan_use else '') + f'{sisa:>12}{flag}')
    if not accs:
        print('  Belum ada pemakaian tercatat (runs/resource_usage.jsonl) — catat dengan: qa_resource.py use …')
    return 0


def use(fdir, a):
    project, res, rf = load(fdir)
    if len(a) < 1 or not XP.parse_resources(a[0]):
        print('Format: use <fitur> <jenis>:<n>@<akun|role>'); return 1
    k, n, who = XP.parse_resources(a[0])[0]
    if k not in (res.get('kinds') or {}):
        print(f'Jenis "{k}" tidak ada di resources.yaml.'); return 1
    pf = a[a.index('--platform') + 1] if '--platform' in a else 'web'
    acc = XP.account_for(who, pf, project) if who else ''
    if not acc or acc == 'BELUM-ADA-AKUN':
        print('Sebutkan akun/role setelah @, mis. otp:1@OWNER_1'); return 1
    row = {'t': datetime.now().isoformat(timespec='seconds'), 'kind': k, 'n': n, 'account': acc,
           'tc': a[a.index('--tc') + 1] if '--tc' in a else None, 'note': a[a.index('--note') + 1] if '--note' in a else None}
    os.makedirs(os.path.join(fdir, 'runs'), exist_ok=True)
    with open(os.path.join(fdir, 'runs', 'resource_usage.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(f'Dicatat: {k} {n:g} @ {acc}' + (f" ({row['tc']})" if row['tc'] else ''))
    return 0


def lock_state(l):
    """aktif / kedaluwarsa / proses berhenti (lihat scripts/lib/lease.cjs)."""
    import socket
    try:
        since = datetime.fromisoformat(str(l.get('since', '')).replace('Z', '+00:00')).timestamp()
    except Exception:  # noqa: BLE001
        return 'tidak terbaca'
    if since + float(l.get('ttl_min') or 120) * 60 < datetime.now().timestamp():
        return 'kedaluwarsa'
    if l.get('host') == socket.gethostname():
        try:
            os.kill(int(l.get('pid')), 0)
        except PermissionError:
            return 'aktif'
        except Exception:  # noqa: BLE001
            return 'proses berhenti'
    return 'aktif'


def read_locks(pdir):
    out = []
    ld = os.path.join(pdir, '.locks')
    for f in sorted(os.listdir(ld)) if os.path.isdir(ld) else []:
        if f.endswith('.json'):
            try:
                l = json.load(open(os.path.join(ld, f), encoding='utf-8')); l['state'] = lock_state(l); l['_file'] = os.path.join(ld, f); out.append(l)
            except Exception:  # noqa: BLE001
                pass
    return out


def locks(fdir, a):
    pdir = os.path.dirname(os.path.dirname(fdir))
    ls = read_locks(pdir)
    if '--account' in a and a[0] == '__release__':
        acc = a[a.index('--account') + 1]
        for l in ls:
            if l.get('account') == acc:
                if l['state'] == 'aktif':
                    print(f'Lease {acc} masih aktif (proses {l.get("pid")} hidup) — tidak dilepas.'); return 1
                os.remove(l['_file']); print(f'Lease {acc} dilepas ({l["state"]}).'); return 0
        print(f'Tidak ada lease untuk {acc}.'); return 0
    if not ls:
        print('Tidak ada lease akun.'); return 0
    for l in ls:
        print(f"{l.get('account'):<22} {l['state']:<16} {l.get('owner')} · {l.get('feature') or '-'}/{l.get('plan') or '-'} · sejak {l.get('since')}")
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ('validate', 'budget', 'use', 'locks', 'release'):
        print(__doc__); return 1
    fdir = feature_dir(argv[1])
    return {'validate': lambda: validate(fdir), 'budget': lambda: budget(fdir, argv[2:]), 'use': lambda: use(fdir, argv[2:]),
            'locks': lambda: locks(fdir, argv[2:]), 'release': lambda: locks(fdir, ['__release__'] + argv[2:])}[argv[0]]()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
