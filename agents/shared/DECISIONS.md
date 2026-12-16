# Log Keputusan Workflow (berstatus)

Satu tempat untuk semua keputusan yang mengubah aturan workflow. Aturan: **setiap perubahan aturan = satu entri di sini + perubahan di satu tempat** (standar, template, atau kode). Skill merujuk standar, bukan menyalin keputusan.

Status: `proposed` (diusulkan) · `accepted` (disetujui, belum dikerjakan) · `partial` (sebagian dikerjakan) · `implemented` (sudah ada di repo, lokasi disebut) · `superseded` (diganti entri lain).
Entri tanpa nama aplikasi/data (repo agnostik). Keputusan khusus satu aplikasi dicatat di `projects/<slug>/` (lokal).

| ID | Tanggal | Keputusan | Lokasi implementasi | Status | Pengganti |
| --- | --- | --- | --- | --- | --- |
| D-001 | 2026-11-23 | Matriks risiko D5 (Impact × Likelihood), bobot 4/3/2/1, prioritas Critical→P1 … Low→P4 | `standards/analysis.md` §4 | implemented | |
| D-002 | 2026-11-23 | Ekspor Excel 15 kolom lama + 6 kolom baru (D6) | `scripts/tc_export_xlsx.py`, `standards/testcase.md` §4 | superseded | D-030 |
| D-003 | 2026-11-23 | Reviewer & pemutus verdict = user yang menjalankan workflow (D7); tanpa review laporan berlabel DRAFT | `FOUNDATION.md` §4, `scripts/qa_review.py` | implemented | |
| D-004 | 2026-11-23 | Modul API (M4c) sebagai rancangan; layer [API] NOT IN SCOPE sampai ada (D8) | `standards/api-module-design.md` | accepted | |
| D-005 | 2026-11-23 | Verdict hanya dari modul tunggal `verdict.cjs`/`verdict.py`; charter tidak pernah PASS default | `scripts/lib/verdict.*`, `standards/status-verdict-evidence.md` | implemented | |
| D-006 | 2026-10-19 | Role batching: login sekali per batch role, reset cookie saat ganti role | (skill browser lama) | superseded | D-008 |
| D-007 | 2026-11-19 | Langkah persiapan (`setup: true`) LOW tidak menurunkan status bila dibuktikan asersi HIGH sesudahnya | `mobile-qa-execution` §4 | implemented | |
| D-008 | 2026-11-26 | Sesi browser terisolasi per akun per run; **1 run = 1 role**; TC tidak dijalankan = BLOCKED (bukan FAILED) | `mcp/browser-qa`, `standards/status-verdict-evidence.md` §1 | implemented | |
| D-009 | 2026-11-27 | Plan per run dari TC, disetujui user di awal lewat dialog OS = izin mutasi; TC lintas role dipecah A/B (`Depends on`) | `scripts/qa_plan.py`, `scripts/qa_plan_approve.mjs`, `standards/testcase.md` §5 | implemented | |
| D-010 | 2026-12-01 | Plan sebagai kontrak: nilai dikunci, record disebut plan, satu persetujuan per run per app, audit berantai | `mcp/browser-qa/src/plan-lock.js`, `policy.js`, `audit.js` | implemented | |
| D-011 | 2026-12-01 | Model dua fase: eksplorasi MCP hanya untuk target belum terbukti; eksekusi = runner batch tanpa AI; triase `triage.md` | `mcp/*/runner/run_plan.mjs`, `scripts/qa_plan.py ready`, `scripts/lib/triage.cjs` | implemented | |
| D-012 | 2026-12-01 | Kebutuhan data dilengkapi di tahap TC (`qa_readiness tc` → `01-data-requirements.md`; skip → `Blocked by: data`) | `scripts/qa_readiness.py`, `generate-testcase` | implemented | |
| D-013 | 2026-12-01 | Struktur folder: `agents/`, `mcp/`, `runner-skill/`, `projects/<slug>/`; peta lokasi tunggal `qa-paths.json` | `scripts/lib/qa-paths.json` | implemented | |
| D-014 | 2026-11-27 | Retro #1: analisa mencatat kebutuhan data/lingkungan tanpa bertanya + pilar risiko efek samping eksekusi | `prd-analyzer-business` (CS-20/21) | accepted | |
| D-015 | 2026-11-27 | Retro #2: pertanyaan dipisah per pemilik (PM/BE vs DEV) | `standards/analysis.md` (CS-21) | accepted | |
| D-016 | 2026-11-27 | Retro #3: kontrak eksekutor per platform di standar, dibaca `generate-testcase` | `standards/executor-contract.md` (CS-24) | accepted | |
| D-017 | 2026-11-27 | Retro #4–#5: satu jeda di generate TC (adversarial + kebijakan eksekusi) + self-check eksekutor | `generate-testcase` (CS-15, CS-25) | accepted | |
| D-018 | 2026-11-27 | Retro #6: laporan kesiapan `02-readiness.md` | `scripts/qa_readiness.py run` | implemented | |
| D-019 | 2026-11-27 | Retro #7–#8: pemeriksa lingkungan `qa_env_check.py` + cek kapabilitas di intake | `scripts/qa_env_check.py` (CS-24) | accepted | |
| D-020 | 2026-11-27 | Retro #9: kebijakan eksekusi & data yang sudah diputuskan jadi default project | `projects/<slug>/resources.yaml`, `data/sets.yaml` (CS-14) | partial | |
| D-021 | 2026-11-27 | Retro #11: sinkronisasi artefak (Excel, readiness, ringkasan) dengan satu perintah | (CS-12/CS-13) | accepted | |
| D-022 | 2026-12-04 | Agent: M0–M3 di sesi utama; sub-agent hanya executor & review-reporter; penegakan lewat hook + deny `.secrets` | `CLAUDE.md`, `.claude/settings.json` (CS-05), sub-agent (CS-55) | partial | |
| D-023 | 2026-12-16 | Workflow dipisah: Tool A Analisa & Desain → artefak berskema → Tool B Automation & Laporan | `standards/artifacts.md` (CS-10) | accepted | |
| D-024 | 2026-12-16 | K1: `project_id`/`suite_id`/`unique_id` diisi seperti exporter sebelumnya; disesuaikan manual saat upload | `templates/testcase/*/template.map.yaml` (CS-12) | accepted | |
| D-025 | 2026-12-16 | K2: label sumber tetap format standar (`[PRD §x]`, `[ASUMSI]`, …) | `standards/analysis.md` §1 | implemented | |
| D-026 | 2026-12-16 | K3: domain `type` = Functional · Edge Case · Happy Path · Critical Path (dipetakan dari Exec class) | template map (CS-12) | accepted | |
| D-027 | 2026-12-16 | K4 & K7: kolom `steps` dan `automation_spec` dikosongkan | template map (CS-12) | accepted | |
| D-028 | 2026-12-16 | K5: strategi eksekusi di file terpisah; nama artefak `<slug>_<fitur>_<artefak>` | `qa-paths.json`, `qa_paths.artifact()` (CS-11) | accepted | |
| D-029 | 2026-12-16 | K6: klien sekarang Claude, harus bisa pindah ke Antigravity → adapter dari satu sumber | `scripts/qa_client_setup.py` (CS-05) | partial | |
| D-030 | 2026-12-16 | Format Excel TC = template di repo + mapping; tidak ada format hardcode; `--legacy15` dihapus | `agents/shared/templates/testcase/`, `scripts/tc_template.py` (CS-12) | accepted | |
| D-031 | 2026-12-16 | K8: wave W0–W5; gate W0 berhenti bila ada smoke FAILED product/environment; smoke ±10% suite (peringatan) | `standards/execution-plan.md`, `scripts/qa_exec_plan.py`, `scripts/lib/wave_gate.cjs`, runner web & mobile (CS-10/13/31) | implemented | |
| D-032 | 2026-12-16 | K10: layer yang dijalankan dipilih user per run; layer lain NOT IN SCOPE; layer dipilih yang tidak diverifikasi runner UI = PARTIAL | `standards/execution-plan.md`, `scripts/qa_plan.py` (`--layers`), `scripts/lib/wave_gate.cjs` (CS-31) | implemented | |
| D-033 | 2026-12-16 | K11: skenario integrasi eksternal & manipulasi data berdampak dijalankan setelah skenario utama (W4), prioritas tetap | `standards/execution-plan.md`, `scripts/lib/exec_plan.py` (CS-13) | implemented | |
| D-034 | 2026-12-16 | Est dihitung skrip (rumus + kalibrasi dari durasi aktual), bukan tebakan AI | `scripts/lib/exec_plan.py` (CS-13) | implemented | |
| D-035 | 2026-12-16 | Selftest tidak boleh menulis ke repo (`QA_DATA_ROOT` sementara; `qa:selftest` gagal bila repo berubah) | `scripts/selftest_all.sh`, `qa_paths.DATA_ROOT` | implemented | |
| D-036 | 2026-12-16 | Guard: nilai rahasia pendek/numerik dicocokkan token utuh; istilah UI generik tidak diperingatkan | `scripts/qa_guard_scan.py`, `scripts/lib/guard_generic_terms.txt` | implemented | |
| D-037 | 2026-12-16 | Gerbang rilis lama "≥95% pass, 0 blocker" di `convert-document` tidak berlaku; verdict hanya dari D-005 | `agents/skills/convert-with-calculation/SKILL.md` (CS-26) | implemented | |
| D-038 | 2026-12-16 | Status hasil uji per TC tetap ditulis di file test case: kolom paling kanan "Status Hasil Uji" di xlsx (dari `result_column` di template map; bisa dimatikan per template bila TMS menolak kolom tambahan) + bagian otomatis "Status Hasil Uji" di MD. `03-execution-plan.xlsx` = ringkasan & status gabungan | `scripts/tc_template.py`, `scripts/qa_tc_status.py` (CS-12, CS-35) | accepted | |
| D-039 | 2026-12-16 | Pemakaian kuota akun dicatat skrip di `runs/resource_usage.jsonl` (sejak reset per jenis); `akun-harian.md` tetap log naratif. Hasil manual masuk lewat impor lembar Urutan Eksekusi menjadi run standar (1 run per sesi platform × role) | `scripts/qa_resource.py`, `scripts/qa_manual_results.py` (CS-14) | implemented | |
| D-040 | 2026-12-16 | Konvensi F1 (nama berprefiks, template TC, field strategi, rencana eksekusi) berlaku untuk fitur/data **baru**. Fitur & artefak lama (mis. baseline `wd-otp-2fa`) tidak diubah atau di-rename; skrip tetap membaca nama lama. Salinan `wd-otp-2fa-retrofit` hanya sampel | `scripts/lib/qa_paths.py` (`artifact()` membaca nama lama) | accepted | |
| D-041 | 2026-12-16 | Standar analisa v2: satu sumber prioritas (D5 + alur utama uang/hak akses/keamanan = P1), pilar ke-7 "efek samping eksekusi", pertanyaan dipisah Pemilik PM/BE vs DEV (data tidak ditanyakan, dicatat), kedalaman Lite/Standard/Full menentukan gate; validator `qa_analysis_check.py` | `agents/shared/standards/analysis.md`, `scripts/qa_analysis_check.py`, `scripts/qa_feature.py` (CS-21/22) | implemented | |
| D-042 | 2026-12-16 | Aturan yang dipegang kode eksekutor (kata kunci mutasi policy.js, penerima, TAG, role, Blocked by, upload, langkah manual) ditulis sebagai kontrak dan dicek saat TC dibuat; kata kunci dibaca langsung dari policy.js (satu sumber). Pemeriksa lingkungan hanya menampilkan nama & status | `agents/shared/standards/executor-contract.md`, `scripts/qa_tc_selfcheck.py`, `scripts/qa_env_check.py` (CS-24/25) | implemented | |
| D-043 | 2026-12-16 | `convert-document` dilebur ke `convert-with-calculation` (`--no-calc` = konversi saja); skill lama diarsipkan di `agents/_archive/` | `agents/skills/convert-with-calculation/SKILL.md`, `agents/_archive/convert-document/` (CS-26) | implemented | |
| D-044 | 2026-12-16 | Lease akun saat run (file `projects/<slug>/.locks`, lepas otomatis, proses mati tidak menahan) — hanya mencegah run bersamaan di komputer yang sama; pemakaian kuota TC yang dijalankan dicatat runner otomatis; gerbang `qa_plan.py ready` menolak bila akun dipegang run lain atau kuota tidak cukup; `--day N` memotong plan sesuai jadwal rencana eksekusi | `scripts/lib/lease.cjs`, `scripts/qa_resource.py`, `scripts/qa_plan.py` (CS-32) | implemented | |
