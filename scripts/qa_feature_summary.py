#!/usr/bin/env python3
"""Ringkasan fitur gabungan semua run (1 run = 1 role) -> satu status per TC & satu verdict fitur.

  python3 scripts/qa_feature_summary.py <projects/<slug>/features/<fitur> | <fitur>> [--no-docx]

Aturan (keputusan user 27 Nov 2026):
  - Setiap run hanya satu role. TC yang menyebut beberapa role (skenario sama) harus lolos di SETIAP role (dan platform) itu.
  - Status gabungan per TC = hasil terburuk dari hasil TERBARU tiap pasangan role×platform yang diwajibkan TC.
    Urutan: FAILED > BLOCKED > PARTIAL > SKIP > PASSED (LOW CONFIDENCE) > PASSED.
  - Pasangan role×platform yang belum pernah dijalankan -> BLOCKED ("belum ada run role X").
  - TC belum siap (Status bukan Ready / Blocked by Q-PM) tanpa hasil -> BLOCKED dengan alasannya.
  - Hasil "NOT IN SCOPE" (TC role lain di sebuah run) diabaikan — itu hanya penanda.
Output: reports/feature_summary_<ts>.json + .md (+ .docx). Verdict dihitung modul tunggal scripts/lib/verdict.py;
laporan DRAFT kecuali semua run penyumbang sudah direview (qa_review).
"""
import json, os, re, subprocess, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from tc_parser import parse, roles_of, not_ready_reason  # noqa: E402
from verdict import compute_verdict, verdict_summary, norm_status  # noqa: E402


def _qp():
    import qa_paths  # noqa: E402  (scripts/lib di sys.path)
    return qa_paths

GEN = os.path.join(ROOT, 'agents', 'skills', 'browser-qa-execution', 'scripts', 'generate_docx_report.py')
RANK = {'FAILED': 6, 'BLOCKED': 5, 'PARTIAL': 4, 'SKIP': 3, 'PASSED_LOW': 2, 'PASSED': 1, 'UNKNOWN': 5}
EXEC_PLATFORMS = ('web', 'android')


