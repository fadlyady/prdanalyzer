#!/usr/bin/env python3
"""Selftest qa_analysis_check.py: gate sesuai kedalaman (standards/analysis.md §5). Data sintetis di folder sementara."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)

GOOD = """# Analisa fitur X
> Versi: 1.0 | Sumber: prd.md | Alias: APP_Z | Kedalaman: Standard | Penulis: QA | Tanggal: 2026-12-16

## 4. Risk register
| Risk ID | Failure → Chain → Impact | Impact | Likelihood | Risk Level | Weight | Pillar | Mitigation | Covered by (AC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| X-RSK-001 | Saldo terpotong ganda → komplain → kerugian | High | High | Critical | 4 | Financial | BVA | AC-01 |
| X-RSK-002 | Pesan error salah → tiket CS naik | Medium | Medium | Medium | 2 | Support | review | AC-02 |

## 10. Acceptance criteria
| AC-ID | Aktor/Role | Precondition | Pemicu | Expected per layer | Sumber | Risiko | Prioritas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AC-01 | role:buyer | saldo cukup | bayar | [UI] sukses; [DB] order lunas | [PRD §4.2] | X-RSK-001 | P1 |
| AC-02 | role:buyer | saldo kurang | bayar | [UI] pesan "Saldo tidak cukup" | [PRD §4.3] | X-RSK-002 | P3 |
| AC-03 | role:buyer | — | batas nominal | `[PENDING Q-01]` | — | X-RSK-002 | P3 |

## 12. Checklist 14 dimensi & gate
| Dimensi | Status |
| --- | --- |
| Scope | §1 | Aktor & otorisasi | §3 | Aturan bisnis | §5 | State & invariant | §5 | Data | §5 | Integrasi & kontrak | §6 |
| Error & fallback | §6 | Concurrency | §6 | Platform | §2 | Non-fungsional | §6 | Risiko | §4 | Regresi | §8 |
| Observability | §11 | Kebutuhan data uji | §11 |
"""
Q = """| Q-ID | Pemilik | Dimensi | AC/Section | Pertanyaan | Dampak | AC terblokir | Status | Jawaban | Tanggal |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q-01 | PM/BE | Data | AC-03 | Batas nominal? | BVA tidak bisa | AC-03 | Open | | |
"""
TMP = tempfile.mkdtemp(prefix='qa-ana-')
try:
    fd = os.path.join(TMP, 'projects', 'zp', 'features', 'fx'); os.makedirs(fd)
    def setup(analysis, questions=Q, depth='Standard'):
        open(os.path.join(fd, '01-analysis.md'), 'w').write(analysis)
        open(os.path.join(fd, '01-questions.md'), 'w').write(questions)
        open(os.path.join(fd, '00-scope.md'), 'w').write(f'| Field | Nilai |\n| --- | --- |\n| Kedalaman | {depth} |\n')
    run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'qa_analysis_check.py'), fd, *a],
                                    capture_output=True, text=True, env={**os.environ, 'QA_DATA_ROOT': TMP})
    setup(GOOD); r = run(); ok(r.returncode == 0 and 'SIAP ke M2' in r.stdout, 'analisa lengkap: SIAP ke M2')
    ok('[standard]' in r.stdout, 'kedalaman dibaca dari 00-scope.md')
    setup(GOOD.replace('> Versi: 1.0', '> Catatan')); r = run(); ok(r.returncode == 1 and 'Header versi' in r.stdout, 'tanpa header versi = error')
    setup(GOOD.replace('| [PRD §4.3] |', '| — |')); r = run(); ok('AC-02: tanpa label sumber' in r.stdout, 'AC tanpa label sumber = error')
    setup(GOOD.replace('[UI] sukses; [DB] order lunas', 'sukses')); r = run(); ok('AC-01 (P1): expected tanpa layer' in r.stdout, 'AC P1 tanpa layer teramati = error')
    ok('AC-03' not in r.stdout.split('AC-01')[0], 'AC PENDING tidak dianggap tanpa layer')
    setup(GOOD.replace('| Financial | BVA | AC-01 |', '| Financial | BVA | — |')); r = run()
    ok('X-RSK-001 (critical): tidak terhubung ke AC' in r.stdout, 'Standard: risiko Critical tanpa AC = error')
    setup(GOOD.replace('| Financial | BVA | AC-01 |', '| Financial | BVA | — |'), depth='Lite'); r = run()
    ok(r.returncode == 0, 'Lite: risiko tanpa AC tidak memblokir')
    setup(GOOD.replace('| High | High | Critical |', '| High | Low | Critical |')); r = run(); ok(r.returncode == 0, 'level lebih tinggi dari matriks diterima')
    setup(GOOD.replace('| Medium | Medium | Medium | 2 |', '| Medium | High | Low | 1 |')); r = run(); ok('tidak sesuai matriks D5' in r.stdout, 'level di bawah matriks D5 = peringatan')
    setup(GOOD, questions=Q.replace('| Q-01 |', '| Q-09 |')); r = run(); ok('PENDING tanpa entri' in r.stdout and r.returncode == 1, 'PENDING Q tanpa entri di 01-questions = error')
    setup(GOOD, questions=Q.replace('| Pemilik ', '| Kolom ')); r = run(); ok('kolom Pemilik' in r.stdout, 'pertanyaan tanpa kolom Pemilik = peringatan')
    setup(GOOD.split('## 12.')[0]); r = run(); ok('Checklist 14 dimensi tidak ditemukan' in r.stdout and r.returncode == 1, 'Standard: tanpa checklist = error')
    setup(GOOD.split('## 12.')[0], depth='Lite'); r = run(); ok(r.returncode == 0, 'Lite: tanpa checklist hanya peringatan')
    setup(GOOD.replace('Saldo terpotong ganda → komplain → kerugian', 'Saldo terpotong ganda'), depth='Full'); r = run()
    ok('rantai konsekuensi' in r.stdout, 'Full: risiko tanpa rantai konsekuensi diberi peringatan')
    setup(GOOD.replace('| [PRD §4.3] |', '| `[DEV Q-02]` |')); r = run(); ok('AC-02: tanpa label sumber' not in r.stdout, 'label [DEV Q-xx] dikenali')
    r = run('--depth', 'full', '--json'); ok('"depth": "full"' in r.stdout, '--depth menimpa scope; --json')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
