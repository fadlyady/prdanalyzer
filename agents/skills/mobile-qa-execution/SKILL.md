---
name: mobile-qa-execution
description: >-
  Menjalankan test case di HP Android nyata (USB) terhadap aplikasi staging (Tool B) lewat MCP mobile-qa-guard dan runner
  batch, dari plan qa-plan/v1 android yang disetujui user: pilih run (role, wave, hari, layer), susun plan dari
  02-testcases.md dan UI knowledge per package, cek gerbang siap batch (selector terbukti, readiness, lease, kuota,
  persetujuan), jalankan runner dengan gate W0, triase, eksplorasi hanya target yang gagal, lalu laporan DRAFT, review M5, dan
  status per TC. Mencakup gerbang device & build (tidak pernah downgrade), data app dibersihkan sekali per run, 1 run = 1 role,
  mutasi hanya yang dideklarasikan, tanpa tap koordinat untuk mutasi. Pakai saat user meminta mobile testing, Android app
  testing, menjalankan test case di HP/emulator, atau rerun TC mobile (mobile automation run, execute Android test cases).
metadata:
  authoring: v1
---

# Mobile QA Execution

Pasangan `browser-qa-execution` untuk aplikasi Android. AI menyiapkan plan dari test case dan UI knowledge, user menyetujui dan
menjalankan runner di Mac dengan HP terhubung, lalu AI membaca hasil dan triase. Alur run sama dengan web; yang berbeda adalah
gerbang device/build, knowledge per package, dan aksi device.

Acuan: `agents/shared/CORE_RULES.md`, `agents/shared/standards/executor-contract.md`, `standards/execution-plan.md`,
`standards/status-verdict-evidence.md`.

## Masukan & keluaran

| | Artefak (folder `projects/<slug>/features/<fitur>/`, nama `<prefix>_<fitur>_<nama>`) |
| --- | --- |
| Masukan | `02-testcases.md`, `03-execution-plan.md/.xlsx`, `01-data-requirements.md`, APK di `projects/<slug>/builds/`, `projects/<slug>/resources.yaml` |
| Knowledge | `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md` (+ `.json`, `seed.json`), registry `projects/<slug>/knowledge/mobile/selectors/`, komponen OS di `runner-skill/mobile-execution/system-knowledge/` |
| Keluaran | `plans/<fitur>.android.<role>.plan.json` + readiness, `runs/run_<fitur>_<ts>/` (PNG, logcat, mp4, `actions.jsonl`, `triage.md`), `reports/*.docx`, status per TC |

Parser TC mobile: `python3 agents/skills/mobile-qa-execution/scripts/parse_mobile_testcase.py <file.md> --platform android`
(TC web/API/DB = NOT IN SCOPE; `NO_TESTCASE` = format belum heading TC → minta konversi dulu).

## Langkah

1. **Awal sesi.** `python3 scripts/qa_feature.py where`, `python3 scripts/qa_review.py --pending --brief`, dan
   `npm run qa:env -- --need android[,db]`. Device/Appium belum siap → panduan pre-flight di `references/device-and-build.md`
   (dikerjakan user di Mac). Mobile sering dijalankan rekan lain: pastikan siapa yang memegang HP sebelum menyusun plan.
2. **Tentukan run dalam satu jeda tanya** (gabungkan): role, wave/hari (`--wave` / `--day N`), layer (`ui` / `ui,db`), mode
   mutasi (`safe` / `full` / `full_external` / `ask`), APK yang dipakai bila ada lebih dari satu.
3. **Baca UI knowledge package yang diuji** (`references/ui-knowledge.md`): jebakan, known issues, `resource-id`, cara mencapai
   layar. Package belum punya knowledge → probe dulu; jangan menyalin selector dari app lain.
4. **Buat & isi plan.**
   `python3 scripts/qa_plan.py init <02-testcases.md> --platform android --role <role> --wave <W..> [--day N] --layers ui[,db] --mode <mode>`,
   lalu isi `do`/`assert`/`target` setiap langkah dari knowledge (`references/plan-mobile.md`). Aksi device, file ke HP, setup,
   teardown, dan charter hanya yang dibutuhkan skenario.
5. **Validasi & readiness.** `python3 scripts/qa_plan.py validate <plan>` sampai VALID, lalu
   `python3 scripts/qa_readiness.py run <plan>`; item "Kurang" diminta ke user dalam satu pesan. Data precondition yang disiapkan
   manual dikonfirmasi user; belum siap = TC BLOCKED.
