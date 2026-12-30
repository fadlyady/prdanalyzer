#!/usr/bin/env python3
"""Readiness data & environment — persiapan lengkap di awal agar eksekusi browser/mobile berjalan mulus (keputusan user 2026-12-01).

Alur kerja: analisa -> dokumen analisa -> generate test case + PASTIKAN DATA LENGKAP -> env & pendukung lengkap -> eksekusi.

  python3 scripts/qa_readiness.py tc  <02-testcases.md> [--mark-blocked]
      Tahap generate test case. Mengumpulkan semua data yang dipakai TC: {{data.<set>.<field>}} (projects/<slug>/data/sets.yaml),
      {{secret:KEY}} (.secrets/<ALIAS>.env — key harus ada DAN terisi nilai non-placeholder; nilai tidak pernah ditulis ke output), {{role:x}} (USER_/PASS_),
      dan file uji (nama file ber-ekstensi di test-data/files fitur atau runner-skill/testcase-support/fixtures). Output: 01-data-requirements.md di folder fitur.
      Data "Kurang" harus dilengkapi user dulu; data yang sengaja di-skip -> TC terkait diberi label BLOCKED (--mark-blocked
      menulis "Blocked by: data ..." ke TC berstatus Ready; hanya di dalam blok TC itu sendiri: "—" diganti, isi lain (mis. Q-xx)
      ditambah "; data ...", klausa "data ..." lama diperbarui — aman dijalankan ulang).
      Placeholder template (example.com, your-...-here, <...>, changeme, xxxx) dihitung "Kurang", bukan "Tersedia".
  python3 scripts/qa_readiness.py run <plan.json>
      Sebelum eksekusi. Cek env & pendukung: key .secrets (URL target, kredensial role, reviewer, saluran persetujuan, batas mode,
      penerima bila ada kirim/broadcast, key yang dirujuk plan), file upload, rujukan tanggal, dependensi lokal (PyYAML, node,
      modul MCP), konfigurasi MCP, target selector yang belum terbukti (perlu probe), data terjadwal tanpa teardown.
      Output: plans/<plan>.readiness.md (satu per plan, tidak saling menimpa). Exit 1 bila ada yang "Kurang".
"""
import json, os, re, shutil, subprocess, sys
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib')); sys.path.insert(0, HERE)
from tc_parser import parse, roles_of  # noqa: E402

DATA_RX = re.compile(r'\{\{\s*data\.([\w.]+?)\s*\}\}')
SECREF_RX = re.compile(r'\{\{\s*secret:([A-Z0-9_]+)')
ROLE_RX = re.compile(r'\{\{\s*role\s*:\s*([^}]+?)\s*\}\}', re.I)
FILE_RX = re.compile(r'\b([\w.-]+\.(?:csv|xlsx|xls|jpe?g|png|pdf|mp4|docx|txt|json))\b', re.I)
DATE_RX = re.compile(r'\{\{\s*date:([^}]+?)\s*\}\}')
import qa_paths  # noqa: E402  (scripts/lib sudah di sys.path)
FEATURE_DIR = None  # diisi cmd_tc/cmd_run dari lokasi file -> file uji fitur dicari lebih dulu
MODES = ['safe', 'ask', 'full', 'full_external']


def parse_env(path):
    env = {}
    if not os.path.isfile(path): return env
    for line in open(path, encoding='utf-8'):
        t = line.strip()
        if not t or t.startswith('#') or '=' not in t: continue
        k, v = t.split('=', 1)
        env[k.strip().replace('export ', '')] = v.strip().strip('"').strip("'")
    return env


PLACEHOLDER_RX = re.compile(r'^<[^>]*>$|example\.(?:com|org|net)\b|^example$|\byour[-_][\w-]*[-_]here\b|changeme|^(?:todo|tbd|placeholder|isi|-)$|x{4,}', re.I)


def filled(v):
    """Nilai .secrets dianggap ada bila tidak kosong dan bukan placeholder template. Nilai tidak pernah dicetak."""
    v = (v or '').strip()
    return bool(v) and not PLACEHOLDER_RX.search(v)


