# Standar Artefak — kontrak Tool A (Analisa & Desain) ↔ Tool B (Automation & Laporan)

Tool A dan Tool B hanya berkomunikasi lewat artefak di `projects/<slug>/features/<fitur>/` (D-023). Tidak ada aturan atau data uji
yang dioper lewat chat.

## 1. Daftar artefak

| Kunci (`qa-paths.json › artifacts`) | Nama dasar | Pembuat | Pembaca | Validator |
| --- | --- | --- | --- | --- |
| `scope` | `00-scope.md` | A (M0, `qa_feature.py init`) | semua | — |
| `source_inventory` | `01-source-inventory.md` | A (M1 `qa_source_inventory.py scan --write`, kolom TC di M2) | A (M1, M2) | `qa_analysis_check.py`, `qa_tc_quality.py` (D-053) |
| `analysis` | `01-analysis.md` | A (M1) | A (M2), konversi M7 | `standards/analysis.md` |
| `questions` | `01-questions.md` | A (M1) | user/PM | `standards/analysis.md` §6 |
| `data_req` | `01-data-requirements.md` | A (`qa_readiness.py tc`) | user, A | — |
| `testcases_md` | `02-testcases.md` | A (M2) — **kanonik** | A, B (plan, parser), laporan | `standards/testcase.md` + `tc_parser.py` |
| `testcases_xlsx` | `02-testcases.xlsx` | A (`tc_template.py export`) | manusia, TMS | template + `template.map.yaml` (`tc_template.py verify`) |
| `readiness` | `plans/<plan>.readiness.md` (satu per plan; fitur lama: `02-readiness.md`) | B (`qa_readiness.py run`) | user | — |
| `flow_review` | `04-flow-review.md` | A/B (`qa_flow_review.py` di checkpoint M1, M2, setiap eksekusi; catatan diisi bersama user) | user, skill `qa-review-learning` | — (D-060) |
| `exec_plan_md` / `exec_plan_xlsx` | `03-execution-plan.md/.xlsx` | A (`qa_exec_plan.py build`) | tester manual, B (`qa_plan.py init --wave`) | `standards/execution-plan.md` (`check`) |
| — | `plans/*.plan.json` | B (M3b) | engine, runner | `qa-plan/v1` + `qa_plan.py validate` |
| — | `runs/<run>/run_results.json`, `report_data.json` | engine, runner, `qa_manual_results.py` | review, laporan, ringkasan | `standards/status-verdict-evidence.md` |
| — | `projects/<slug>/resources.yaml` | user/A | A (jadwal), B (lease & budget) | `qa_resource.py validate` |
| — | `runs/resource_usage.jsonl` | B / tester (`qa_resource.py use`) | `qa_exec_plan.py`, `qa_resource.py budget` | — |
| — | `runs/manual_imports.json`, `reports/exec_plan_options.json` | `qa_manual_results.py`, `qa_exec_plan.py` | skrip yang sama | — |

## 2. Penamaan (D-028, K5)

Nama file artefak di folder fitur: `<prefix>_<fitur>_<nama dasar>`, mis. `tokoku_checkout_02-testcases.xlsx`.

- `<prefix>` = `project.yaml › file_prefix`, kosong = slug folder project.
- Pola diatur sekali di `scripts/lib/qa-paths.json › artifact_pattern`; skrip memakai `qa_paths.artifact(feature_dir, kunci)`.
- Membaca: nama baru dulu, lalu nama dasar lama (kompatibel). Membuat: selalu nama baru.
- Fitur lama **tidak** dimigrasi (D-040): nama lama tetap dibaca. `python3 scripts/qa_feature.py rename-artifacts <fitur>` tersedia
  bila suatu saat diputuskan lain (dry-run → `--apply` → `--undo <manifest>`).
- Folder run (`runs/run_*`) tidak di-rename karena dirujuk audit berantai.

## 3. Review flow per fitur (D-060)

Flow diperbaiki dari pengalaman nyata, bukan menunggu kesalahan besar. Di setiap checkpoint — analisa selesai (M1), test case
diserahkan (M2), dan setiap hasil eksekusi direview (M4) — jalankan `python3 scripts/qa_flow_review.py <folder fitur> --stage M1|M2|M4`.
Skrip menulis sinyal objektif (revisi, pertanyaan, inventaris, TC tambahan `tambahan-YYYYMMDD`, Draft/Konfirmasi, peringatan mutu per
learning, status run & koreksi reviewer) ke `04-flow-review.md`; lalu bersama user diisi **Berjalan baik**, **Kurang pas**, dan
**Usulan perbaikan**. Bagian sinyal diperbarui setiap dijalankan; catatan manusia dipertahankan. Butir "Kurang pas" yang disetujui
dibawa ke skill `qa-review-learning` (learning + perbaikan di skrip/standar/skill). Fitur yang sudah berjalan tidak diwajibkan
memakai flow baru (D-040); review flow boleh dijalankan pada fitur mana pun karena hanya membaca artefaknya.

## 4. Versi & ketertelusuran

- Setiap artefak Markdown diawali header versi (`> Versi: … | Sumber: … | Alias: … | Tanggal: …`).
- Artefak turunan mencatat sha artefak induk (plan: `source.sha256`; execution plan: sha `02-testcases.md`).
  Induk berubah → turunan `needs-update` (P11); plan yang sumbernya berubah wajib disetujui ulang.
- Bagian otomatis di artefak (mis. "Status Hasil Uji") diberi penanda awal/akhir dan dikecualikan dari baseline skenario.
