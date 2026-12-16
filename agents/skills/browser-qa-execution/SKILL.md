---
name: browser-qa-execution
description: >-
  Menjalankan test case web di Chrome staging (Tool B) dari plan qa-plan/v1 yang disetujui user: pilih run (role, wave, hari,
  layer), susun plan dari 02-testcases.md dan rencana eksekusi, cek gerbang siap batch (selector terbukti, readiness data &
  akun, lease, kuota, persetujuan), jalankan runner batch lewat MCP browser-qa-guard dengan gate W0, triase hasil, eksplorasi
  hanya target yang gagal, lalu laporan DRAFT, review M5, dan status per TC. Mutasi hanya yang dideklarasikan plan, 1 run =
  1 role, rahasia hanya dibaca runner. Pakai saat user meminta browser testing, menjalankan test case di web staging, run
  automation web, rerun TC gagal, atau verifikasi QA otomatis di browser (run browser test, execute web test cases, web
  automation run).
metadata:
  authoring: v1
---

# Browser QA Execution

Menjalankan suite web yang dirancang Tool A secara batch, tanpa AI menekan tombol satu per satu, lalu menghasilkan bukti,
laporan, dan status per TC yang bisa direview. AI menyiapkan plan dan membaca hasil; runner yang mengeksekusi.

Acuan: `agents/shared/CORE_RULES.md`, `agents/shared/standards/executor-contract.md`, `standards/execution-plan.md`,
`standards/status-verdict-evidence.md`.

## Masukan & keluaran

| | Artefak (folder `projects/<slug>/features/<fitur>/`, nama `<prefix>_<fitur>_<nama>`) |
| --- | --- |
| Masukan | `02-testcases.md` (kanonik), `03-execution-plan.md/.xlsx` (wave, urutan, hari), `01-data-requirements.md`, `projects/<slug>/resources.yaml` |
| Knowledge | `projects/<slug>/knowledge/web/selectors/` (registry selector), `project.yaml` (surface, role, akun, database) |
| Keluaran | `plans/<fitur>.web.<role>.plan.json` + `plans/<plan>.readiness.md`, `runs/run_<fitur>_<ts>/` (bukti, `triage.md`, `report_data.json`), `reports/*.docx`, status di `02-testcases.*` & `03-execution-plan.xlsx` |

File TC `.xlsx` tanpa `.md`: tawarkan konversi `python3 agents/skills/browser-qa-execution/scripts/convert_to_md_testcase.py <file.xlsx>`
(TC tidak lengkap ditandai `[PERLU DILENGKAPI]`, sampaikan ke user sebelum lanjut).

## Langkah

1. **Awal sesi.** `python3 scripts/qa_feature.py where` dan `python3 scripts/qa_review.py --pending --brief`; sebutkan run yang
   menunggu review. Cek lingkungan: `npm run qa:env -- --need web[,db]` (hasil `ready` = lanjut; yang kurang disampaikan ke user).
2. **Tentukan run dalam satu jeda tanya ke user** (gabungkan): role (1 run = 1 role), wave atau hari dari rencana eksekusi
   (`--wave W0,W1` / `--day N`), layer yang diuji (`ui` saja atau `ui,db`), mode mutasi (`safe` / `full` / `full_external`).
   Bila user tidak ada: W0+W1, layer `ui`, mode dari rencana eksekusi; tulis pilihan di ringkasan.
3. **Buat kerangka plan.**
   `python3 scripts/qa_plan.py init <02-testcases.md> --platform web --role <role> --wave <W..> [--day N] --layers ui[,db] --mode <mode>`.
   TC di luar wave/hari, role lain, atau belum Ready masuk `not_in_scope`/`blocked` beserta alasannya. Plan lama yang TC-nya tidak
   berubah dipakai ulang.
4. **Isi target dari knowledge, bukan tebakan.** `python3 scripts/qa_selectors.py lookup --alias <ALIAS> --page <path>` →
   salin target ke langkah plan → `python3 scripts/qa_selectors.py hints --alias <ALIAS> --plan <plan>` (KNOWN / BARU).
   Aturan isi langkah, mutasi, dan rujukan data: `references/plan-contract-web.md`.
5. **Validasi.** `python3 scripts/qa_plan.py validate <plan>` sampai VALID. Perbaiki error; peringatan lint (akun ambigu,
   P1/P2 tanpa `check`, hapus/ubah status tanpa langkah konfirmasi) diperbaiki di plan sebelum diserahkan.
6. **Readiness.** `python3 scripts/qa_readiness.py run <plan>` → `plans/<plan>.readiness.md` (key `.secrets`, akun, penerima,
   file upload, dependensi, MCP, teardown, target belum terbukti). Item "Kurang" diminta ke user dalam satu pesan.
7. **Gerbang siap batch.** `python3 scripts/qa_plan.py ready <plan>`. Lolos (exit 0) = langsung langkah 9.
   Tidak lolos karena target → eksplorasi **hanya** daftar target itu (`references/exploration-mcp.md`), lalu ulangi 5–7.
   Tidak lolos karena lease/kuota → sampaikan baris gerbangnya (akun sedang dipakai, kuota kurang → pilih `--day` lain atau tunggu reset).
