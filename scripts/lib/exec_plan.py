"""Strategi eksekusi (standards/execution-plan.md): kelas & wave, urutan, estimasi, jadwal harian, sumber daya, validasi.

Murni logika (tanpa I/O file keluaran) supaya dipakai bersama oleh qa_exec_plan.py, qa_resource.py, qa_manual_results.py dan selftest.
"""
import glob, heapq, json, math, os, re, statistics
from datetime import datetime, timedelta

from exec_class import CLASSES, WAVE, declared, exec_class, integration_of, priority, tc_type
from tc_parser import chain_of, depends_of, not_ready_reason, roles_of

DEFAULT_COEF = {'prep': 2, 'group_prep': 5, 'step': 0.75, 'expected': 0.5, 'manual_step': 2, 'mutation': 1,
                'role_switch': 3, 'day_minutes': 360}
WAVES = ('W0', 'W1', 'W2', 'W3', 'W4', 'W5')
WAVE_NAME = {'W0': 'Smoke', 'W1': 'Core', 'W2': 'Happy path', 'W3': 'Negatif / Edge / Extended', 'W4': 'Integrasi',
             'W5': 'Eksploratif'}
LAYERS = ('ui', 'api', 'db', 'log')
RESULT_CHOICES = ('PASSED', 'PASSED (LOW CONFIDENCE)', 'PARTIAL', 'FAILED', 'BLOCKED', 'NOT IN SCOPE', 'SKIP')
FAIL_CATEGORIES = ('product', 'environment', 'data', 'test', 'automation')
NONE = ('', '—', '-', '–', 'none', 'tidak ada')
MANUAL_RE = re.compile(r'\bmanual\b|\bbaca\b.{0,40}\b(otp|kode|pesan)\b|dari\s+(whatsapp|wa|sms|email)\b|di\s+perangkat\b', re.I)
PRIO_RANK = {'P1': 1, 'P2': 2, 'P3': 3, 'P4': 4}


# ---------- input proyek ----------
def read_yaml(path):
    if not path or not os.path.exists(path):
        return {}
    import yaml
    return yaml.safe_load(open(path, encoding='utf-8')) or {}


def coefficients(project):
    c = dict(DEFAULT_COEF)
    for k, v in ((project or {}).get('estimation') or {}).items():
        if k in c and isinstance(v, (int, float)):
            c[k] = v
    return c


def expand_ac(text):
    """'AC-01–AC-03, AC-07' -> {AC-01, AC-02, AC-03, AC-07}; ID risiko (XXX-RSK-001) ikut."""
    out = set()
    for a, b in re.findall(r'AC-(\d+)\s*[–-]\s*AC-(\d+)', text):
        w = len(a)
        out |= {f'AC-{i:0{w}d}' for i in range(int(a), int(b) + 1)}
    out |= set(re.findall(r'AC-[\w.]+', text))
    return out


def high_risk_ids(analysis_text):
    """AC & ID risiko dari baris tabel risiko (| <ID>-RSK-nnn | … | Dampak | …) berdampak Critical/High."""
    out = set()
    for line in (analysis_text or '').splitlines():
        cells = [c.strip().strip('*') for c in line.strip().strip('|').split('|')]
        if len(cells) < 4 or not re.match(r'^[A-Z0-9]+-RSK-\d+', cells[0]):
            continue
        if cells[2].lower() in ('critical', 'high', 'kritis', 'tinggi'):
            out.add(cells[0])
            out |= expand_ac(cells[-1])
    return out


def account_for(who, platform, project):
    """'owner_vip' (role) -> akun platform (project.yaml › platform_accounts / roles); 'OWNER_VIP_1' (akun) tetap."""
    who = (who or '').strip()
    if re.match(r'^[A-Z][A-Z0-9_]*_\d+$', who):
        return who
    role = who.lower()
    pa = ((project or {}).get('platform_accounts') or {}).get(platform or 'web') or {}
    if pa.get(role):
        return pa[role]
    acc = (((project or {}).get('roles') or {}).get(role) or {}).get('accounts') or []
    return acc[0] if acc else 'BELUM-ADA-AKUN'


def parse_resources(text):
    """'otp:1@owner_vip; wd:1@owner_vip' -> [('otp', 1.0, 'owner_vip'), …]."""
    out = []
    for part in re.split(r'[;,]', str(text or '')):
        m = re.match(r'\s*([\w.-]+)\s*:\s*([\d.]+)\s*(?:@\s*([\w.-]+))?\s*$', part)
        if m:
            out.append((m.group(1).lower(), float(m.group(2)), m.group(3) or ''))
    return out