def role_ok(env, role):
    """Ada pasangan USER_<ROLE>_<n> & PASS_<ROLE>_<n> dengan n sama yang keduanya terisi."""
    r = role.upper(); pre = f'USER_{r}_'
    return any(filled(v) and filled(env.get(f'PASS_{r}_' + k[len(pre):])) for k, v in env.items() if k.startswith(pre))


def secret_note(env, k, alias):
    return f'key {k} belum ada di .secrets/{alias}.env' if k not in env else f'key {k} kosong / masih placeholder di .secrets/{alias}.env'


def profile():
    base = parse_env(qa_paths.env_file())
    alias = (os.environ.get('QA_ACTIVE_PROFILE') or base.get('QA_ACTIVE_PROFILE') or '').strip()
    sec_file = qa_paths.secrets_file(alias) if alias else None
    return alias, ({**base, **parse_env(sec_file)} if sec_file else base), sec_file


def load_sets(alias):
    """Data uji project + overlay fitur aktif (features/<fitur>/test-data/sets.yaml; nilai fitur menang)."""
    sets, files = qa_paths.load_sets(alias, FEATURE_DIR)
    return sets, ' + '.join(os.path.relpath(f, ROOT) for f in files) or os.path.relpath(qa_paths.project_path('data_sets', alias), ROOT)


def data_status(sets, dotted):
    node = sets
    for k in dotted.split('.'):
        node = node.get(k) if isinstance(node, dict) else None
        if node is None: return 'Kurang', 'tidak ada di sets.yaml'
    val = node.get('value') if isinstance(node, dict) else node
    if val is None or str(val).strip() == '': return 'Kurang', 'nilai kosong'
    v = str(val)
    if re.match(r'^<\s*skip', v, re.I) or 'SKIP' in v[:12]: return 'Di-skip', v.strip('<>')[:80]
    if v.startswith('<'): return 'Kurang', v.strip('<>')[:80]
    return 'Tersedia', ''


def find_file(name):
    f = qa_paths.find_support_file(name, FEATURE_DIR)
    return os.path.relpath(os.path.dirname(f), ROOT) if f else None


def tc_text(tc):
    parts = [tc.get('title', ''), tc.get('test_data') or '', tc.get('role') or '', *(tc.get('steps') or []), *(tc.get('precondition') or []), *(tc.get('expected') or [])]
    return '\n'.join(str(p) for p in parts)


def md_table(rows, head):
    out = ['| ' + ' | '.join(head) + ' |', '| ' + ' | '.join('---' for _ in head) + ' |']
    out += ['| ' + ' | '.join(str(c).replace('|', '\\|').replace('\n', ' ') for c in r) + ' |' for r in rows]
    return '\n'.join(out)


HEAD_RX = re.compile(r'^#{2,4}\s', re.M)
EMPTY_BLOCK = {'—', '-', '–', 'none', 'tidak ada', ''}


def mark_blocked(text, tcid, clause):
    """Tulis klausa blokir data HANYA di blok TC <tcid> (heading sampai heading berikutnya).
    '—' -> diganti; klausa 'data ...' lama -> diperbarui; isi lain (Q-xx, assumption) -> ditambah '; <klausa>'.
    Return (text, 1 bila berubah / 0). Blok tanpa field Blocked by tidak disentuh."""
    h = re.search(r'^#{2,4}\s*' + re.escape(tcid) + r'\b[^\n]*$', text, re.M)
    if not h: return text, 0
    nxt = HEAD_RX.search(text, h.end()); end = nxt.start() if nxt else len(text)
    blk = text[h.start():end]
    f = re.search(r'(-\s*\*\*Blocked by\*\*:[ \t]*)([^\n]*)', blk)
    if not f: return text, 0
    cur = f.group(2).strip()
    if cur.lower() in EMPTY_BLOCK: new = clause
    else:
        parts = [x.strip() for x in cur.split(';') if x.strip() and not x.strip().lower().startswith('data ')]
        new = '; '.join(parts + [clause])
    if new == cur: return text, 0
    blk = blk[:f.start(2)] + new + blk[f.end(2):]
    return text[:h.start()] + blk + text[end:], 1