def load(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        return default


def feature_dir(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg)
    alias = None
    sys.path.insert(0, os.path.join(HERE, 'lib')); import qa_paths  # noqa: E402
    envf = qa_paths.env_file()
    if os.path.exists(envf):
        for line in open(envf, encoding='utf-8'):
            if line.strip().startswith('QA_ACTIVE_PROFILE='):
                alias = line.split('=', 1)[1].strip().strip('"\'')
    alias = os.environ.get('QA_ACTIVE_PROFILE') or alias
    sys.path.insert(0, os.path.join(HERE, 'lib')); import qa_paths  # noqa: E402
    cand = os.path.join(qa_paths.features_dir(alias) or '', arg) if alias else ''
    if alias and os.path.isdir(cand):
        return cand
    sys.exit(f'Folder fitur tidak ditemukan: {arg}')


def platforms_of(tc):
    raw = (tc.get('platforms') or '').lower()
    if raw:
        out = set()
        for p in re.split(r'[,/;\s]+', raw):
            if p in ('web', 'browser'): out.add('web')
            elif p in ('android', 'mobile', 'mob'): out.add('android')
        return out
    pre = re.split(r'[-_]', tc['id'], maxsplit=1)[0].upper()
    if pre in ('MOB', 'MOBILE', 'AND', 'ANDROID'): return {'android'}
    if pre in ('API', 'DB', 'BE', 'SVC', 'JOB', 'CLI', 'IOS'): return set()
    return {'web'}


def run_results(fdir):
    idx = load(os.path.join(fdir, 'runs', 'index.json'), {}) or {}
    out = {}  # id -> list of results
    runs_used = []
    for r in idx.get('runs') or []:
        p = r.get('path')
        if not p:
            continue
        rd = load(os.path.join(_qp().data_path(p), 'report_data.json'))
        if not rd:
            continue
        if rd.get('restricted'):  # run "Dibatasi" = bukti alur, bukan hasil uji (D-047) -> tidak menimpa hasil nyata
            continue
        platform = 'android' if (r.get('type') == 'mobile' or 'android' in str(rd.get('environment', '')).lower()) else 'web'
        when = r.get('finished_at') or r.get('registered_at') or ''
        reviewed = str(rd.get('review_status', '')).upper().startswith('REVIEWED')
        runs_used.append({'run_id': r.get('run_id'), 'role': rd.get('run_role') or r.get('role'), 'platform': platform, 'when': when, 'reviewed': reviewed})
        for grp, items in (rd.get('roles') or {}).items():
            for it in items or []:
                st = norm_status(it.get('status'))
                if st == 'NOT_IN_SCOPE':
                    continue
                role = (rd.get('run_role') or it.get('role') or r.get('role') or re.sub(r'\s*\(.*\)$', '', grp)).lower()
                out.setdefault(it.get('id'), []).append({
                    'role': role, 'platform': platform, 'status': it.get('status'), 'norm': st, 'run_id': r.get('run_id'), 'when': when,
                    'failure_category': it.get('failure_category'), 'reviewed': reviewed, 'notes': str(it.get('notes') or '')[:200]})
    for k in out:
        out[k].sort(key=lambda x: str(x['when']), reverse=True)
    return out, runs_used


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    fdir = feature_dir(sys.argv[1]); feature = os.path.basename(fdir)
    tcf = _qp().artifact(fdir, 'testcases_md')
    tcs = parse(open(tcf, encoding='utf-8').read()) if os.path.exists(tcf) else []
    results, runs_used = run_results(fdir)
    rows, verdict_in, contributing = [], [], set()
    known = {t['id'] for t in tcs}
    for tc in tcs:
        plats = sorted(platforms_of(tc) & set(EXEC_PLATFORMS))
        roles = roles_of(tc.get('role')) or ['(tanpa role)']
        if not plats:
            rows.append({'id': tc['id'], 'title': tc.get('title', ''), 'priority': tc.get('priority', ''), 'status': 'NOT IN SCOPE',
                         'detail': [], 'notes': f"Platform {tc.get('platforms') or '-'} bukan UI web/android (eksekutor API/DB)."})
            continue
        detail, worst, wcat = [], None, None
        for role in roles:
            for pf in plats:
                hits = [x for x in results.get(tc['id'], []) if (x['role'] == role or role == '(tanpa role)') and x['platform'] == pf]
                if hits:
                    h = hits[0]; contributing.add(h['run_id'])
                    detail.append({'role': role, 'platform': pf, 'status': h['status'], 'run_id': h['run_id'], 'failure_category': h['failure_category'], 'reviewed': h['reviewed']})
                    norm = h['norm']
                else:
                    why = not_ready_reason(tc)
                    detail.append({'role': role, 'platform': pf, 'status': 'BLOCKED', 'run_id': None,
                                   'reason': f'tidak dijalankan: {why}' if why else f'belum ada run role {role} ({pf})'})
                    norm = 'BLOCKED'
                if worst is None or RANK.get(norm, 5) > RANK.get(worst, 5):
                    worst = norm; wcat = detail[-1].get('failure_category')
        label = {'PASSED': 'PASSED', 'PASSED_LOW': 'PASSED (LOW CONFIDENCE)', 'PARTIAL': 'PARTIAL TEST WITH REASON', 'SKIP': 'SKIP WITH REASON',
                 'FAILED': 'FAILED', 'BLOCKED': 'BLOCKED'}.get(worst, 'BLOCKED')
        notes = '; '.join(f"{d['role']}/{d['platform']}: {d['status']}" + (f" ({d.get('reason')})" if d.get('reason') else f" [{d['run_id']}]") for d in detail)
        rows.append({'id': tc['id'], 'title': tc.get('title', ''), 'priority': tc.get('priority', ''), 'status': label, 'failure_category': wcat if label == 'FAILED' else None,
                     'detail': detail, 'notes': notes})
        verdict_in.append({'id': tc['id'], 'priority': tc.get('priority', ''), 'status': label, 'failure_category': wcat if label == 'FAILED' else None})
    orphans = sorted(k for k in results if k not in known)
    reviewed = bool(contributing) and all(r['reviewed'] for r in runs_used if r['run_id'] in contributing)
    V = compute_verdict(verdict_in, reviewed=reviewed)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    rep_dir = os.path.join(fdir, 'reports'); os.makedirs(rep_dir, exist_ok=True)
    summary = {'feature': feature, 'generated_at': datetime.now().isoformat(timespec='seconds'), 'verdict': V, 'reviewed': reviewed,
               'runs': [r for r in runs_used if r['run_id'] in contributing], 'testcases': rows, 'results_without_tc': orphans}
    jpath = os.path.join(rep_dir, _qp().prefixed(fdir, f'feature_summary_{ts}.json'))
    json.dump(summary, open(jpath, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    md = [f'# Ringkasan fitur {feature} ({summary["generated_at"]})', '',
          f'**Verdict:** {"" if reviewed else "[DRAFT — belum semua run direview] "}{V["verdict"]} — {verdict_summary(V)}', '',
          'Run penyumbang: ' + (', '.join('{} ({}/{})'.format(r['run_id'], r['role'], r['platform']) for r in summary['runs']) or '-'), '',
          '| TC | Prioritas | Status gabungan | Per role/platform |', '| --- | --- | --- | --- |']
    for r in rows:
        md.append(f"| {r['id']} | {r['priority'] or '-'} | {r['status']} | {r['notes'] or '-'} |")
    if orphans:
        md += ['', f'Hasil run tanpa TC di 02-testcases.md (ID berubah/dihapus?): {", ".join(orphans)}']
    mpath = jpath.replace('.json', '.md'); open(mpath, 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print(f'Verdict fitur: {V["verdict"]}{"" if reviewed else " (DRAFT)"} — {verdict_summary(V)}')
    print(f'Ringkasan: {os.path.relpath(jpath, ROOT)} | {os.path.relpath(mpath, ROOT)}')
    if '--no-docx' not in sys.argv and os.path.exists(GEN):
        c = V.get('counts', {})
        data = {'feature_name': f'{feature} (gabungan semua run)', 'environment': 'Staging', 'base_url': '-', 'testcase_file': os.path.relpath(tcf, ROOT),
                'evidence_dir': os.path.relpath(os.path.join(fdir, 'runs'), ROOT), 'timestamp': summary['generated_at'], 'qa_lead': 'Ringkasan fitur (gabungan run per role)',
                'summary': {'total': len(rows), 'passed': c.get('passed', 0), 'passed_low': c.get('passed_low', 0), 'failed': c.get('failed_product', 0) + c.get('failed_other', 0),
                            'partial': c.get('partial', 0), 'blocked': c.get('blocked', 0), 'skipped': c.get('skip', 0), 'exploratory': 0},
                'release_recommendation': V['verdict'], 'verdict': V, 'review_status': 'REVIEWED' if reviewed else 'DRAFT',
                'recommendation_reason': verdict_summary(V), 'roles': {'gabungan per TC': [{'id': r['id'], 'title': r['title'], 'priority': r['priority'], 'action': '-', 'status': r['status'], 'notes': r['notes']} for r in rows]},
                'scope_statement': 'Gabungan hasil terbaru per TC per role/platform dari semua run fitur ini.', 'exploratory_scenarios': [], 'evidence_files': []}
        dj = jpath.replace('.json', '_report_data.json'); json.dump(data, open(dj, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        dx = jpath.replace('.json', '.docx')
        try:
            subprocess.run(['python3', GEN, dj, dx], check=True, capture_output=True)
            print(f'DOCX: {os.path.relpath(dx, ROOT)}')
        except Exception as e:  # noqa: BLE001
            print(f'DOCX belum dibuat ({e}); JSON/MD tersedia.')


if __name__ == '__main__':
    main()
