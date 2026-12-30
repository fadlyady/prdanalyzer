#!/usr/bin/env python3
"""Parser test case Markdown bersama (kontrak agents/shared/standards/testcase.md), toleran format lama."""
import re

ID_RE = re.compile(r'^#{2,4}\s*([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*[-_]\d+[A-Za-z0-9_-]*)\s*[:\-–]\s*(.+?)\s*$')
FIELD_RE = re.compile(r'^\s*[-*]\s*\*\*([^*]+?)\*\*\s*:?\s*(.*)$')
ITEM_RE = re.compile(r'^\s*(?:\d+[.)]|[-*])\s+(.*)$')

KEYMAP = [
    (r'^(test steps|steps?|langkah)', 'steps'), (r'^(expected|ekspektasi|hasil yang diharapkan)', 'expected'),
    (r'^(precondition|prasyarat|pre-?kondisi)', 'precondition'), (r'^(role|actor|aktor)', 'role'),
    (r'^platform', 'platforms'), (r'^layers?', 'layers'), (r'^covers?', 'covers'), (r'^blocked', 'blocked_by'),
    (r'^test data|^data uji', 'test_data'), (r'^capture', 'capture'), (r'^db ?check', 'db_check'),
    (r'^tags', 'tags'), (r'^user story', 'user_story'), (r'^(deskripsi|description)', 'description'),
    (r'^(priority|prioritas)', 'priority'), (r'^(type|tipe)', 'type'), (r'^status', 'status'), (r'^deep ?link', 'deeplink'),
    (r'^(depends|bergantung)', 'depends_on'),
    # strategi eksekusi (standards/execution-plan.md)
    (r'^exec\s*class', 'exec_class'), (r'^integrasi', 'integrasi'), (r'^mode$', 'mode'), (r'^setup\s*group', 'setup_group'),
    (r'^resources?$|^sumber\s*daya', 'resources'), (r'^window$|^jendela', 'window'), (r'^eksekusi$', 'eksekusi'),
    (r'^chain$|^rantai(\s*state)?$', 'chain'),
    (r'^automation$|^otomasi$', 'automation'),
    # pertanyaan terbuka yang TIDAK menahan TC: expected sementara dikonfirmasi saat run (D-054, learning L2)
    (r'^konfirmasi$|^menunggu\s*konfirmasi$', 'konfirmasi'), (r'^catatan$|^notes?$', 'catatan'),
]

CHAIN_RX = re.compile(r'^\s*([\w.-]+)\s*(?:·|#|-|\s)\s*(\d+)\s*$')


def chain_of(tc):
    """'A500K · 1' -> ('A500K', 1); kosong/'—' -> None (D-049 rantai state)."""
    m = CHAIN_RX.match(str(tc.get('chain') or ''))
    return (m.group(1), int(m.group(2))) if m else None


ID_ANY = re.compile(r'[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*[-_]\d+[A-Za-z0-9]*')


def roles_of(role_field):
    """'{{role:owner}}, {{role:agent}}' / 'owner, agent' -> ['owner', 'agent'] (satu TC boleh >1 role: diuji per run role)."""
    raw = str(role_field or '').strip()
    if not raw:
        return []
    tagged = re.findall(r'\{\{\s*role\s*:\s*([^}]+?)\s*\}\}', raw, re.I)
    items = tagged or re.split(r'\s*(?:,|;|/|\bdan\b|\band\b)\s*', raw, flags=re.I)
    out = []
    for r in items:
        r = r.strip().lower()
        if r and r not in out:
            out.append(r)
    return out


def depends_of(tc):
    return ID_ANY.findall(tc.get('depends_on') or '')


def not_ready_reason(tc, platform=None):
    """Kriteria masuk eksekusi (standar): Status Ready & tidak menunggu Q-PM. None = siap.
    platform: 'web'/'android'/None. "Q-20 (binding android saja)" hanya menahan run platform itu (None = dianggap web)."""
    st = (tc.get('status') or '').strip().lower()
    if st and st not in ('ready', 'siap'):
        return f'Status TC "{tc.get("status")}" (belum Ready)'
    b = (tc.get('blocked_by') or '').strip()
    if b and b not in ('—', '-', '–', 'none', 'tidak ada'):
        # "Q-29 (binding layer DB/LOG saja)" = hanya layer non-UI yang tertahan -> UI tetap boleh dijalankan
        if re.search(r'\blayer\b', b, re.I) and not re.search(r'\bUI\b', b):
            return None
        # "Q-20 (binding android saja)" = hanya run platform tsb yang tertahan (keputusan user 2026-12-08)
        mp = re.search(r'\bbinding\s+(android|ios|mobile)\s+saja\b', b, re.I)
        if mp and (platform or 'web').lower() not in (mp.group(1).lower(), 'mobile' if mp.group(1).lower() in ('android', 'ios') else ''):
            return None
        return f'Blocked by: {b}'
    return None

def _key(name):
    n = name.strip().lower()
    if n.startswith('x '):  # kolom tambahan dari template (from: ai)
        return 'x_' + re.sub(r'[^a-z0-9]+', '_', n[2:]).strip('_')
    for rx, k in KEYMAP:
        if re.match(rx, n):
            return k
    return None

def _inline(line, tc):
    # "- **Priority**: P1 | **Type**: Functional | **Status**: Ready" (juga format lama Tipe/Prioritas)
    for part in re.findall(r'\*\*([^*]+?)\*\*\s*:\s*([^|]+)', line):
        k = _key(part[0])
        if k:
            tc[k] = part[1].strip().strip('`')

def parse(text):
    tcs, cur, field = [], None, None
    for raw in text.splitlines():
        m = ID_RE.match(raw)
        if m:
            cur = {'id': m.group(1), 'title': re.sub(r'\s*`\[[^\]]*\]`', '', m.group(2)).strip(), 'steps': [], 'expected': [], 'precondition': []}
            tcs.append(cur); field = None; continue
        if cur is None:
            continue
        if raw.startswith('#'):
            cur, field = None, None; continue
        fm = FIELD_RE.match(raw)
        if fm and not raw.startswith('    '):
            k = _key(fm.group(1)); val = fm.group(2).strip()
            if '|' in raw and raw.count('**') >= 4:
                _inline(raw, cur); field = None; continue
            if k in ('steps', 'expected', 'precondition'):
                field = k
                if val:
                    cur[k].append(val)
            elif k:
                cur[k] = val.strip('`'); field = None
            else:
                field = None
            continue
        im = ITEM_RE.match(raw)
        if field and im:
            cur[field].append(im.group(1).strip())
    return tcs

def priority_word(p):
    p = (p or '').upper()
    return {'P1': 'Critical', 'P2': 'High', 'P3': 'Normal', 'P4': 'Low'}.get(p[:2], p.title() if p else '')
