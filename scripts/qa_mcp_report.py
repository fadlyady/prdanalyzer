#!/usr/bin/env python3
"""Laporan dari run MCP browser-qa-guard (evidence standar §4) -> report_data.json + DOCX.

  python3 scripts/qa_mcp_report.py <folder-run>

Sumber: run_results.json (qa_record_result), run_meta.json, plan_snapshot.json + plan_conformance.json (kunci plan),
mutation_ledger.jsonl (mutasi/persetujuan), network_signals.json, charters.json (opsional, hasil charter nyata).
Verdict dihitung modul tunggal scripts/lib/verdict.py. Ada PLAN_VIOLATION / mutasi tanpa persetujuan / rantai hash log
rusak (actions.jsonl, mutation_ledger.jsonl) -> run INVALID: verdict tidak boleh GO/CONDITIONAL GO sebelum direview
(menjadi INSUFFICIENT DATA dengan alasan). Audit: approval.json, data_inventory.json (data dibuat/diubah/dihapus/terkirim + teardown).
"""
import hashlib, json, os, re, subprocess, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'lib'))
from verdict import compute_verdict, verdict_summary  # noqa: E402

sys.path.insert(0, os.path.join(HERE, 'lib')); import qa_paths  # noqa: E402
GEN = os.path.join(ROOT, 'agents', 'skills', 'browser-qa-execution', 'scripts', 'generate_docx_report.py')