def platforms_of(tc):
    raw = (tc.get('platforms') or '').lower()
    out = []
    for p in re.split(r'[,/;\s]+', raw):
        p = {'browser': 'web', 'mobile': 'android', 'mob': 'android'}.get(p, p)
        if p in ('web', 'android', 'ios', 'api') and p not in out:
            out.append(p)
    return out or ['web']


# ---------- estimasi ----------
def layer_of(expected_item):
    m = re.match(r'\s*\[(UI|API|DB|LOG)\]', str(expected_item), re.I)
    return m.group(1).lower() if m else 'ui'


def manual_steps(tc):
    mode = str(tc.get('mode', '')).strip().lower()
    steps = tc.get('steps') or []
    if mode == 'manual':
        return len(steps)
    if mode == 'auto':
        return 0
    return sum(1 for s in steps if MANUAL_RE.search(str(s)))


def est_manual(tc, coef, layers, first_in_group=True, role_switch=False):
    steps = tc.get('steps') or []
    exp = sum(1 for e in tc.get('expected') or [] if layer_of(e) in layers)
    mut = sum(str(s).count('[MUTATION:') for s in steps)
    v = (coef['prep'] + (coef['group_prep'] if first_in_group else 0) + coef['step'] * len(steps) + coef['expected'] * exp
         + coef['manual_step'] * manual_steps(tc) + coef['mutation'] * mut + (coef['role_switch'] if role_switch else 0))
    return round(v, 2)


def auto_durations(fdir, data_path=lambda p: p):
    """Median durasi (menit) per TC dari run otomatis (rentang timestamp actions.jsonl) — 'Est otomatis'."""
    idx = _load(os.path.join(fdir, 'runs', 'index.json'), {}) or {}
    per = {}
    for r in idx.get('runs') or []:
        if r.get('executor') == 'manual' or not r.get('path'):
            continue
        f = os.path.join(data_path(r['path']), 'actions.jsonl')
        if not os.path.exists(f):
            continue
        span = {}
        for line in open(f, encoding='utf-8'):
            try:
                a = json.loads(line)
                t = datetime.fromisoformat(a['t'].replace('Z', '+00:00')).timestamp()
            except Exception:  # noqa: BLE001
                continue
            if a.get('tcId'):
                lo, hi = span.get(a['tcId'], (t, t))
                span[a['tcId']] = (min(lo, t), max(hi, t))
        for k, (lo, hi) in span.items():
            if hi > lo:
                per.setdefault(k, []).append((hi - lo) / 60)
    return {k: round(statistics.median(v), 1) for k, v in per.items()}


def manual_durations(fdir, data_path=lambda p: p):
    """Durasi aktual (menit) dari run manual (qa_manual_results.py) per TC -> daftar."""
    idx = _load(os.path.join(fdir, 'runs', 'index.json'), {}) or {}
    per = {}
    for r in idx.get('runs') or []:
        if r.get('executor') != 'manual' or not r.get('path'):
            continue
        rr = _load(os.path.join(data_path(r['path']), 'run_results.json'), {}) or {}
        for t in rr.get('testcases') or []:
            if isinstance(t.get('duration_min'), (int, float)) and t['duration_min'] > 0:
                per.setdefault(t['id'], []).append(float(t['duration_min']))
    return per