6. **Gerbang siap batch.** `python3 scripts/qa_plan.py ready <plan>`. Tidak lolos karena target → eksplorasi hanya daftar itu
   (`qa_inspect_screen` lewat MCP), perbarui knowledge (`update_ui_knowledge.py` + `qa_selectors.py sync-mobile --alias <ALIAS>`),
   ulangi 5–6. Tidak lolos karena lease/kuota → sampaikan baris gerbangnya.
7. **Persetujuan user.** `python3 scripts/qa_plan.py summary <plan>` → user menjalankan `node scripts/qa_plan_approve.mjs <plan>`.
8. **Jalankan runner (user, di Mac).** `npm run qa:run:mobile -- <plan>` (opsi: `--only ID,ID`, `--wave W1`,
   `--continue-on-gate-fail`, `--udid <serial>`, `--apk <file>`, `--install-policy install|use_installed`, `--skip-setup --tag <TAG>`,
   `--skip-teardown`, `--breaker N`). Pertanyaan `NEEDS_DECISION` (device, APK, versi) diteruskan ke user apa adanya.
9. **Triase.** `<run>/triage.md` → eksplorasi target yang gagal saja → `npm run qa:run:mobile -- <plan> --only <TC>`. TC dengan
   `visualReview` ditinjau dari screenshot/rekaman sebelum review.
10. **Layer DB** (bila dipilih): skill `database-qa-validation` untuk TC dengan `DB check`.
11. **Review M5 & status.** `agents/skills/browser-qa-execution/references/report-and-review.md` (alur sama dengan web), lalu
    `python3 scripts/qa_feature_summary.py <fitur>` dan `python3 scripts/qa_tc_status.py <folder fitur> --platform android`.
12. **Ringkasan ke user** (format di bawah).

## Aturan inti

- **Tidak ada langkah di luar plan.** Aksi, mutasi, atau aksi device yang tidak tertulis = `PLAN_VIOLATION`. Tanpa plan hanya
  mode safe (`PLAN_REQUIRED`); tap pada elemen tanpa label & tanpa ID diblokir.
- **1 run = 1 role.** Data app dibersihkan sekali di awal, login sekali. Tidak ada ganti role, logout, atau `pm clear` di tengah
  run (`ONE_ROLE_PER_RUN`). Form login tidak muncul setelah reset → akun tidak pasti → run berhenti, TC BLOCKED.
- **Mutasi** hanya yang dideklarasikan dan disetujui; data baru ber-TAG; data lama hanya bila tertulis di skenario TC.
  Koordinat mentah tidak pernah untuk mutasi; kirim/broadcast hanya `full_external` ke penerima data uji; finansial diblokir
  kecuali sandbox; logout hanya bila eksplisit. Teardown di akhir run, ringkasan ledger di laporan.
- **Build:** hanya package staging di allowlist; tidak pernah downgrade; production tidak pernah diuji.
- **Status:** BLOCKED = tidak dijalankan/tidak selesai; FAILED = dijalankan dan tidak sesuai. LOW confidence pada langkah yang
  diuji → maksimal `PASSED (LOW CONFIDENCE)`. Langkah manual: lihat executor-contract §5 (D-048). Layer tidak dipilih = NOT IN SCOPE. iOS di fase 1 = `SKIP WITH REASON`.
- **Knowledge per package.** Satu folder = satu package; knowledge app lain tidak dipakai. Selector `stale` diverifikasi ulang.
- **Rahasia & engine.** Password diketik server; nilai `.secrets` tidak dibaca AI. Kode `mcp/*/src/**` tidak diubah dalam sesi run.
- **Pasca run wajib** `qa_close_app` (juga saat dihentikan): rekaman berhenti, setting device dipulihkan.

## Ringkasan akhir (format)

```text
Run <run-id> · <fitur> · role <role> · <package> v<versi> · device <model Android x> · wave <W..> · mode <mode>
Hasil: PASSED a · LOW b · PARTIAL c · FAILED d · BLOCKED e · NOT IN SCOPE f | Gate W0: <lolos/gagal>
Triase: <kategori: jumlah> | Perlu eksplorasi: <target> | Perlu tinjau visual: <TC>
Verdict: [DRAFT] <verdict> — menunggu review (qa_review.py <run> --init)
File: runs/<run>/ · reports/<laporan>.docx
```

## Referensi

- `references/device-and-build.md` — pre-flight Mac, gerbang device & build, tool MCP.
- `references/plan-mobile.md` — menerjemahkan langkah, confidence, field plan (setup, manual, picker, toast, izin).
- `references/ui-knowledge.md` — UI knowledge per package dan kurasinya.
- `references/charters-mobile.md` — charter eksploratif mobile (opsional).
- `agents/skills/browser-qa-execution/references/report-and-review.md` — laporan, review M5, status gabungan.