def load(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        return default


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def verify_chain(path):
    """Rantai hash log .jsonl (sama dengan mcp/browser-qa/src/audit.js). File lama tanpa hash = 'unchained'."""
    if not os.path.exists(path):
        return {'ok': True, 'entries': 0, 'missing': True}
    lines = [l for l in open(path, encoding='utf-8').read().split('\n') if l.strip()]
    prev, chained = 'GENESIS', 0
    for i, line in enumerate(lines, 1):
        try:
            o = json.loads(line)
        except Exception:  # noqa: BLE001
            return {'ok': False, 'entries': len(lines), 'broken_at': i, 'reason': 'baris bukan JSON'}
        if 'h' not in o:
            if chained: return {'ok': False, 'entries': len(lines), 'broken_at': i, 'reason': 'entri tanpa hash di tengah rantai'}
            continue
        h = o.pop('h')
        if o.get('prev') != prev: return {'ok': False, 'entries': len(lines), 'broken_at': i, 'reason': 'prev tidak cocok (entri dihapus/disisipkan)'}
        if hashlib.sha256(canon(o).encode('utf-8', 'surrogatepass')).hexdigest() != h:
            return {'ok': False, 'entries': len(lines), 'broken_at': i, 'reason': 'hash tidak cocok (entri diubah)'}
        prev, chained = h, chained + 1
    return {'ok': True, 'entries': len(lines), 'chained': chained, 'unchained': chained == 0 and len(lines) > 0}


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    run = os.path.abspath(sys.argv[1])
    res = (load(os.path.join(run, 'run_results.json'), {}) or {}).get('testcases', [])
    meta = load(os.path.join(run, 'run_meta.json'), {}) or {}
    plan = load(os.path.join(run, 'plan_snapshot.json'))
    conf = load(os.path.join(run, 'plan_conformance.json'))
    net = load(os.path.join(run, 'network_signals.json'), {}) or {}
    ledger = []
    lp = os.path.join(run, 'mutation_ledger.jsonl')
    if os.path.exists(lp):
        for line in open(lp, encoding='utf-8'):
            try: ledger.append(json.loads(line))
            except Exception: pass  # noqa: E701
    # TC plan yang tidak tercatat hasilnya -> BLOCKED (tidak hilang dari laporan).
    # Run sebagian (runner batch --only): TC di luar subset TIDAK diisi, agar hasil run lain tidak tertimpa.
    runner = load(os.path.join(run, 'runner_results.json'), {}) or {}
    only = set(runner.get('only') or [])
    if plan:
        have = {r['id'] for r in res}
        if not only:
            for b in plan.get('blocked') or []:
                if b['id'] not in have:
                    res.append({'id': b['id'], 'title': b.get('title', ''), 'priority': b.get('priority'), 'status': 'BLOCKED', 'failure_category': 'data', 'notes': f"Tidak dijalankan: {b.get('reason', '')}"}); have.add(b['id'])
            for n in plan.get('not_in_scope') or []:
                if n['id'] not in have:
                    res.append({'id': n['id'], 'title': n.get('title', ''), 'priority': None, 'status': 'NOT IN SCOPE', 'notes': f"Run role {plan.get('role')}: {n.get('reason', '')}"}); have.add(n['id'])
        for c in plan.get('testcases') or []:
            if only and c['id'] not in only:
                continue
            if c['id'] not in have:
                res.append({'id': c['id'], 'title': c.get('title', ''), 'priority': c.get('priority'), 'status': 'BLOCKED', 'failure_category': 'script',
                            'notes': 'Ada di plan yang disetujui tetapi hasilnya tidak dicatat (qa_record_result) — dianggap BLOCKED.'})
    executed = [e for e in ledger if e.get('status') == 'EXECUTED']
    approved = [e for e in ledger if e.get('status') == 'APPROVED']
    unapproved = [e for e in executed if not e.get('approved') and e.get('mode') in ('ask',)]
    violations = (conf or {}).get('violations', []) + [e for e in ledger if e.get('status') in ('NAV_CLAIM_VIOLATION', 'DOMAIN_VIOLATION')]
    chains = {'actions': verify_chain(os.path.join(run, 'actions.jsonl')), 'mutation_ledger': verify_chain(lp)}
    broken = [k for k, c in chains.items() if not c.get('ok')]
    invalid = bool(violations) or bool(unapproved) or bool(broken)
    approval = load(os.path.join(run, 'approval.json'), {}) or {}
    inv = load(os.path.join(run, 'data_inventory.json'), {}) or {}
    pending_teardown = [x for x in inv.get('items', []) if x.get('lifecycle') == 'scheduled' and x.get('teardown') not in ('nonaktif', 'dihapus', 'keep')]
    warnings = [e for e in ledger if e.get('status') == 'WARNING']
    restricted = bool(meta.get('restricted'))
    v = compute_verdict(res, None, reviewed=os.path.isfile(os.path.join(run, 'review.json')), restricted=restricted)
    rec, reason = v['verdict'], verdict_summary(v)
    if invalid and rec in ('GO', 'CONDITIONAL GO'):
        rec = 'INSUFFICIENT DATA'
        reason = (f'RUN INVALID ({len(violations)} pelanggaran plan/guard, {len(unapproved)} mutasi tanpa persetujuan'
                  f'{", log audit rusak: " + ", ".join(broken) if broken else ""}) — verdict ditahan sampai direview. ') + reason
    roles = {}
    for r in res:
        roles.setdefault((r.get('role') or 'default').lower(), []).append({'id': r['id'], 'title': r.get('title', ''), 'action': (r.get('layers') and json.dumps(r['layers'], ensure_ascii=False)) or '-',
                                                                         'status': r['status'], 'notes': r.get('notes') or '-', 'priority': r.get('priority'), 'failure_category': r.get('failure_category')})
    counts = v['counts']
    charters = load(os.path.join(run, 'charters.json'), []) or []
    data = {
        'feature_name': meta.get('feature') or os.path.basename(run), 'environment': meta.get('environment', 'staging'), 'base_url': '-',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'testcase_file': (plan or {}).get('source', {}).get('testcases', '-'),
        'evidence_dir': os.path.relpath(run, ROOT), 'qa_lead': 'Senior QA Engineer (browser-qa-guard MCP)',
        'summary': {'total': counts['total'], 'passed': counts['passed'] + counts['passed_low'], 'failed': counts['failed_product'] + counts['failed_other'],
                    'partial': counts['partial'], 'skipped': counts['skip'], 'blocked': counts['blocked'],
                    'exploratory': sum(1 for c in charters if str(c.get('verdict', '')).upper() not in ('', 'TIDAK DIJALANKAN'))},
        'release_recommendation': rec, 'verdict': v, 'review_status': 'REVIEWED' if os.path.isfile(os.path.join(run, 'review.json')) else 'DRAFT',
        'recommendation_reason': reason, 'roles': roles, 'exploratory_scenarios': charters,
        'run_role': ((plan or {}).get('plan') or plan or {}).get('role') or (next(iter(roles)) if len(roles) == 1 else None), 'run_tag': meta.get('data_tag'),
        'evidence_files': [{'filename': f, 'scenario': f.split('_')[0], 'timestamp': '-'} for f in sorted(os.listdir(run)) if f.endswith('.png')],
        'scope_statement': f"Scope run: layer UI web untuk {counts['total'] - counts['skip'] - counts['not_in_scope']} dari {counts['total']} TC, environment {meta.get('environment', 'staging')}. Layer API/DB: NOT IN SCOPE kecuali dicatat di kolom layer.",
        'run_validity': 'INVALID' if invalid else 'VALID',
        'restricted': restricted,
        'plan_conformance': conf and {'plan': conf.get('plan'), 'sha': (conf.get('plan_sha256') or '')[:12], 'approved_by': conf.get('approved_by'), 'mode': conf.get('mode'),
                                      'granularity': conf.get('granularity'), 'violations': [x.get('reason') for x in conf.get('violations', [])][:20], 'cases': conf.get('cases')},
        'mutation': {'executed': len(executed), 'approved': len(approved), 'blocked': sum(1 for e in ledger if e.get('status') == 'BLOCKED'),
                     'approvals': [{k: e.get(k) for k in ('tcId', 'step', 'category', 'decision', 'channel', 't')} for e in approved][:40],
                     'unapproved_in_ask': len(unapproved)},
        'network_guard': net.get('summary'),
        'audit': {'chains': chains, 'broken': broken,
                  'approval': {k: approval.get(k) for k in ('approved_by', 'approved_at', 'expires_at', 'channel', 'alias', 'restricted', 'allow_financial', 'allow_external', 'effective_mode', 'data_tag')} if approval else None,
                  'plan_warnings': [{k: e.get(k) for k in ('tcId', 'step', 'code', 'reason')} for e in warnings][:40],
                  'mutation_requests': sum(len(e.get('requests') or []) for e in executed)},
        'data_inventory': {'items': inv.get('items', []), 'summary': inv.get('summary'), 'scheduled_pending_teardown': [x.get('key') for x in pending_teardown]},
    }
    out_json = os.path.join(run, 'report_data.json')
    json.dump(data, open(out_json, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    parent = os.path.dirname(run)
    rep_dir = os.path.join(os.path.dirname(parent), 'reports') if os.path.basename(parent) == 'runs' else run
    os.makedirs(rep_dir, exist_ok=True)
    rname = 'Report_' + re.sub(r'^run_', '', os.path.basename(run)) + '.docx'
    out = os.path.join(rep_dir, qa_paths.prefixed(os.path.dirname(rep_dir), rname) if os.path.basename(parent) == 'runs' else rname)
    subprocess.run([sys.executable, GEN, out_json, out], check=True, stdout=subprocess.DEVNULL)
    print(f"{rec} | run {'INVALID' if invalid else 'VALID'} | {counts['total']} TC | log audit {'RUSAK: ' + ', '.join(broken) if broken else 'utuh'}"
          f" | data {len(inv.get('items', []))} (teardown tertunda {len(pending_teardown)}) | laporan: {os.path.relpath(out, ROOT)}")


if __name__ == '__main__':
    main()