def _load(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        return default


# ---------- sumber daya ----------
def period_start(now, reset='00:00'):
    h, m = (int(x) for x in str(reset or '00:00').split(':')[:2])
    st = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return st if now >= st else st - timedelta(days=1)


def usage_in_period(ledger, kinds, now):
    """{(jenis, akun): jumlah} pemakaian sejak reset terakhir tiap jenis."""
    out = {}
    for u in ledger:
        k = u.get('kind'); spec = kinds.get(k) or {}
        try:
            t = datetime.fromisoformat(u['t'])
        except Exception:  # noqa: BLE001
            continue
        if t.tzinfo:  # bertanda zona -> waktu lokal mesin (sama dengan `now`)
            t = t.astimezone().replace(tzinfo=None)
        if t >= period_start(now, spec.get('reset', '00:00')):
            out[(k, u.get('account'))] = out.get((k, u.get('account')), 0) + float(u.get('n', 1))
    return out


def read_ledger(fdir):
    """Pemakaian sumber daya untuk SEMUA fitur di project yang sama: kuota berlaku per akun, bukan per fitur
    (mis. fitur web, fitur mobile, dan salinan retrofit yang memakai akun & kuota yang sama). Ditulis per fitur."""
    feats = os.path.dirname(os.path.abspath(fdir))
    files = sorted(glob.glob(os.path.join(feats, '*', 'runs', 'resource_usage.jsonl')))
    own = os.path.join(fdir, 'runs', 'resource_usage.jsonl')
    if os.path.basename(feats) != 'features':  # folder di luar projects/<slug>/features -> hanya miliknya
        files = [own] if os.path.exists(own) else []
    out = []
    for f in files:
        for line in open(f, encoding='utf-8'):
            try:
                u = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            u.setdefault('feature', os.path.basename(os.path.dirname(os.path.dirname(f))))
            out.append(u)
    return out


# ---------- rencana ----------
class Plan:
    def __init__(self):
        self.rows, self.errors, self.warnings, self.shifts, self.days = [], [], [], [], []
        self.deprecated = []


def build(tcs, project=None, resources=None, analysis_text='', layers=LAYERS, platforms=None, used_today=None,
          auto_est=None):
    """tcs: hasil tc_parser.parse. Mengembalikan Plan (rows berurutan dengan wave, urutan, hari, est)."""
    P = Plan(); project = project or {}; resources = resources or {}; auto_est = auto_est or {}
    # TC usang (Status Deprecated/Usang) tidak dijadwalkan dan tidak dihitung Est; tetap ada di file TC & Excel.
    P.deprecated = [t['id'] for t in tcs if str(t.get('status') or '').strip().lower() in ('deprecated', 'usang')]
    if P.deprecated:
        tcs = [t for t in tcs if t['id'] not in set(P.deprecated)]
        P.warnings.append(f"{len(P.deprecated)} TC usang tidak dijadwalkan: {', '.join(P.deprecated)}.")
    coef = coefficients(project); kinds = resources.get('kinds') or {}
    hr = high_risk_ids(analysis_text)
    by_id = {t['id']: t for t in tcs}

    # 1. kelas, wave dasar, dependensi (eksplisit + implisit dari status akun sekali jalan)
    cls, base, deps, why_dep = {}, {}, {}, {}
    for t in tcs:
        d, reason = declared(t)
        if str(t.get('exec_class', '')).strip() and not d:
            P.errors.append(f"{t['id']}: Exec class \"{t['exec_class']}\" tidak dikenal (pilihan: {', '.join(CLASSES)}).")
        c = exec_class(t, hr)
        cls[t['id']] = c; base[t['id']] = WAVE[c]
        deps[t['id']] = [x for x in depends_of(t) if x != t['id']]
        for x in deps[t['id']]:
            if x not in by_id:
                P.errors.append(f"{t['id']}: Depends on {x} tidak ada di file test case.")
        integ = str(t.get('integrasi', '')).strip()
        if integ.lower() not in NONE and d and d != 'integration' and WAVE[d] < 'W4' and not reason:
            P.errors.append(f"{t['id']}: Integrasi \"{integ}\" tetapi Exec class {d} tanpa alasan pengecualian — "
                            f"tulis \"{d} (alasan: …)\" atau ubah ke integration.")
    for o in resources.get('one_shot') or []:
        for c in o.get('changed_by') or []:
            for n in o.get('needed_by') or []:
                if c in by_id and n in by_id and n not in deps[c]:
                    deps[c].append(n); why_dep[(c, n)] = f"status akun {o.get('account')} \"{o.get('state')}\" dipakai {n} lebih dulu"
    # rantai state (D-049): anggota ke-n bergantung pada anggota sebelumnya; dijalankan berurutan tanpa disela, satu hari
    chains = {}
    for t in tcs:
        c = chain_of(t)
        if c:
            chains.setdefault(c[0], []).append((c[1], t['id']))
    chain_pos = {}
    for name, mem in chains.items():
        mem.sort()
        if len(mem) < 2:
            P.warnings.append(f"Rantai {name} hanya punya 1 anggota ({mem[0][1]}) — periksa field Chain.")
        for k, (pos, tid) in enumerate(mem):
            chain_pos[tid] = (name, pos, k)
            if k:
                prev = mem[k - 1][1]
                if prev not in deps[tid]:
                    deps[tid].append(prev); why_dep[(tid, prev)] = f'rantai state {name}'
    for t in tcs:
        for x in deps[t['id']]:
            if cls.get(t['id']) == 'smoke' and x in cls and cls[x] != 'smoke':
                P.errors.append(f"{t['id']} (smoke) bergantung pada {x} ({cls[x]}) — smoke tidak boleh bergantung pada TC non-smoke.")

    # siklus
    color = {}
    def visit(n, stack):
        color[n] = 1
        for m in deps.get(n, []):
            if m not in by_id:
                continue
            if color.get(m) == 1:
                P.errors.append('Siklus Depends on: ' + ' → '.join(stack[stack.index(m):] + [m]) if m in stack else f'Siklus Depends on melalui {m}')
            elif not color.get(m):
                visit(m, stack + [m])
        color[n] = 2
    for t in tcs:
        if not color.get(t['id']):
            visit(t['id'], [t['id']])
    if any(e.startswith('Siklus') for e in P.errors):
        return P

    # 2. wave efektif: tidak lebih awal dari dependensinya
    wave = dict(base)
    changed = True
    while changed:
        changed = False
        for t in tcs:
            for x in deps[t['id']]:
                if x in wave and wave[x] > wave[t['id']]:
                    P.shifts.append(f"{t['id']}: {wave[t['id']]} → {wave[x]} karena bergantung pada {x} ({wave[x]})"
                                    + (f" — {why_dep[(t['id'], x)]}" if (t['id'], x) in why_dep else ''))
                    wave[t['id']] = wave[x]; changed = True

    for name, mem in chains.items():
        top = max(wave[tid] for _, tid in mem)
        for _, tid in mem:
            if wave[tid] != top:
                P.shifts.append(f"{tid}: {wave[tid]} → {top} karena rantai state {name} dijalankan utuh dalam satu wave")
                wave[tid] = top

    # 3. baris per platform × role
    rows = []
    for t in tcs:
        for pf in platforms_of(t):
            if platforms and pf not in platforms:
                continue
            for role in roles_of(t.get('role')) or ['-']:
                acc = account_for(role, pf, project) if role != '-' else '-'
                rows.append({'id': t['id'], 'title': t.get('title', ''), 'platform': pf, 'role': role, 'account': acc,
                             'session': f'{pf} · {role} · {acc}', 'wave': wave[t['id']], 'class': cls[t['id']],
                             'priority': priority(t) or 'P3', 'type': tc_type(t) or '', 'mode': (t.get('mode') or '').lower() or ('semi' if manual_steps(t) else 'auto'),
                             'integrasi': integration_of(t) or '—', 'setup_group': (t.get('setup_group') or '').strip() or '—',
                             'resources': t.get('resources') or '', 'window': (t.get('window') or '').strip(),
                             'chain': (f"{chain_pos[t['id']][0]} · {chain_pos[t['id']][1]}" if t['id'] in chain_pos else ''),
                             'depends': deps[t['id']], 'not_ready': not_ready_reason(t, pf) or (f'akun role {role} belum ada di project.yaml' if acc == 'BELUM-ADA-AKUN' else None), 'tc': t})
    if not rows:
        P.warnings.append('Tidak ada TC untuk platform yang dipilih.')
        return P

    # 4. urutan di dalam wave: topologis → sesi → setup group → prioritas → ID
    sess_rank = {}
    for r in sorted(rows, key=lambda r: (r['platform'], PRIO_RANK.get(r['priority'], 3), r['role'])):
        sess_rank.setdefault((r['wave'], r['session']), len(sess_rank))
    base_key = lambda r: (WAVES.index(r['wave']), sess_rank[(r['wave'], r['session'])], r['setup_group'] == '—', r['setup_group'],
                          PRIO_RANK.get(r['priority'], 3), r['id'])
    head_row = {}
    for r in rows:
        cp = chain_pos.get(r['id'])
        if cp and cp[2] == 0:
            head_row[(cp[0], r['session'])] = r
    def key(r):
        cp = chain_pos.get(r['id'])
        h = head_row.get((cp[0], r['session'])) if cp else None
        return base_key(h) + (cp[2],) if h is not None else base_key(r) + (0,)
    for name, mem in chains.items():
        sess = {r['session'] for r in rows if r['id'] in {tid for _, tid in mem}}
        if len(sess) > 1:
            P.warnings.append(f"Rantai {name} melintasi sesi berbeda ({', '.join(sorted(sess))}) — rantai hanya dijamin berurutan dalam satu sesi platform × role.")
    ordered, done = [], set()
    rows_of = {}
    for i, r in enumerate(rows):
        rows_of.setdefault(r['id'], []).append(i)
    indeg = {i: 0 for i in range(len(rows))}; children = {i: [] for i in range(len(rows))}
    for i, r in enumerate(rows):
        for x in r['depends']:
            same = [j for j in rows_of.get(x, []) if rows[j]['platform'] == r['platform']] or rows_of.get(x, [])
            for j in same:
                indeg[i] += 1; children[j].append(i)
    heap = [(key(rows[i]), i) for i in indeg if indeg[i] == 0]
    heapq.heapify(heap)
    while heap:
        _, i = heapq.heappop(heap); ordered.append(rows[i]); done.add(i)
        for c in children[i]:
            indeg[c] -= 1
            if indeg[c] == 0:
                heapq.heappush(heap, (key(rows[c]), c))

    # 5. estimasi (grup & ganti akun dihitung pada urutan final)
    seen_group = set()
    role_of_tc = {r['id']: r['role'] for r in ordered}
    for r in ordered:
        g = (r['session'], r['setup_group'])
        first = r['setup_group'] == '—' or g not in seen_group
        seen_group.add(g)
        switch = any(role_of_tc.get(x) not in (None, r['role']) for x in r['depends'])
        r['est'] = est_manual(r['tc'], coef, layers, first, switch)
        r['est_auto'] = auto_est.get(r['id'])
        r['first_in_group'] = first

    # 6. jadwal harian: kapasitas menit + kuota sumber daya per akun (sejak reset) + jeda; W0 harus selesai sebelum wave lain
    pending = list(ordered); day = 0; seq = 0; placed = set()
    used_today = dict(used_today or {})
    remaining = {}
    for r in ordered:
        remaining[(r['id'], r['platform'])] = remaining.get((r['id'], r['platform']), 0) + 1
    for r in ordered:
        ks = set()
        for x in r['depends']:
            same = (x, r['platform'])
            ks |= {same} if same in remaining else {k for k in remaining if k[0] == x}
        r['_dep_keys'] = ks
    while pending and day < 60:
        day += 1; minutes = 0.0; use = dict(used_today) if day == 1 else {}; last_use = {}
        progress = True
        while progress:
            progress = False
            for r in list(pending):
                if r not in pending:
                    continue
                cp = chain_pos.get(r['id'])
                if cp and cp[2] > 0 and any(p is not r and chain_pos.get(p['id'], (None,))[0] == cp[0] and p['session'] == r['session'] for p in pending if chain_pos.get(p['id'], (None, 0, 9))[2] < cp[2]):
                    continue  # anggota rantai ditempatkan bersama kepala rantainya
                block = [r]
                if cp and cp[2] == 0:
                    block += sorted([p for p in pending if p is not r and chain_pos.get(p['id'], (None,))[0] == cp[0] and p['session'] == r['session']],
                                    key=lambda p: chain_pos[p['id']][2])
                inside = {(b['id'], b['platform']) for b in block}
                if any(k not in placed and k not in inside for b in block for k in b['_dep_keys']):
                    continue
                if r['wave'] != 'W0' and any(p['wave'] == 'W0' for p in pending):
                    continue
                need = []
                for b in block:
                    for k, n, who in parse_resources(b['resources']):
                        acc = account_for(who, b['platform'], project) if who else b['account']
                        need.append((k, n, acc))
                agg = {}
                for k, n, acc in need:
                    agg[(k, acc)] = agg.get((k, acc), 0) + n
                over = [(k, acc) for (k, acc), n in agg.items() if (kinds.get(k) or {}).get('quota_per_day') is not None
                        and use.get((k, acc), 0) + n > float(kinds[k]['quota_per_day'])]
                wait = sum(float((kinds.get(k) or {}).get('cooldown_min') or 0) for k, n, acc in need if (k, acc) in last_use)
                if over:
                    if not r.get('_over_noted'):
                        P.shifts.append(f"{r['id']} ({r['session']}): digeser dari hari {day} — kuota "
                                        + ', '.join(f"{k}@{a}" for k, a in over) + ' habis')
                        r['_over_noted'] = True
                    continue
                blk_est = sum(b['est'] for b in block)
                if minutes > 0 and minutes + blk_est + wait > coef['day_minutes']:
                    continue
                for j, b in enumerate(block):
                    seq += 1; minutes += b['est'] + (wait if j == 0 else 0)
                    b.update(order=seq, day=day, wait=wait if j == 0 else 0)
                    remaining[(b['id'], b['platform'])] -= 1
                    if remaining[(b['id'], b['platform'])] == 0:
                        placed.add((b['id'], b['platform']))
                    pending.remove(b)
                for k, n, acc in need:
                    use[(k, acc)] = use.get((k, acc), 0) + n; last_use[(k, acc)] = True
                progress = True
                if minutes >= coef['day_minutes']:
                    break
            if minutes >= coef['day_minutes']:
                break
        P.days.append({'day': day, 'minutes': round(minutes, 1), 'usage': {f'{k}@{a}': v for (k, a), v in use.items()}})
    for r in pending:
        r.update(order=None, day=None, wait=0)
        P.warnings.append(f"{r['id']} ({r['session']}) tidak terjadwal dalam 60 hari — periksa kuota/dependensi.")
    P.rows = sorted(ordered, key=lambda r: (r['order'] is None, r['order'] or 0))
    P.days = [d for d in P.days if d['minutes'] > 0]
    _checks(P, tcs, hr, kinds)
    return P


def _checks(P, tcs, hr, kinds):
    n = len(tcs)
    by = {}
    for r in P.rows:
        by.setdefault(r['id'], r)
    smoke = [i for i, r in by.items() if r['class'] == 'smoke']
    if not smoke:
        P.warnings.append('Tidak ada TC smoke — tandai alur dasar dengan tag `smoke` atau `Exec class: smoke`.')
    elif n and len(smoke) / n > 0.10:
        P.warnings.append(f'Smoke {len(smoke)}/{n} TC ({len(smoke) * 100 // n}%) > 10% suite — pertimbangkan memperkecil (peringatan saja).')
    core_cov = set()
    for t in tcs:
        if by.get(t['id'], {}).get('class') in ('core', 'smoke'):
            core_cov |= expand_ac(str(t.get('covers', ''))) | set(re.findall(r'[A-Z0-9]+-RSK-\d+', str(t.get('covers', ''))))
    miss = sorted(a for a in hr if a.startswith('AC-') and a not in core_cov)
    if miss:
        P.warnings.append('AC berisiko Critical/High tanpa TC core/smoke: ' + ', '.join(miss[:15]) + (' …' if len(miss) > 15 else ''))
    cnt = {}
    for r in by.values():
        cnt[r['priority']] = cnt.get(r['priority'], 0) + 1
    for p, c in cnt.items():
        if n >= 10 and c / n > 0.5:
            P.warnings.append(f'Prioritas {p} = {c}/{n} TC (>50%) — prioritas kurang membedakan.')
    for r in by.values():
        for k, _, _ in parse_resources(r['resources']):
            if kinds and k not in kinds:
                P.warnings.append(f"{r['id']}: Resources jenis \"{k}\" tidak ada di resources.yaml.")
        if r['window']:
            P.warnings.append(f"{r['id']}: berwaktu ({r['window']}) — jadwalkan manual pada jendela itu.")
    if P.shifts:
        P.warnings.append(f'{len(P.shifts)} pergeseran jadwal/wave — lihat bagian Pergeseran.')


def wave_stats(P, latest=None):
    """Ringkasan per wave: jumlah baris, est, rekap status terakhir."""
    latest = latest or {}
    out = []
    for w in WAVES:
        rs = [r for r in P.rows if r['wave'] == w]
        if not rs:
            continue
        st = {}
        for r in rs:
            s = latest.get((r['id'], r['platform'], r['role'])) or 'Belum dijalankan'
            st[s] = st.get(s, 0) + 1
        out.append({'wave': w, 'name': WAVE_NAME[w], 'rows': len(rs), 'tcs': len({r['id'] for r in rs}),
                    'est': round(sum(r['est'] for r in rs), 1), 'status': st})
    return out


def num(v):
    """25000000 -> '25.000.000'; 3.0 -> '3'."""
    return f'{v:,.0f}'.replace(',', '.') if abs(v) >= 10000 else f'{v:g}'


def fmt_min(m):
    m = int(math.ceil(m or 0))
    return f'{m} mnt' if m < 60 else f'{m // 60} j {m % 60:02d} mnt'