8. **Persetujuan user.** Tampilkan `python3 scripts/qa_plan.py summary <plan>` lalu minta user menjalankan
   `node scripts/qa_plan_approve.mjs <plan>` di komputernya. Jawaban di chat tidak dihitung.
9. **Jalankan runner.** `npm run qa:run:web -- <plan>` (opsi: `--only ID,ID`, `--wave W1`, `--continue-on-gate-fail`,
   `--account <suffix>`, `--breaker N`, `--skip-teardown`). Gate W0: smoke FAILED karena product/environment menghentikan wave
   berikutnya (TC sisanya BLOCKED kategori `gate`) kecuali `--continue-on-gate-fail`.
10. **Triase.** Baca `<run>/triage.md`. Kategori `selector` / `ui-change-or-defect` / `blocked-by-overlay` → eksplorasi target itu,
    perbaiki plan, setujui ulang, lalu `npm run qa:run:web -- <plan> --only <TC terdampak>`. Hasil TC lain tidak diulang.
    `product` → bahan review, jangan diulang untuk "mencari PASS".
11. **Layer DB (bila dipilih di langkah 2).** Jalankan skill `database-qa-validation` untuk TC dengan `DB check`; buktinya
    `db_evidence.json` di folder run dipakai saat review.
12. **Review M5 & laporan.** `references/report-and-review.md`: `qa_review.py <run> --init` → user mengisi `review.json` →
    `qa_review.py <run>` → laporan `_REVIEWED`. Setelah semua role: `python3 scripts/qa_feature_summary.py <fitur>` dan
    `python3 scripts/qa_tc_status.py <folder fitur> --platform web`.
13. **Ringkasan ke user** (angka dari keluaran skrip; format di bawah).

## Aturan inti

- **Dua fase.** Eksplorasi interaktif MCP hanya untuk target yang disebut gerbang/triase; eksekusi selalu lewat runner batch.
  Jangan memulai eksplorasi bila gerbang SIAP BATCH.
- **Runner tidak berimprovisasi.** Langkah gagal → TC dihentikan dengan kategori, TC berikutnya lanjut. `PLAN_VIOLATION`
  = berhenti dan laporkan, jangan mencari jalan lain.
- **1 run = 1 role, satu akun.** Role lain = plan & run terpisah. TC alur lintas role (`Depends on`) hanya jalan bila bagian
  sebelumnya PASSED di run lain; TAG-nya tersedia sebagai `{{TAG:<ID>}}`.
- **Mutasi hanya yang dideklarasikan plan** dan disetujui di dialog OS. Data baru ber-`{{TAG}}`; ubah/hapus data lama hanya bila
  tertulis di skenario TC. Teardown di akhir run, ringkasan ledger masuk laporan.
- **Wave & layer.** Urutan TC mengikuti `#` rencana eksekusi; integrasi/manipulasi data di W4. Layer tidak dipilih = NOT IN SCOPE;
  layer dipilih tetapi belum dijalankan (mis. DB) = status maksimal PARTIAL sampai buktinya direview.
- **BLOCKED vs FAILED.** BLOCKED = tidak dijalankan/tidak selesai (akun/data belum ada, target tak bisa diakses, login gagal,
  selector tidak ditemukan, gate). FAILED = dijalankan dan hasil teramati tidak sesuai Expected; wajib `failure_category` saat review.
- **Status jujur.** Expected tanpa assertion teramati → maksimal `PASSED (LOW CONFIDENCE)`. Laporan tanpa review = DRAFT.
- **Rahasia & kode engine.** Nilai `.secrets` hanya dibaca runner/MCP; artefak memakai alias. Kode `mcp/*/src/**` tidak diubah
  dalam sesi yang sama dengan run.

## Ringkasan akhir (format)

```text
Run <run-id> · <fitur> · role <role> · wave <W..> · layer <ui[,db]> · mode <mode>
Hasil: PASSED a · LOW b · PARTIAL c · FAILED d · BLOCKED e · NOT IN SCOPE f | Gate W0: <lolos/gagal>
Triase: <kategori: jumlah> | Perlu eksplorasi: <target> | Rerun: --only <ID>
Verdict: [DRAFT] <verdict> — menunggu review (qa_review.py <run> --init)
File: runs/<run>/ · reports/<laporan>.docx · plans/<plan>.readiness.md
```

## Referensi

- `references/plan-contract-web.md` — isi langkah, rujukan data, mutasi & aturan keras, persetujuan, audit run.
- `references/exploration-mcp.md` — tool MCP, urutan eksplorasi target, registry selector, kategori triase.
- `references/session-and-login.md` — sesi terisolasi, URL target, akun, lease.
- `references/charters-web.md` — charter eksploratif (opsional, dari plan).
- `references/report-and-review.md` — laporan, review M5, status gabungan & per TC.
- Arsip runner CLI lama (tidak dipakai untuk run baru): `agents/_archive/browser-qa-execution-legacy/README.md`.
