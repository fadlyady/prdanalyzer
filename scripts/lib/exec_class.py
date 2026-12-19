"""Kelas eksekusi default per TC (standards/execution-plan.md §2). Dipakai tc_template.py (kolom type) dan exec_plan.py (wave).

AI mengisi `Exec class` saat generate; fungsi ini hanya cadangan bila field kosong. `smoke` tidak pernah ditebak."""
import re

CLASSES = ('smoke', 'core', 'happy', 'negative', 'edge', 'integration', 'extended', 'exploratory')
WAVE = {'smoke': 'W0', 'core': 'W1', 'happy': 'W2', 'negative': 'W3', 'edge': 'W3', 'extended': 'W3', 'integration': 'W4', 'exploratory': 'W5'}
TYPES = ('POS', 'NEG', 'BVA', 'SEC', 'CON', 'EXP')
NONE = ('', '—', '-', '–', 'none', 'tidak ada')


def tc_type(tc):
    for part in str(tc.get('id', '')).upper().split('-'):
        if part in TYPES:
            return part
    t = str(tc.get('type', '')).lower()
    return {'negative': 'NEG', 'boundary': 'BVA', 'security': 'SEC', 'concurrency': 'CON', 'exploratory': 'EXP'}.get(t, 'POS' if t else None)


def priority(tc):
    m = re.match(r'\s*(P[1-4])', str(tc.get('priority', '')).upper())
    return m.group(1) if m else None


def integration_of(tc):
    """Sistem luar/efek samping: field Integrasi, atau langkah [MUTATION:external] (mengirim ke pihak luar)."""
    v = str(tc.get('integrasi', '')).strip()
    if v.lower() not in NONE:
        return v
    if any('[MUTATION:external' in str(s) for s in tc.get('steps', [])):
        return 'external'
    return None


def declared(tc):
    """(kelas, alasan) dari field Exec class, mis. 'core (alasan: fitur ini adalah integrasinya)'."""
    raw = str(tc.get('exec_class', '')).strip()
    if not raw:
        return None, None
    m = re.match(r'([a-zA-Z]+)\s*(?:\((?:alasan\s*:\s*)?(.*?)\))?\s*$', raw)
    cls = (m.group(1) if m else raw.split()[0]).lower()
    return (cls if cls in CLASSES else None), (m.group(2) if m else None)


def exec_class(tc, high_risk_acs=()):
    cls, _ = declared(tc)
    if cls:
        return cls
    tags = [x.strip().lower() for x in re.split(r'[,;]', str(tc.get('tags', '')))]
    if 'smoke' in tags:  # smoke dipilih manusia/AI lewat tag, tidak pernah ditebak
        return 'smoke'
    t, p = tc_type(tc), priority(tc)
    if t == 'EXP':
        return 'exploratory'
    if integration_of(tc):
        return 'integration'
    if t not in (None, 'POS') and p in ('P3', 'P4'):
        return 'extended'
    if t in ('NEG', 'SEC', 'CON'):
        return 'negative'
    if t == 'BVA':
        return 'edge'
    covers = set(re.findall(r'AC-[\w.-]+', str(tc.get('covers', ''))))
    if p == 'P1' or (covers & set(high_risk_acs)):
        return 'core'
    return 'happy'


def wave_of(tc, high_risk_acs=()):
    m = re.match(r'\s*(W[0-5])', str(tc.get('eksekusi', '')))
    return m.group(1) if m else WAVE[exec_class(tc, high_risk_acs)]