def cmd_tc(args):
    global FEATURE_DIR
    src = os.path.abspath(args[0]); alias, env, sec_file = profile(); FEATURE_DIR = qa_paths.feature_dir_of(src)
    if not alias: sys.exit('QA_ACTIVE_PROFILE belum diset di .env.')
    sets, sets_p = load_sets(alias)
    tcs = parse(open(src, encoding='utf-8').read())
    items = {}  # key -> {kind, status, note, tcs:set}

    def add(key, kind, status, note, tcid):
        it = items.setdefault(key, {'kind': kind, 'status': status, 'note': note, 'tcs': set()}); it['tcs'].add(tcid)
    for tc in tcs:
        txt = tc_text(tc)
        for d in sorted(set(DATA_RX.findall(txt))):
            st, note = data_status(sets, d); add(f'data.{d}', 'data (sets.yaml)', st, note, tc['id'])
        for k in sorted(set(SECREF_RX.findall(txt))):
            ok = filled(env.get(k))
            add(f'secret:{k}', 'data uji (.secrets)', 'Tersedia' if ok else 'Kurang', '' if ok else secret_note(env, k, alias), tc['id'])
        for r in roles_of(tc.get('role')) or [x.strip().lower() for x in ROLE_RX.findall(txt)]:
            ok = role_ok(env, r)
            add(f'role:{r}', 'akun (.secrets)', 'Tersedia' if ok else 'Kurang', '' if ok else f'USER_{r.upper()}_n / PASS_{r.upper()}_n belum ada atau masih placeholder', tc['id'])
        for fn in sorted(set(FILE_RX.findall(txt))):
            if fn.lower().endswith(('.md', '.json')) and '/' in fn: continue
            d = find_file(fn); add(f'file:{fn}', 'file uji', 'Tersedia' if d else 'Kurang', d or 'tidak ada di test-data/files fitur / fixtures', tc['id'])
    bad = {k: v for k, v in items.items() if v['status'] != 'Tersedia'}
    ready_ids = {t['id'] for t in tcs if (t.get('status') or '').strip().lower() in ('ready', 'siap')}
    impacted = sorted({t for v in bad.values() for t in v['tcs'] if t in ready_ids})
    feat_dir = os.path.dirname(src); out = qa_paths.artifact(feat_dir, 'data_req')
    order = {'Kurang': 0, 'Di-skip': 1, 'Tersedia': 2}
    rows = [[k, v['kind'], v['status'], ', '.join(sorted(v['tcs'])[:6]) + (f' (+{len(v["tcs"]) - 6})' if len(v['tcs']) > 6 else ''), v['note']]
            for k, v in sorted(items.items(), key=lambda kv: (order[kv[1]['status']], kv[0]))]
    cnt = {s: sum(1 for v in items.values() if v['status'] == s) for s in order}
    md = [f'# Kebutuhan data — {os.path.basename(feat_dir)}', '',
          f'> Dibuat `scripts/qa_readiness.py tc` {datetime.now():%Y-%m-%d %H:%M} dari `{os.path.relpath(src, ROOT)}` (profil {alias}). Nilai .secrets tidak dibaca ke file ini; hanya nama key.', '',
          f'Sumber data uji: `{sets_p}` (overlay fitur menimpa project).', '',
          f'Ringkasan: **{len(items)} item** — Tersedia {cnt["Tersedia"]}, Kurang {cnt["Kurang"]}, Di-skip {cnt["Di-skip"]}. TC Ready terdampak: {len(impacted)}.', '',
          'Data "Kurang" dilengkapi dulu sebelum eksekusi. Data yang sengaja di-skip membuat TC terkait berlabel BLOCKED (`--mark-blocked`).', '',
          md_table(rows, ['Item', 'Jenis', 'Status', 'Dipakai TC', 'Catatan'])]
    if impacted:
        md += ['', '## TC Ready yang terdampak', '', *[f'- {t}: ' + ', '.join(k for k, v in bad.items() if t in v['tcs']) for t in impacted]]
    # template Excel (D-030) & strategi eksekusi (execution-plan.md §9) ikut diperiksa di tahap generate
    gates = []
    for label, cmd in (('Template test case (tc_template.py check)', ['tc_template.py', 'check']),
                       ('Strategi eksekusi (qa_exec_plan.py check)', ['qa_exec_plan.py', 'check', feat_dir]),
                       ('Kontrak eksekutor (qa_tc_selfcheck.py)', ['qa_tc_selfcheck.py', src]),
                       ('Mutu & cakupan sumber (qa_tc_quality.py)', ['qa_tc_quality.py', src])):
        r = subprocess.run([sys.executable, os.path.join(HERE, cmd[0])] + cmd[1:], capture_output=True, text=True)
        gates.append((label, r.returncode, (r.stdout + r.stderr).strip().splitlines()))
    md += ['', '## Template & strategi eksekusi', '']
    for label, rc, lines in gates:
        md += [f'- **{label}**: ' + ('OK' if rc == 0 else 'PERLU DIPERBAIKI')] + [f'  - {l}' for l in lines[-8:]]
    open(out, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    marked = 0
    if '--mark-blocked' in args and impacted:
        text = open(src, encoding='utf-8').read(); stamp = date.today().isoformat()
        for t in impacted:
            keys = ', '.join(k for k, v in bad.items() if t in v['tcs'])
            text, n = mark_blocked(text, t, f'data {keys} (readiness {stamp})')
            marked += n
        open(src, 'w', encoding='utf-8').write(text)
    print(f'{len(items)} item data: Tersedia {cnt["Tersedia"]}, Kurang {cnt["Kurang"]}, Di-skip {cnt["Di-skip"]} | TC Ready terdampak {len(impacted)}'
          f'{f" | {marked} TC diberi Blocked by" if marked else ""} | {os.path.relpath(out, ROOT)}')
    for label, rc, lines in gates:
        if rc:
            print(f'{label}: PERLU DIPERBAIKI — {lines[-1] if lines else ""}')
    sys.exit(1 if cnt['Kurang'] or any(rc for _, rc, _ in gates) else 0)


def node_has(mod, cwd):
    try:
        r = subprocess.run(['node', '-e', f"import('{mod}').then(()=>console.log('ok')).catch(()=>process.exit(1))"], cwd=cwd, capture_output=True, text=True, timeout=30)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def cmd_run(args):
    global FEATURE_DIR
    plan_p = os.path.abspath(args[0]); plan = json.load(open(plan_p, encoding='utf-8')); FEATURE_DIR = qa_paths.feature_dir_of(plan_p)
    alias, env, sec_file = profile(); rows = []

    def chk(item, ok, note='', level='Kurang'):
        rows.append([item, 'Tersedia' if ok else level, note])
    chk('Profil aktif (QA_ACTIVE_PROFILE)', bool(alias), alias or 'set di .env')
    chk(f'.secrets/{alias}.env', bool(sec_file and os.path.isfile(sec_file)))
    url_var = plan.get('url_var') or 'E2E_BASE_URL_STAGING'
    chk(f'URL target ({url_var})', filled(env.get(url_var)), '' if filled(env.get(url_var)) else 'belum ada / masih placeholder')
    role = str(plan.get('role') or '').upper()
    chk(f'Kredensial role {plan.get("role")}', role_ok(env, role), 'USER_/PASS_ per role (terisi, bukan placeholder)')
    chk('Nama reviewer (QA_REVIEWER_NAME)', bool(env.get('QA_REVIEWER_NAME')), 'nama di persetujuan & review', 'Peringatan')
    chk('Saluran persetujuan (QA_APPROVAL_CHANNEL)', (env.get('QA_APPROVAL_CHANNEL') or 'dialog') != 'none', 'dialog di komputer user')
    mx = env.get('QA_MUTATION_MAX') or 'full_external'; mode = plan.get('mode') or 'safe'
    chk(f'Batas mode (QA_MUTATION_MAX={mx}) ≥ mode plan ({mode})', MODES.index(mx) >= MODES.index(mode) if mx in MODES and mode in MODES else False)
    steps = [(c, s) for grp in ('setup', 'testcases', 'teardown') for c in plan.get(grp) or [] if isinstance(c, dict) for s in c.get('steps') or [] if isinstance(s, dict)]
    cats = [(s.get('mutation') or {}).get('category') for _, s in steps]
    if 'external' in cats:
        chk('Penerima data uji (.secrets)', filled(env.get('QA_TEST_RECIPIENT_ALLOWLIST')) or filled(env.get('QA_TEST_RECIPIENTS')), 'QA_TEST_RECIPIENT_ALLOWLIST / QA_TEST_RECIPIENTS')
    if 'financial' in cats:
        rows.append(['Aksi finansial di plan', 'Perlu keputusan user', 'dicentang terpisah di dialog persetujuan'])
    blob = json.dumps(plan, ensure_ascii=False)
    for k in sorted(set(SECREF_RX.findall(blob))):
        chk(f'Key dirujuk plan: {k}', filled(env.get(k)), 'nilai tidak dicetak; harus terisi non-placeholder')
    for _, s in steps:
        if s.get('action') == 'upload' and isinstance(s.get('value'), str):
            d = find_file(s['value']); chk(f'File upload {s["value"]}', bool(d), d or 'tidak ada di test-data/files fitur / fixtures')
    sys.path.insert(0, HERE)
    try:
        today = date.today()
        for spec in sorted(set(DATE_RX.findall(blob))):
            rows.append([f'Tanggal {{{{date:{spec}}}}}', 'Info', f'run hari ini -> {_resolve_date(spec, today)} (dihitung ulang saat run)'])
    except Exception as e:  # noqa: BLE001
        rows.append(['Rujukan tanggal', 'Kurang', str(e)])
    try:
        import yaml  # noqa: F401
        chk('PyYAML (python)', True)
    except ImportError:
        chk('PyYAML (python)', False, 'pip3 install pyyaml (harvest/hints memakai parser cadangan)', 'Peringatan')
    chk('node', bool(shutil.which('node')))
    mcp_dir = os.path.join(ROOT, 'mcp/browser-qa' if (plan.get('platform') or 'web') == 'web' else 'mcp/mobile-qa')
    chk('Modul MCP (@modelcontextprotocol/sdk)', node_has('@modelcontextprotocol/sdk/server/index.js', mcp_dir), 'npm install di folder MCP')
    if (plan.get('platform') or 'web') == 'web':
        chk('Playwright (MCP browser)', node_has('playwright', mcp_dir), 'npm install di mcp/browser-qa')
    mcp_cfg = os.path.join(ROOT, '.mcp.json')
    try: chk('.mcp.json mendaftarkan guard', 'browser-qa-guard' in open(mcp_cfg).read() or 'mobile-qa-guard' in open(mcp_cfg).read(), '.mcp.json')
    except OSError: chk('.mcp.json mendaftarkan guard', False, 'buat .mcp.json')
    sched = [f"{c.get('id')}/{s.get('id')}" for c, s in steps if (s.get('mutation') or {}).get('lifecycle') == 'scheduled' and not (s.get('mutation') or {}).get('keep')]
    if sched: chk(f'Teardown untuk {len(sched)} data terjadwal', bool(plan.get('teardown')), 'python3 scripts/qa_plan.py add-teardown <plan>')
    # target selector yang belum terbukti
    probe = []
    try:
        import qa_selectors as qs
        reg_p, reg = qs.load_reg(alias, 'web' if (plan.get('platform') or 'web') == 'web' else 'android')
        if reg.get('pages'):
            sets = qa_paths.load_sets(alias, FEATURE_DIR)[0]
            for c in plan.get('setup', []) + plan.get('testcases', []) + plan.get('teardown', []):
                cur = None
                for s in c.get('steps') or []:
                    t = s.get('target') or {}
                    if s.get('action') == 'navigate': cur = t.get('path') or cur; continue
                    if not t: continue
                    hit = qs.find_el(reg, sets, s.get('action'), t, cur)
                    conf = hit[2].get('confidence') if hit else 'baru'
                    if conf != 'verified': probe.append((f"{c['id']}/{s['id']}", conf, json.dumps(t, ensure_ascii=False)[:70]))
    except SystemExit:
        pass
    except Exception as e:  # noqa: BLE001
        rows.append(['Registry selector', 'Peringatan', str(e)[:80]])
    rows.append([f'Target belum terbukti guard (perlu probe)', 'Info' if not probe else 'Perlu probe', f'{len(probe)} langkah'])
    feat_dir = os.path.dirname(os.path.dirname(plan_p)) if os.path.basename(os.path.dirname(plan_p)) == 'plans' else os.path.dirname(plan_p)
    # satu laporan per plan (di samping plan) agar readiness plan lain tidak tertimpa (CS-33)
    out = (re.sub(r'\.json$', '', plan_p) + '.readiness.md') if os.path.basename(os.path.dirname(plan_p)) == 'plans' else qa_paths.artifact(feat_dir, 'readiness')
    kurang = [r for r in rows if r[1] == 'Kurang']
    md = [f'# Readiness eksekusi — {plan.get("feature")} ({plan.get("platform") or "web"}, role {plan.get("role")})', '',
          f'> Dibuat `scripts/qa_readiness.py run` {datetime.now():%Y-%m-%d %H:%M} untuk `{os.path.relpath(plan_p, ROOT)}` (profil {alias}). Hanya nama key .secrets yang dicek.', '',
          f'Status: **{"SIAP" if not kurang else f"BELUM SIAP — {len(kurang)} item kurang"}**.', '', md_table(rows, ['Item', 'Status', 'Catatan'])]
    if probe:
        md += ['', '## Target yang perlu probe sebelum approve', '', 'Cek dengan `qa_probe_targets` (buka modal di balik tombol "Buat…" memakai `qa_execute_action` mutationType `navigation` di safe mode), lalu `qa_selectors.py harvest-probe`.', '',
               md_table([[a, b, c] for a, b, c in probe[:80]], ['Langkah', 'Keyakinan', 'Target'])]
        if len(probe) > 80: md.append(f'\n… +{len(probe) - 80} langkah lagi.')
    open(out, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(f'{"SIAP" if not kurang else "BELUM SIAP"} | kurang {len(kurang)} | perlu probe {len(probe)} | {os.path.relpath(out, ROOT)}')
    sys.exit(1 if kurang else 0)


HARI = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']
BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']


def _resolve_date(spec, base):
    """Sama dengan audit.js resolveDate (pratinjau)."""
    from datetime import timedelta
    off, _, fmt = spec.partition('|'); fmt = (fmt or 'iso').strip().lower()
    m = re.match(r'^\s*([+-]?\d+)\s*([dwm])?\s*$', off)
    if not m: raise ValueError(f'rujukan tanggal tidak valid: {spec}')
    n, unit = int(m.group(1)), (m.group(2) or 'd').lower()
    if unit == 'd': d = base + timedelta(days=n)
    elif unit == 'w': d = base + timedelta(weeks=n)
    else:
        y, mo = divmod(base.month - 1 + n, 12); d = base.replace(year=base.year + y, month=mo + 1)
    if fmt == 'iso': return d.isoformat()
    if fmt == 'id-long': return f'{HARI[d.weekday()]}, {d.day} {BULAN[d.month - 1]} {d.year}'
    if fmt == 'dd/mm/yyyy': return d.strftime('%d/%m/%Y')
    if fmt == 'months-ahead': return str((d.year - base.year) * 12 + d.month - base.month)
    raise ValueError(f'format tanggal tidak dikenal: {fmt}')


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('tc', 'run'):
        print(__doc__); sys.exit(2)
    (cmd_tc if sys.argv[1] == 'tc' else cmd_run)(sys.argv[2:])


if __name__ == '__main__':
    main()
