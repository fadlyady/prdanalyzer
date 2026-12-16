---
name: browser-qa-execution
description: >-
  Standard operating procedure for a Senior QA Engineer to execute feature testing directly on Google Chrome browser in a staging environment.
  Enforces automatic browser lifecycle management (multi-path auto-discovery across Mac/Windows/Linux, auto-launches Chrome QA on port 9222 with --start-maximized, and automatically closes Chrome upon test completion),
  enforces a strict Markdown (.md) testcase file mandate (with mandatory user confirmation/conversion gate if .md is not found or in .xlsx),
  integrates supplementary test data from runner-skill/testcase-support/fixtures/ with mandatory scenario-data mapping gates,
  applies Target URL & Browser State Resolution Gate (if browser is open: verifies active tab title & URL before running to prevent tab hijacking; if browser is closed: asks for target URL variable from .env or auto-discovers it, asks for target user variable, and launches Chrome directly to target URL),
  verifies credentials against .env with 3-tier checks (multi-credential disambiguation gate for duplicate role prefixes, missing credential alert instructing user to update .env, and active session mismatch gate to switch user vs stay on current role), applies 100% domain-agnostic universal step execution,
  applies a tiered Mutation Policy (safe | ask | full | full_external; every run starts safe and raising the mode requires the user's approval in an OS dialog, ask mode confirms every mutation, full testing runs only an approved, hash-locked plan with PLAN_VIOLATION for anything outside it, plus a network guard that aborts unapproved mutating requests) where full runs CREATE/UPDATE/DELETE for real on staging with hard rails (TAG-only update/delete, financial blocked, external sends only to allowlisted recipients, staging-only domains) and safe flags mutation steps as PARTIAL TEST WITH REASON, plus a mutation ledger and optional (opt-in) DB validation, handles multi-role RBAC execution,
  applies transparent status flagging (PASSED, FAILED, SKIP WITH REASON, PARTIAL TEST WITH REASON for backend/DB steps and safe-mode skipped mutations),
  runs 5 exploratory testing charters via MCP browser tools and records only real results (never default PASS), archives screenshots into timestamped run directories,
  and compiles executive corporate Word (.docx) audit reports without embedded images into runner-skill/browser-execution/_unassigned-runs/.
  Activate when the user asks to run browser testing, execute test cases live in staging browser, or perform automated QA verification.
---

# Senior QA Browser Execution Skill (`browser-qa-execution`)

> [!IMPORTANT]
> **Kepatuhan Pondasi (wajib dibaca sebelum menjalankan skill ini):** `agents/shared/FOUNDATION.md` adalah acuan tertinggi; bila ada aturan di bawah yang bertentangan, Pondasi yang berlaku.
> - **Profil aktif:** jalankan `python3 scripts/qa_feature.py where` untuk mengetahui alias `<ALIAS>`; artefak fitur ada di `projects/<slug>/features/<fitur>/` (buat dengan `python3 scripts/qa_feature.py init <fitur>` bila belum ada). Bila fitur sudah punya `00-scope.md`, alias di file itu yang dipakai.
> - **Kerahasiaan:** nilai asli (URL, package, akun, DSN) hanya dibaca server/runner dari `.secrets/<ALIAS>.env`; AI tidak membuka file itu dan tidak menulis nama aplikasi, host, package, atau akun asli di artefak — pakai alias (`<ALIAS>`, `{{role:owner}}`, `db:main`).
> - **Status, scope & verdict:** `agents/shared/standards/status-verdict-evidence.md` — 7 status (termasuk `BLOCKED` dan `NOT IN SCOPE`), `failure_category` wajib untuk FAILED, pernyataan scope wajib di laporan, charter yang tidak dijalankan ditulis "tidak dijalankan".
> - **Evidence:** fitur yang terdaftar di `projects/<slug>/features/<fitur>/` otomatis menyimpan run ke `runs/` dan laporan ke `reports/` (tercatat di `runs/index.json`); fitur belum terdaftar memakai folder lama.
> - **Reviewer & verdict (D7):** user yang menjalankan workflow; laporan tanpa review berlabel `DRAFT` Verdict dihitung modul tunggal `scripts/lib/verdict.cjs` (tidak ada aturan verdict di runner).


Skill ini mendefinisikan Standar Operasional Prosedur (SOP) bagi seorang **Senior QA Engineer** dalam menjalankan pengujian fitur secara langsung pada **browser Google Chrome (Staging Environment)** yang terhubung via Chrome DevTools Protocol (CDP port 9222).

Skill ini dilengkapi **Manajemen Siklus Hidup Browser Otomatis (Browser Lifecycle Management)**:
1. **Pre-flight Auto-Launch**: Memeriksa apakah browser Chrome sudah dibuka pada port 9222; jika belum, mesin mendeteksi path executable Chrome secara lintas-platform (Mac, Windows, Linux) dan membuka Google Chrome QA profile secara otomatis dengan flag `--start-maximized`.
2. **Post-flight Auto-Close**: Setiap kali pengujian selesai dieksekusi (baik sukses maupun terdapat defek), mesin akan menutup browser secara otomatis dan bersih menggunakan perintah native CDP `Browser.close`.

Skill ini dirancang bersifat **100% Universal, Domain-Agnostic, & Cross-Device Portable** (dapat digunakan untuk Web E-Commerce, CRM, Portal Admin, ERP, SaaS, maupun Internal Tools di berbagai sistem operasi), dengan penegakan aturan **STRICT** yang wajib dipatuhi.

---

## 0. Model Dua Fase — Eksplorasi vs Eksekusi (WAJIB, keputusan user 2026-12-01)

Acuan: `claude/explore-vs-batch-execution-design-20261201.md`. Tujuannya agar run cepat: AI tidak menjalankan langkah satu per satu saat testing.

| Fase | Siapa | Alat | Kapan |
| --- | --- | --- | --- |
| **Fase 1 — Eksplorasi** (grounding UI, cari/konfirmasi selector, debug) | AI, interaktif, read-only/safe | MCP `browser-qa-guard` (`qa_snapshot`, `qa_probe_targets`, `qa_read_text`, `qa_get_page_signals`) | **Hanya** bila gerbang menyebut target BARU / belum terbukti / stale, atau user menyatakan ada build/deploy UI baru, atau triase run sebelumnya meminta |
| **Gerbang "plan siap batch"** | Skrip (hanya baca file, detik) | `python3 scripts/qa_plan.py ready <plan>` | Setiap sebelum run |
| **Fase 2 — Eksekusi** | Runner batch, **tanpa AI** | `node mcp/browser-qa/runner/run_plan.mjs <plan> [--only ID,ID]` | Setelah gerbang SIAP BATCH |
| **Triase** | AI membaca hasil | `<run>/triage.md` | Setelah run selesai |

Aturan:
1. **Jangan memulai eksplorasi bila gerbang SIAP BATCH.** Langsung jalankan runner. Plan yang TC-nya tidak berubah dipakai ulang (cukup persetujuan ulang bila kedaluwarsa).
2. Gerbang lolos bila: `validate` VALID, semua target langkah ada di registry `projects/<slug>/knowledge/web/selectors/` dengan status `verified`/`probed`, `qa_readiness.py run` SIAP, plan disetujui. Bila tidak lolos, gerbang mencetak **daftar target saja** — fase 1 hanya untuk daftar itu (bukan menelusuri ulang skenario), lalu `qa_selectors.py harvest-probe`/`harvest`, lalu ulangi gerbang.
3. Runner **tidak pernah berimprovisasi**: langkah gagal → TC dihentikan + kategori, TC berikutnya lanjut. Kategori: `product` (assertion gagal → FAILED), `selector` (target tidak ditemukan/ambigu → BLOCKED), `ui-change-or-defect` (target yang dulu verified hilang → BLOCKED, triase dulu: UI berubah atau fitur rusak — jangan langsung dianggap salah selector), `data`/`environment` (BLOCKED, perbaiki lewat readiness), `guard` (PLAN_VIOLATION → BLOCKED, perbaiki plan).
4. Run berhenti total hanya bila login/akun gagal, env tidak bisa diakses, persetujuan ditolak/dihentikan, atau sesi putus. Pemutus beruntun (default 3, `--breaker N`): N TC berturut-turut gagal selector di halaman yang sama → sisa TC yang masuk halaman itu BLOCKED tanpa dijalankan; halaman lain tetap jalan.
5. Setelah run: baca `triage.md` → fase 1 hanya untuk target di daftar eksplorasi → `qa_selectors.py harvest-probe`/`harvest` → `node mcp/browser-qa/runner/run_plan.mjs <plan> --only <TC terdampak>`. Hasil TC lain tidak diulang dan tidak ditimpa.
6. Selector & registry milik project: target yang terbukti di satu fitur dipakai fitur lain. Runner memperbarui registry otomatis setelah run (`qa_selectors.py harvest` + `render`).

## 1. Lokasi Berkas & Arsitektur Direktori (*File Architecture*)

- **Sumber Test Case (Wajib Berformat `.md`)**:
  `projects/<slug>/features/<fitur>/` (atau direktori kustom yang diberikan oleh user).
  - 🛑 **STRICT MANDATE**: File test case **WAJIB** berformat Markdown (`.md`).
  - Jika berkas yang tersedia berformat Excel (`.xlsx`) atau format non-MD lainnya, **WAJIB melalui Gerbang Konversi/Konfirmasi** sebelum dapat dieksekusi.
- **Penyimpanan Data Pendukung Uji (*Supplementary Test Data*)**:
  `projects/<slug>/features/<fitur>/test-data/files/` (file khusus fitur) lalu `runner-skill/testcase-support/fixtures/` (file generik). TC/plan cukup menyebut nama file.
  - Menyimpan berkas data pengujian beragam: data katalog produk, daftar kontak CSV upload, template caption, file DOCX/PDF sampel, payload JSON.
- **Knowledge Selector per Aplikasi (dibaca PERTAMA saat menyusun plan)**:
  - `projects/<slug>/knowledge/web/selectors/` — `_index.json` (aturan pemanggilan, pola UI, alur, isu) + `pages/<page>.json` (satu file per halaman) (+ `SELECTORS.md`, `README.md`): target terverifikasi per halaman, aturan pemanggilan, pola UI (modal/popup/combobox), kategori mutasi per tombol, isu yang diketahui.
  - Alat: `python3 scripts/qa_selectors.py lookup|hints|harvest|render|validate --alias <ALIAS>`.
  - Entri `verified` dipakai langsung; `inspected`/`candidate`/`stale` dan langkah BARU wajib dikonfirmasi `qa_snapshot`. Jangan menebak ulang selector yang sudah ada di registry.
- **UI & Navigation Knowledge (Parallel 3-Tier Grounding)**:
  - `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<timestamp>/` (hasil live inspection run terbaru berbasis app/host).
  - `projects/<slug>/knowledge/web/<surface>/` (tangkapan layar manual offline).
  - Digunakan sebagai referensi letak tombol, selector, atau navigasi menu jika skenario memerlukan klarifikasi visual.
- **Konfigurasi Environment & Kredensial Role**:
  `.secrets/<ALIAS>.env` (profil aktif dari `.secrets/<ALIAS>.env` → `QA_ACTIVE_PROFILE`) (memuat variabel target URL seperti `BASE_URL`, `STAGING_URL`, atau `E2E_BASE_URL_STAGING`, serta kredensial `USER_<ROLE>_<n>`, `PASS_<ROLE>_<n>`).
- **Mesin Eksekusi & Guard (Dual Engine)**:
  - **Engine & guard: `browser-qa-guard` MCP Server** (`mcp/browser-qa/src/index.js`) — dipakai dua cara: (a) **fase 1** interaktif oleh AI (eksplorasi, konfirmasi selector, debug triase); (b) **backend runner batch fase 2** `mcp/browser-qa/runner/run_plan.mjs` (guard, kunci plan, audit identik).
    * `qa_check_browser_state`: port CDP 9222 & daftar tab (path saja, host disamarkan) (Gate 2).
    * `qa_init_browser`: luncurkan/sambung Chrome dengan `urlVar` (nama variabel URL di file rahasia profil — AI tidak perlu tahu host), domain allowlist, network guard (Gate 2/4).
    * `qa_list_available_roles` / `qa_login_role`: role tersamar; login diisi server lalu **diverifikasi** (`LOGIN_OK`/`LOGIN_FAILED`); role ambigu → `NEEDS_DECISION` (Gate 3).
    * `qa_set_mutation_permission`: mode `safe | ask | full | full_external`; **menaikkan mode memunculkan dialog persetujuan di komputer user** (Gate 4).
    * `qa_load_plan` / `qa_plan_status`: kunci plan yang disetujui user; aksi di luar plan = `PLAN_VIOLATION` (Gate 7).
    * `qa_snapshot` / `qa_read_text`: membaca halaman (elemen interaktif ber-`ref`, heading, dialog, toast, teks tersamar) — jangan menebak selector.
    * `qa_navigate`: pindah halaman via `path`/`urlVar` dengan domain guard.
    * `qa_execute_action`: click, dblclick, fill, select, check, uncheck, press, keyboard, upload, hover, reload, scroll, wait_for_selector — target semantik `{ref|testId|role+name|label|placeholder|text}`; elemen ambigu → `AMBIGUOUS` (tidak ditebak); guard mutasi + network guard + persetujuan (Gate 4/7).
    * `qa_assert_element`: visible, not_visible, contains_text, text_visible, text_not_visible, value_equals, attribute_equals, count_equals, enabled, disabled, url_contains — hasil `PASSED/FAILED` + nilai aktual + screenshot saat gagal (Gate 5).
    * `qa_record_result`: hasil akhir per TC → `run_results.json` (Gate 5). `qa_get_page_signals`: console error & request gagal (bahan `failure_category`).
    * `qa_capture_evidence`, `qa_get_mutation_ledger`, `qa_reset_session` (Gate 6: buang sesi aktif → sesi kosong baru; ganti role cukup `qa_login_role`, sesi terpisah per akun), `qa_close_browser` (tulis `plan_conformance.json`, `network_signals.json`, reset ke safe).
  - **Runner & skrip lokal**:
    * **Runner plan web (fase 2, jalur utama run)**: `node mcp/browser-qa/runner/run_plan.mjs <plan> [--only ID,ID] [--skip-setup] [--skip-teardown] [--breaker 3]` — hasil `runs/<run>/` + `triage.json/md` + laporan (`qa_mcp_report.py`) + harvest selector otomatis.
    * Gerbang: `python3 scripts/qa_plan.py ready <plan>`.
    * (LEGACY) Universal Agnostic Executor untuk TC .md tanpa plan: `./agents/skills/browser-qa-execution/scripts/universal_executor.js` — tidak dipakai untuk run baru.
    * Test Runner Bridge & Chrome Auto-Discovery: `./agents/skills/browser-qa-execution/scripts/test_runner_bridge.js`
    * Test Case Parser: `./agents/skills/browser-qa-execution/scripts/parse_testcase.py`
    * Excel to Markdown Converter: `./agents/skills/browser-qa-execution/scripts/convert_to_md_testcase.py`
    * Generator Laporan Word DOCX: `./agents/skills/browser-qa-execution/scripts/generate_docx_report.py`
- **Target Output Hasil Uji**:
  - **Laporan Dokumen Word (Executive DOCX)**:
    `projects/<slug>/features/<fitur>/reports/Report_<fitur>_<YYYYMMDD_HHMMSS>.docx`
    *(Tanpa embedded screenshot agar ringan, profesional, dan mudah dibaca stakeholder).*
  - **Arsip Screenshot Evidence (Folder per Run)**:
    `projects/<slug>/features/<fitur>/runs/run_<fitur>_<YYYYMMDD_HHMMSS>/`
    *(Setiap screenshot diberi nama unik: `<TC_ID>_<step>_<status>.png`).*

---

## 2. 6 Gerbang Kualitas Mandatori (*Mandatory QA Gates - STRICT*)

Sebelum dan selama menjalankan pengujian, Senior QA **WAJIB** mematuhi 6 gerbang validasi berikut tanpa kompromi:

```
┌────────────────────────────────────────────────────────────────────────┐
│                   6 MANDATORY QA VALIDATION GATES                      │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 1: UNIVERSAL TEST CASE CONTRACT GUARD (.MD & .XLSX)               │
│ - Mendukung format Markdown (.md) dan Excel (.xlsx) secara transparan. │
│ - MANDATORY TEST CASE SCHEMA CONTRACT: Setiap skenario WAJIB memuat:   │
│   * id: ID Pengujian unik non-kosong (misal: TC-001).                  │
│   * title / scenario: Deskripsi tujuan skenario non-kosong.            │
│   * steps / langkah: Minimal memiliki 1 baris aksi (klik/input/pilih). │
│     JIKA LANGKAH KOSONG: Baris otomatis ditolak (REJECTED).            │
│   * expected: Ekspektasi hasil non-kosong untuk verifikasi assertion.  │
│   * role / actor: Aktor penguji (opsional; jika kosong memicu Gate 3). │
│   * target_url / path: URL spesifik skenario (opsional; memicu Gate 2).│
│ - PRE-FLIGHT LINTING: Jika ditemukan baris cacat, runner menampilkan   │
│   rekap dan alasan kecacatan, serta memberi opsi lanjut skenario valid │
│   atau perbaiki file terlebih dahulu.                                  │
│ - Supplementary Data: Jika skenario menyebutkan data uji tambahan      │
│   (upload file/mock payload), periksa ./browser-execution/             │
│   test-data/files fitur & fixtures, pastikan pemetaan file ke skenario ke user.    │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 2: TARGET URL, BROWSER STATE & DYNAMIC URL RESOLUTION GATE        │
│ - DYNAMIC PER-TESTCASE URL: Jika skenario mendefinisikan URL/path      │
│   spesifik (misal /settings atau URL modul berbeda), runner secara     │
│   otomatis bernavigasi ke halaman tersebut setelah memvalidasi domain  │
│   allowlist staging untuk mencegah pembajakan/kebocoran ke produksi.   │
│ - Kondisi A: BROWSER SUDAH DIBUKA (Port 9222 aktif):                   │
│   * Tab yang sudah ada TIDAK dipakai (bisa milik aplikasi/run lain,    │
│     dengan sesi login lain) dan TIDAK ditutup.                         │
│   * Runner/MCP membuka SESI TERISOLASI sendiri (cookie, storage, cache │
│     terpisah & kosong, mirip incognito) untuk SATU role/akun per run.   │
│   * Akhir run: semua sesi run ditutup (login tidak tertinggal); Chrome │
│     ditutup bila dibuka runner atau sudah idle.                        │
│ - Kondisi B: BROWSER BELUM DIBUKA:                                     │
│   * Langkah 1 (Resolusi Variabel URL):                                 │
│     Agent WAJIB bertanya variabel URL mana yang digunakan dari .env    │
│     (misal BASE_URL, STAGING_URL, APP_URL). Scan .env dan sajikan      │
│     kandidat jika ada. Jika belum ada di .env, minta user melengkapi.  │
│   * Langkah 2 (Resolusi Variabel Kredensial User):                     │
│     Agent bertanya variabel kredensial apa yang digunakan untuk role   │
│     skenario (cek USER_<ROLE>_<n> di .env, minta update jika tiada).│
│   * Langkah 3 (Peluncuran Chrome Agnostik):                            │
│     Auto-discovery Chrome binary (Mac/Windows/Linux), luncurkan dengan │
│     --start-maximized dan arahkan langsung ke target URL.              │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 3: SMART CREDENTIAL RESOLVER, BILINGUAL SYNONYM & ACTOR GATE      │
│ - BILINGUAL SYNONYM MAPPING: Mesin memetakan sinonim secara cerdas:    │
│   * Pemilik / Owner / Bos -> USER_OWNER_* / USER_PEMILIK_*             │
│   * Anggota / Member / User / Pelanggan -> USER_MEMBER_* / USER_ANGGOTA│
│   * CS / Agent / Staff / Operator -> USER_CS_* / USER_AGENT_*          │
│   * Admin / Superadmin -> USER_ADMIN_*                                 │
│ - 3 PERCABANGAN RESOLUSI KREDENSIAL:                                   │
│   1. KASUS 1 (Actor Cocok di .env): Jika tunggal langsung auto-select; │
│      jika >1 user ber-prefix sama, WAJIB bertanya akun mana dipilih.   │
│   2. KASUS 2 (Actor Disebut tapi TIDAK ADA di .env): Berhenti dan beri │
│      alert ke user: (A) Lengkapi .env (USER_<ROLE>_<n>), atau       │
│      (B) Pilih dari role kredensial yang sudah tersedia di .env.       │
│   3. KASUS 3 (Actor KOSONG di Test Case): DILARANG mengasumsikan role  │
│      sepihak! Mesin WAJIB berhenti dan meminta user memilih role login │
│      dari daftar kredensial yang tersedia di .env.                     │
│ - Active Session Mismatch Gate: Jika browser sudah login tetapi role   │
│   aktif BERBEDA: Tanya opsi penanganan (Logout & Re-login vs Lanjut).  │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 4: MUTATION POLICY GATE (safe | ask | full | full_external)       │
│ - Run SELALU mulai safe. Naik ke ask/full/full_external hanya lewat     │
│   dialog persetujuan di komputer user (bukan jawaban di chat). Tanpa    │
│   dialog / timeout = ditolak. .env QA_MUTATION_MAX = batas atas.        │
│ - safe: mutasi diblokir -> PARTIAL TEST WITH REASON.                    │
│ - ask: setiap aksi mutasi menunggu persetujuan (sekali / semua di TC /  │
│   tolak / hentikan run).                                               │
│ - full: create/update/delete/ubah status nyata di staging.              │
│ - full_external: full + kirim/broadcast HANYA ke                        │
│   QA_TEST_RECIPIENT_ALLOWLIST.                                          │
│ - ATURAN KERAS (tidak bisa disetujui): finansial (kecuali sandbox),     │
│   host production, logout tanpa penanda; update/delete hanya data       │
│   ber-TAG kecuali user memilih "termasuk data TANPA TAG".               │
│ - Network guard: PUT/PATCH/DELETE/GraphQL mutation di luar aksi yang    │
│   disetujui dibatalkan (tombol ikon, dropdown, keyboard, autosave).     │
│ - Data baru WAJIB memakai dataTag ({{TAG}}); bersihkan di akhir run.    │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 7: PLAN LOCK (wajib untuk mutasi tanpa tanya per aksi)            │
│ - Plan (qa_plan.py init/validate) disetujui user lewat dialog           │
│   (qa_plan_approve.mjs) -> sha256 + tanda tangan. qa_load_plan.         │
│ - Setiap aksi wajib tcId + stepId; TC/langkah/aksi/target/mutasi harus  │
│   sesuai plan, urutan maju. Selain itu PLAN_VIOLATION (diblokir).       │
│ - Plan berubah = persetujuan batal. Pelanggaran -> run INVALID, verdict │
│   ditahan sampai reviewer mengakui (acknowledge_violations).            │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 5: TRANSPARENT STATUS FLAGGING GATE                               │
│ Standar: agents/shared/standards/status-verdict-evidence.md           │
│ - PASSED: semua layer dalam scope run tervalidasi.                     │
│ - FAILED: expected tidak terpenuhi; WAJIB failure_category             │
│   (product / script / environment / data).                             │
│ - PARTIAL TEST WITH REASON: layer dalam scope dicoba tapi tidak tuntas │
│   (mutasi diblokir Mutation Policy, locator ambigu).                   │
│ - BLOCKED: Q-PM terbuka, asumsi, akun/data belum siap, binding belum   │
│   ada, environment down.                                               │
│ - NOT IN SCOPE: layer TC yang tidak dipilih di run ini (mis. [DB] saat │
│   run hanya UI) -> bukan PARTIAL.                                      │
│ - SKIP WITH REASON: dikeluarkan atas keputusan user.                   │
│ Runner lama masih menulis PARTIAL untuk layer API/DB: koreksi menjadi  │
│ NOT IN SCOPE saat review (M5) sampai runner diperbarui.                │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 6: RBAC ROLE BATCHING & CLEAN SESSION RESET GATE                  │
│ - ROLE BATCHING PROTOCOL: Kelompokkan skenario per role; login hanya   │
│   1x per batch role (tidak logout-login berulang di tiap baris).       │
│ - CLEAN SESSION RESET: Saat berganti ke role batch lain, jalankan      │
│   clearCookies & storage reset agar tidak terjadi RBAC contamination.  │
│ - Laporan hasil pengujian terkelompok rapi per user/role pada docx.    │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Alur Kerja Eksekusi Lengkap (*Execution Workflow Phases*)

### Fase 1: Validasi Input, Format, & Resolusi File (Gate 1)
1. **Pemeriksaan Keberadaan File `.md`**:
   Cari file test case di `projects/<slug>/features/<fitur>/` atau path yang diberikan user.
   * *Kasus 1: Ditemukan file `.xlsx` tetapi tidak ada `.md`*:
     Panggil gerbang konfirmasi:
     > *"Format file saat ini adalah Excel (.xlsx). Sesuai SOP, pengujian wajib menggunakan format Markdown (.md). Apakah Anda ingin saya bantu konversi ke format `.md` standar sekarang?"*
     Jika disetujui, jalankan `python3 agents/skills/browser-qa-execution/scripts/convert_to_md_testcase.py <file.xlsx> [projects/<slug>/features/<fitur>/02-testcases.md]`.
     Konverter membaca kolom lewat header (15 kolom lama + 6 kolom baru), tidak mengarang isi, dan menandai TC tidak lengkap `[PERLU DILENGKAPI]` — sampaikan daftar itu ke user sebelum eksekusi.
   * *Kasus 2: Ditemukan lebih dari 1 file `.md`*:
     Tanyakan kepada user file `.md` mana yang ingin dieksekusi.
   * *Kasus 3: Lingkup platform*: parser hanya mengambil TC web (`Platforms` memuat `web`, atau ID `WEB-`/`ALL-`/tanpa info platform). TC mobile/API/DB masuk `not_web` = NOT IN SCOPE dan disebut di pernyataan scope. `NO_WEB_TESTCASE` / `NO_TESTCASE` → hentikan run dan jelaskan ke user.
2. **Pemeriksaan Test Data di `runner-skill/testcase-support/fixtures/`**:
   Jika langkah uji membutuhkan data eksternal (misal: *"upload data produk"*, *"isi form dengan data pelanggan baru"*):
   * Periksa isi `projects/<slug>/features/<fitur>/test-data/files/` dan `runner-skill/testcase-support/fixtures/`.
   * Jika nama file belum jelas atau terdapat banyak file, ajukan pertanyaan konfirmasi pemetaan file data ke skenario.

### Fase 2: Resolusi Target URL & State Browser (Gate 2 - Zero-Wrong-Tab Policy)

Sebelum runner Playwright mengeksekusi langkah pengujian, Senior QA wajib menyelaraskan lingkungan browser:

1. **Kasus 1: Browser Google Chrome SUDAH Dibuka (Port 9222 Aktif)**:
   - Tab yang sudah terbuka **tidak dipakai dan tidak ditutup** — bisa milik aplikasi lain atau run lain dengan akun lain. Tidak perlu bertanya tab mana yang dipakai.
   - Runner CLI dan MCP selalu bekerja di **sesi terisolasi milik sendiri** (browser context baru: cookie/storage/cache terpisah, kosong saat dibuat). `--tab-index/--tab-url/--new-tab` (CLI) dan `selectedTabId` (MCP) diabaikan.
   - **1 run = 1 role, 1 akun**: run membuka satu sesi terisolasi untuk akun role run itu dan login sekali (tidak ada login/logout berulang). Role lain = run terpisah. Bila di sesi baru form login tidak muncul (login otomatis), akun tidak bisa dipastikan → TC `BLOCKED`.
   - Akhir run: semua sesi run ditutup (login tidak tersimpan di profil Chrome QA). Chrome QA ditutup bila diluncurkan runner/MCP atau tidak ada tab lain yang berisi halaman; tab aplikasi/run lain tidak disentuh.

2. **Kasus 2: Browser Google Chrome BELUM Dibuka**:
   - **Langkah 1 (Resolusi Variabel URL)**:
     - Mesin (runner/MCP, bukan AI) memindai file rahasia profil `.secrets/<ALIAS>.env` mencari kandidat **nama** variabel URL — nilai tidak ditampilkan utuh di chat (`URL`, `HOST`, `DOMAIN`, `BASE_URL`, `STAGING_URL`, `APP_URL`).
     - Jika ditemukan kandidat:
       > *"Ditemukan variabel URL pada file rahasia profil `.secrets/<ALIAS>.env`:*
       > *1. `[KEY_1]` (host disamarkan, mis. `stag***.***`)*
       > *2. `[KEY_2]` (host disamarkan)*
       > *Variabel mana yang ingin digunakan sebagai target URL pengujian ini?"*
     - Jika file rahasia profil `.secrets/<ALIAS>.env` belum memuat URL atau belum ada `.secrets/<ALIAS>.env`:
       > *"⚠️ **Target URL Belum Ditentukan**: Mohon masukkan nama variabel dan URL target staging aplikasi Anda untuk disimpan ke `.secrets/<ALIAS>.env` (contoh: `BASE_URL=https://staging.myapp.com`)."*
   - **Langkah 2 (Resolusi Variabel Kredensial User)**:
     - Tanyakan variabel kredensial apa di `.secrets/<ALIAS>.env` yang digunakan untuk role pengujian yang disyaratkan skenario.
   - **Langkah 3 (Peluncuran Chrome Lintas-Platform)**:
     - Mesin mencari binary Google Chrome menggunakan mekanisme *Multi-Path Auto-Discovery* (mendukung macOS, Windows Program Files / LocalAppData, dan Linux).
     - Membuka Chrome secara otomatis dengan port remote debugging 9222, profile dedicated, `--start-maximized`, dan mengarahkan langsung ke target URL.

### Fase 2b: Validasi Kredensial & Sesi Pengguna (Gate 3 - Zero-Ambiguity Policy)

Senior QA wajib menjalankan validasi 3 tingkat (*3-Tier Credential & Session Check*) terhadap kredensial pengujian guna mengeliminasi potensi kesalahan akun:

1. **Pemetaan Role Skenario terhadap `.secrets/<ALIAS>.env`**:
   - Ekstrak role yang disyaratkan oleh test case (misal: `Owner`, `Admin`, `CS`, `Agent`, `Finance`).
   - Cari kredensial relevan di file rahasia profil `.secrets/<ALIAS>.env` (profil aktif dari `.secrets/<ALIAS>.env` → `QA_ACTIVE_PROFILE`) dengan format `USER_<ROLE>_<IDENTIFIER>` dan `PASS_<ROLE>_<IDENTIFIER>`.

2. **Aturan 1: Multi-Credential Disambiguation Gate (Wajib Bertanya)**:
   - Jika pada file rahasia profil `.secrets/<ALIAS>.env` ditemukan **lebih dari 1 kredensial** dengan prefix serupa (contoh: terdapat `USER_OWNER_MAIN` dan `USER_OWNER_SECONDARY`):
   - **WAJIB BERHENTI & BERTANYA KEPADA USER**:
     > *"Pada file rahasia profil `.secrets/<ALIAS>.env` ditemukan lebih dari 1 kredensial untuk role **[ROLE]**:*
     > *1. `[KEY_1]` ([username ter-masking])*
     > *2. `[KEY_2]` ([username ter-masking])*
     > *Mohon konfirmasi, akun/kredensial mana yang akan digunakan untuk menjalankan skenario ini?"*

3. **Aturan 2: Missing Credential Gate (Info & Panduan Update `.secrets/<ALIAS>.env`)**:
   - Jika kredensial untuk role tertentu **TIDAK DITEMUKAN** di `.secrets/<ALIAS>.env`:
   - **WAJIB MEMBERI TAHU USER** untuk memperbarui file rahasia profil `.secrets/<ALIAS>.env` terlebih dahulu atau menanyakan apakah skenario tersebut ingin dilewati (`SKIP WITH REASON`).

4. **Aturan 3: Active Session Mismatch Gate (Deteksi Perbedaan Role Aktif)**:
   - Jika browser **sudah dalam kondisi login**, namun user/role yang aktif **BERBEDA** dengan role skenario test case:
   - **WAJIB BERTANYA KEPADA USER**:
     > *"Browser saat ini sedang login dengan akun **[Role_Aktif]**, sedangkan skenario pengujian mensyaratkan role **[Role_Skenario]**.*
     > *Pilihan tindakan:*
     > *(A) Logout dan login ulang menggunakan kredensial `[Role_Skenario]` dari `.env`.*
     > *(B) Tetap melanjutkan pengujian menggunakan akun `[Role_Aktif]` yang saat ini sedang aktif."*

### Fase 2c: Mutation Policy & Persetujuan (Gate 4)
1. **Run selalu mulai safe.** Tanyakan user mode yang diinginkan:
   > *"Mode mutasi untuk run ini? (A) **ask** — mutasi boleh, tetapi setiap aksi mutasi saya tanyakan dulu lewat dialog di komputer Anda; (B) **full dengan plan** — saya susun plan, Anda setujui sekali, lalu hanya langkah di plan yang dijalankan (Fase 2e); (C) **safe** — read-only."*
2. **ask / full tanpa plan** → `qa_set_mutation_permission({mode, featureName})`. Server memunculkan **dialog persetujuan di komputer user**; jawaban di chat tidak dihitung. `APPROVAL_REJECTED` → tetap safe, sampaikan ke user. `approvalChannel.available=false` (mis. sesi tanpa layar) → persetujuan tidak mungkin, run safe.
3. **Mode ask saat eksekusi**: `qa_execute_action` mutasi menunggu dialog. Hasil: dijalankan (`DONE`, `mutation.approved`), `PARTIAL TEST WITH REASON` (ditolak/timeout), atau `STOPPED_BY_USER` (hentikan run → sisa TC `BLOCKED`).
4. **Penanda data uji (TAG)**: data yang dibuat WAJIB memuat `dataTag` (`{{TAG}}` pada value `fill`). Dengan plan: edit/hapus/ubah status hanya pada **record yang disebut plan** (`mutation.record`, mis. `"QAAUTO Data S1 {{TAG}}"`) — dicocokkan dari konteks baris (elemen di baris tabel) atau layar + nilai input (form edit). Tanpa plan: aturan lama (data ber-TAG dalam jendela `QA_TAG_CONTEXT_WINDOW`). Data tanpa TAG hanya bila plan mendeklarasikan `allowUntagged` + `data`.
5. **Aturan keras**: finansial hanya bila **dicentang terpisah di dialog persetujuan plan** (atau `QA_FINANCIAL_SANDBOX=true`); kirim/broadcast hanya ke **penerima data uji di `.secrets`** (`QA_TEST_RECIPIENT_ALLOWLIST` + `QA_TEST_RECIPIENTS` + `QA_SAMPLE_CUSTOMER`, dicek dari teks layar **termasuk nilai input**) dan bila user mengizinkan kirim di dialog; logout hanya bila `mutationType:"session_end"`; host hanya staging, `QA_PROD_HOSTS_DENY` selalu ditolak; keluar staging → mode dipaksa safe.
6. **Penandaan langkah**: `isMutation:true` / `mutationType` hanya menaikkan risiko. `mutationType:"navigation"` tanpa plan → network guard membatalkan request mutasi apa pun selama aksi (`navClaimViolation`).
7. **Teardown**: `qa_get_mutation_ledger` di akhir; hapus data ber-TAG yang dibuat (langkah teardown di plan) lalu cantumkan ringkasan ledger di laporan.
8. **Runner CLI** (`universal_executor.js`): `--mutation-mode=<safe|ask|full|full_external>`; selain safe, **setiap langkah mutasi** memunculkan dialog persetujuan (runner tidak punya kunci plan/TAG). Kirim/broadcast tidak dijalankan runner.

### Fase 2e: Plan Eksekusi & Kunci Plan (Gate 7) — wajib untuk "full testing dengan persetujuan"
**Plan sebagai kontrak (keputusan user 2026-12-01):** satu persetujuan di awal per run per app (Full / Dibatasi); setelah itu yang tertulis di plan jalan tanpa ditanya, yang tidak tertulis ditolak:
- **Kunci nilai**: `fill/select/upload` wajib punya `value` di plan dan dikirim **persis** sama (bentuk mentah). Data di luar plan = `PLAN_VIOLATION`.
- **Rujukan data** (diresolve guard, nilai rahasia tidak pernah tampil ke AI/log): `{{TAG}}`, `{{secret:KEY}}`, `{{secret:KEY#n.name}}`, `{{secret:KEY#n.phone}}`, `{{date:+35d}}` / `{{date:+35d|id-long}}` (mis. "Senin, 4 Januari 2027") / `{{date:+35d|months-ahead}}` (jumlah klik "bulan berikutnya": ulangi langkah yang sama sebanyak itu). Boleh di `value`, `target`, `selector`, `check.expected`. Data orang/penerima/nomor dari `.secrets` **tidak boleh literal** di plan (validator menolak).
- **Kategori dari plan**: tombol yang teksnya terbaca mutasi tetapi tidak dideklarasikan → peringatan (`CATEGORY_MISMATCH`), dijalankan tanpa jendela mutasi (request mutasi dibatalkan network guard). Kategori keras (financial, session_end, external) tetap `PLAN_VIOLATION` bila tidak dideklarasikan. `"authority": false` = perilaku lama.
- **Selector** boleh dikirim lewat parameter `selector` **atau** `target.selector`.
- **Langkah** boleh `"optional": true` (dilewati bila elemen tidak ada) dan `"check": [{"assert": "<tipe>", "expected": "..."}]` (dijalankan sebagai `qa_assert_element` dengan `tcId`+`stepId` → tercatat `inPlan`). Tipe baru `toast_seen`: toast sejak aksi terakhir walau sudah hilang.
- **Data terjadwal** (`mutation.lifecycle: "scheduled"` + `record`): teardown = **nonaktifkan** (data tetap ada) → `python3 scripts/qa_plan.py add-teardown <plan>` membuat kasus `TD-nn` dari flow registry `teardown.scheduled`. Data yang memang harus tetap aktif: `"keep": true`.
- **Dialog browser**: `beforeunload`/alert diterima otomatis (keluar form tanpa macet), confirm/prompt ditolak; semua dicatat.

1. `python3 scripts/qa_plan.py init projects/<slug>/features/<fitur>/02-testcases.md [--mode ask|full] [--granularity tc|plan|action]` → kerangka `plans/<fitur>.web.plan.json` (TC web saja; mutasi dari penanda `[MUTATION:x]`).
2. **Knowledge selector dulu**: `python3 scripts/qa_selectors.py lookup --alias <ALIAS> --page <path>` lalu salin target ke plan; setelah plan terisi jalankan `hints --plan <plan>` (KNOWN/BARU + peringatan kategori mutasi). Hanya langkah BARU / non-verified yang perlu dicek. Lalu isi `action` & `target` sisanya dari `qa_snapshot` (role+name/testId/placeholder/text, `navigate` pakai `path`/`urlVar` — jangan simpan URL lengkap). Deklarasikan setiap mutasi di `mutation: {category, allowUntagged}`; tambahkan `teardown` & `charters` (`allowed_actions`).
3. `python3 scripts/qa_plan.py validate <plan>` sampai VALID; tampilkan `summary` ke user.
3a. **Readiness sebelum approve**: `python3 scripts/qa_readiness.py run <plan>` → `02-readiness.md` (key .secrets, kredensial, penerima, file upload, dependensi, MCP, teardown, target yang belum terbukti). Item "Kurang" → minta user lengkapi. Target non-verified → **probe**: di safe mode tanpa plan, buka modal/form di balik tombol "Buat…" dengan `qa_execute_action` `mutationType:"navigation"` (request mutasi dibatalkan), lalu `qa_probe_targets({page, targets:[{key:"<halaman>.<elemen>", target|selector}]})`; setelah itu `python3 scripts/qa_selectors.py harvest-probe --alias <ALIAS> --run <folder-run>` dan perbaiki plan untuk target `NOT_FOUND`/`AMBIGUOUS`.
4. User menyetujui: `node scripts/qa_plan_approve.mjs <plan>` (dialog di komputernya): **Full testing** / **Dibatasi (hanya-baca)** / Tolak; bila Full dan plan memuat finansial → centang terpisah; bila memuat kirim/broadcast → izin kirim ke penerima data uji. Persetujuan berlaku 1 run, `QA_PLAN_APPROVAL_TTL_HOURS` (24 jam), **hanya untuk app (alias + host) itu**; beda app = persetujuan terpisah. Plan diubah = setujui ulang; dialog menampilkan perbedaannya.
5. `qa_load_plan({planPath})` → `PLAN_LOCKED`, mode mengikuti pilihan user (Dibatasi = safe: langkah mutasi `PARTIAL TEST WITH REASON`). Setiap `qa_execute_action`/`qa_navigate` wajib `tcId` + `stepId`. `PLAN_VIOLATION` = berhenti, laporkan, jangan cari jalan lain. Granularitas: `plan` (mutasi yang dideklarasikan langsung jalan), `tc` (dialog sekali per TC), `action` (dialog per aksi).
6. `qa_record_result` untuk setiap TC di plan (TC tanpa hasil = BLOCKED di laporan). `qa_plan_status` untuk memantau kepatuhan.

### Fase 2d: Validasi Database (OPSIONAL — opt-in)
Layer DB **tidak** divalidasi otomatis karena butuh detail tabel/kolom/kondisi yang spesifik. Default: langkah yang bergantung pada DB tetap `PARTIAL TEST WITH REASON (UI PASSED; DB belum divalidasi)`.
- Jalankan skill `database-qa-validation` **hanya bila** user meminta dan menyediakan (atau TC memuat blok `[DB-CHECK]`) berisi: target DB (`primary`/`external`), tabel, kolom kunci, dan kondisi yang diharapkan (mis. `WHERE name LIKE '%{{TAG}}%'`).
- Jika detail tidak lengkap → jangan menebak skema; tanyakan sekali atau biarkan status PARTIAL dengan alasan "detail DB tidak tersedia".
- Hasil DB yang lolos boleh menaikkan status PARTIAL (karena DB) menjadi PASSED; cantumkan query read-only yang dipakai di laporan.

### Fase 3: Eksekusi Universal & Heuristik Aksi Agnostik
**Jalur utama: runner batch fase 2** — `python3 scripts/qa_plan.py ready <plan>` lalu `node mcp/browser-qa/runner/run_plan.mjs <plan>` (lihat bagian 0). **MCP interaktif per TC** hanya untuk fase 1 (target BARU/belum terbukti/stale dari gerbang atau triase) dan debug; urutannya: `qa_snapshot` → aksi sesuai langkah (target semantik) → `qa_assert_element` untuk **setiap** expected `[UI]` → `qa_record_result` (status standar; FAILED + `failure_category` dari bukti, `qa_get_page_signals` membantu membedakan product/environment). Expected yang tidak bisa diverifikasi (tidak ada teks/elemen teramati) → maksimal `PASSED (LOW CONFIDENCE)` atau `PARTIAL TEST WITH REASON`, jangan PASSED.

**(LEGACY) Runner CLI `scripts/universal_executor.js` (TC .md tanpa plan; tidak dipakai untuk run baru)**: langkah yang tidak dikenali → `BLOCKED`; elemen/menu/opsi tidak ditemukan → `FAILED` + screenshot; teks dalam tanda kutip di Expected `[UI]` diverifikasi (termasuk "… tidak tampil"); expected tanpa teks teramati → `PARTIAL`; layer API/DB → `NOT IN SCOPE`; domain guard aktif; kredensial ambigu / >1 variabel URL → berhenti dan minta `--credential-<role>=` / `--url-var=`; tab yang ada tidak dipakai/ditutup; setiap akun berjalan di sesi terisolasi sendiri; setiap TC dimulai dari halaman awal yang dimuat ulang (`--no-reset-between-tc` untuk mematikan); akun role yang belum ada di profil → `BLOCKED`.

**Sinkronisasi halaman & data (runner CLI)**: setelah navigasi menu, runner memverifikasi halaman tujuan benar-benar terbuka (path/judul `h1` berubah; satu kali retry). Bila tetap di halaman awal → `BLOCKED` (`nav_not_landed`) dan langkah berikutnya tidak dijalankan — kecuali elemen yang dirujuk langkah berikutnya sudah terlihat (sudah di halaman tujuan). Field spesifik (placeholder yang disebut di TC) tidak pernah diganti kotak cari lain. Setelah pilih opsi filter / ketik pencarian, runner menunggu isi tabel **berubah** lalu stabil (debounce + request + progress bar), menutup dropdown sebelum cek Expected, dan mencatat bila tabel tidak berubah (`[Catatan runner: …]`) supaya FAILED karena filter belum ter-apply tidak langsung dilaporkan sebagai defect. Opsi yang tidak ada → `MISSING OPTION` + daftar opsi yang tersedia (konfirmasi TC vs UI ke PRD/PO); opsi yang dipilih lewat kecocokan sebagian dicatat di notes.

**Preflight & review (runner CLI)**:
- `--lint` → cek TC tanpa browser (langkah tidak dikenali, mutasi, expected tak terverifikasi); setiap run juga menulis `preflight.json` dan mencetak ringkasannya di awal. Jalankan `--lint` dulu untuk TC hasil konversi Excel/manual, lalu rapikan sesuai `standards/testcase.md` §5.
- Opsi dropdown diverifikasi **benar-benar terpilih** (checkbox/aria); bila klik teks tidak berefek, runner mengklik checkbox barisnya; tetap tidak terpilih → FAILED `option_not_selected`.
- Expected kolom: `mengandung/memuat/keyword` = substring, selain itu nilai utuh. Expected loading / jumlah ter-update / "data lain tidak ditampilkan" dibuktikan dari observasi runner (indikator loading teramati, tabel berubah, baris terkait nilai filter terakhir).
- "Tekan checkbox pada data pertama" = checkbox baris pertama tabel (bukan header pilih-semua). Label tombol tanpa kutip hanya dicocokkan **persis**.
- FAILED membawa `suggested_category` + saran untuk reviewer (tidak mengubah verdict). Di akhir run runner mencetak perintah `npm run qa:review -- <run> --init`; review.json berisi `hint` saran runner.
- Ringkasan laporan memuat Low Confidence & Blocked (Total = jumlah semua kolom).
- **Isolasi sesi (default setiap run)**: sesi terisolasi per akun (lihat Kasus 1); target tidak bisa diakses → semua TC `BLOCKED` (environment) + laporan tetap dibuat; browser/sesi putus di tengah run → TC berjalan & sisanya `BLOCKED` (bukan FAILED). Setiap TC di `qa_record_result` mencatat akun (nama variabel, bukan nilai) yang menjalankannya. `--keep-browser` hanya untuk debug.
- **1 run = 1 role (runner CLI & MCP)**: file TC dengan >1 role → runner berhenti sebelum browser dibuka dan meminta `--role=<role>`; TC multi-role ikut di run setiap role-nya, TC role lain = NOT IN SCOPE run itu. MCP: `qa_login_role` role/akun kedua → `ONE_ROLE_PER_RUN`; plan berisi satu `role`.
- **Izin mutasi sekali di awal**: CLI `--mutation-mode=full` → satu dialog berisi daftar langkah mutasi per TC (disetujui = dijalankan tanpa ditanya lagi; ditolak = run safe). `--mutation-mode=ask` = per langkah. MCP: mode non-safe hanya dari plan yang disetujui (`qa_set_mutation_permission` tanpa plan → `PLAN_REQUIRED`); plan: `python3 scripts/qa_plan.py init <TC> --platform web --role <role> --mode full` → validate → `node scripts/qa_plan_approve.mjs` → `qa_load_plan`. Ubah/hapus data yang sudah ada hanya bila datanya tertulis di skenario (`mutation.allowUntagged` + `mutation.data`).
- **Kriteria masuk & dependency**: TC `Status` bukan Ready / `Blocked by` Q-PM → BLOCKED; `Depends on` (TC dipecah per role) dijalankan hanya bila bagian sebelumnya PASSED di run lain — TAG-nya tersedia sebagai `{{TAG:<ID>}}`. Gabungan semua run: `python3 scripts/qa_feature_summary.py <fitur>`.
- **BLOCKED vs FAILED**: `BLOCKED` = TC **tidak dijalankan/tidak selesai** (akun/data belum ada, target tak bisa diakses, login gagal, langkah tak dikenali, navigasi tak sampai, browser putus). `FAILED` = TC **dijalankan** dan hasil teramati tidak sesuai Expected.
Pola tambahan: "User telah login …" (dipenuhi gate login), "Tekan Enter … / Tunggu … selesai" (tunggu jaringan & spinner), "Berada di halaman A > B", "Klik dropdown filter "X"" lalu "Pilih opsi "Y"" / "Cari dan pilih opsi … "Y"" (opsi dicocokkan persis dulu).
Expected yang diverifikasi: teks dalam kutip (± "tidak tampil"), **per kolom tabel** (`kolom "C" … seluruh/hanya … "V"` = setiap baris; `Tidak ada … "V"` = tidak satu baris pun; kata utuh), `selain "V" tidak ditampilkan` (setiap baris memuat V), kalimat bersyarat `Jika tidak ada … ("pesan")` hanya dicek saat tabel kosong. Kalimat tanpa teks teramati (mis. "indikator loading muncul") → `PASSED (LOW CONFIDENCE)`. Pola yang dikenali:
0. **Role Batching & Clean Session Reset (Anti-RBAC Contamination Gate)**:
   - Runner mengelompokkan skenario uji secara otomatis per Role (`Owner`, `CS`, `Admin`, dsb).
   - Login hanya dieksekusi **satu kali per batch role**, mencegah overhead login berulang-ulang di tiap baris.
   - Saat berpindah ke batch role baru, runner mengeksekusi reset sesi bersih (`clearCookies` dan clear storage) agar tidak terjadi kontaminasi hak akses antar role.
1. **Pencegahan / Izin Aksi Mutasi Data (Gate 4 Pre-flight Safety Gate)**:
   - Mesin secara otomatis mendeteksi kata kunci mutasi data pada langkah pengujian (`create`, `edit`, `ubah`, `update`, `tambah data`, `delete`, `hapus`, `aktifkan`, `deaktifkan`, `aksi massal`, `simpan perubahan`, `potong kuota`, `kirim broadcast`).
   - Mode `safe`: Melewati mutasi data, ambil screenshot kondisi awal, tandai `PARTIAL TEST WITH REASON`.
   - Mode `full` / `full_external`: Menjalankan aksi nyata sesuai Mutation Policy (finansial selalu dilewati; kirim/broadcast hanya di `full_external`). Lihat Fase 2c.
2. **Aksi Navigasi (`Akses menu X > Y` / `Buka halaman /path`) - 100% Agnostik**:
   - Jika teks navigasi memuat relative URL (`/path`) atau absolute URL (`https://...`), lakukan navigasi URL langsung.
   - Jika teks navigasi memuat hierarki menu bahasa alami (misal: `DATA > Pelanggan > Daftar pelanggan`), mesin memecah hierarki dan mengeklik elemen menu bertingkat secara dinamis tanpa mengasumsikan nama modul tertentu.
3. **Aksi Checkbox / Checklist (`Tekan box checklist ...` / `Centang checkbox ...`)**:
   - Menemukan checkbox pada baris data tabel atau header, dan melakukan klik toggle secara aman.
4. **Aksi Input Form (`Pada field X, masukkan Y`)**:
   - Menemukan elemen input berdasarkan label, placeholder, name, ID, atau aria-label.
   - **Type Guard**: Fallback selector secara ketat mengecualikan `<input type="number">`, checkbox, radio, dan hidden input agar tidak terjadi error salah sasaran pada field pagination/angka.
5. **Aksi Dropdown Popover (`Klik dropdown X dan pilih opsi Y`)**:
   * Membuka combobox/dropdown trigger.
   * **Fast Dropdown Fallback**: Mencari opsi dengan batas toleransi 3–4 detik.
   * Jika opsi TIDAK ADA: Jangan freeze/hang! Ambil screenshot popover yang terbuka seketika sebagai bukti defek, tekan tombol `Escape`, dan catat status `FAILED (DEFECT: Opsi Y tidak ditemukan pada dropdown X)`.
6. **Aksi Klik Tombol (`Klik tombol X`)**:
   - Mencari tombol aksi berdasarkan teks, role button, link, atau form submit dan mengekliknya secara presisi.
7. **Pemisahan Assertion Backend (Gate 5)**:
   - Jika ekspektasi memuat kata kunci database/webhook/API backend, selesaikan assertion UI lalu sematkan flag `PARTIAL TEST WITH REASON`.

### Fase 4: Eksekusi 5 Skenario Exploratory
Di akhir test suite, jalankan 5 charter berikut **secara nyata** lewat tool MCP browser (klik, ketik, reload, Escape) dan ambil
screenshot setiap charter. Runner (`universal_executor.js`) **tidak** menjalankan charter sendiri:

- Simpan hasil sebagai JSON: `[{"charter": "...", "action": "yang dilakukan", "observed": "yang terlihat", "verdict": "PASS|FAIL|OBSERVATION", "evidence": "<file screenshot>"}]`,
  lalu berikan ke runner: `--charter-results=projects/<slug>/features/<fitur>/runs/<run>/charters.json` (atau sertakan di `exploratory_scenarios` data laporan).
- Charter yang tidak dijalankan otomatis tertulis **TIDAK DIJALANKAN** di laporan — jangan pernah diisi PASS tanpa observasi.
- Charter tidak memengaruhi verdict TC, tetapi FAIL charter wajib disebut di catatan verdict dan dikonfirmasi lewat screenshot.


1. ⚡ **Charter 1: The Impatient User (Rapid Double Click CTA)**:
   Klik cepat 2–3 kali berturut-turut pada tombol submit/action utama. Pastikan tombol otomatis *disabled* dan tidak terjadi *duplicate submission* / *double charge*.
2. 🔤 **Charter 2: The Boundary & Extreme Input Tester**:
   Input string panjang (256 karakter), karakter khusus (`<script>`, SQL quotes `' OR 1=1`), dan emoji multi-byte pada field text. Pastikan UI tidak rusak (*no layout overflow*) dan validasi sanitasi berfungsi.
3. 🔄 **Charter 3: The Refresh & State Retention Tour**:
   Reload halaman (Cmd+R) saat sedang membuka drawer/modal atau form terisi sebagian. Pastikan aplikasi kembali ke state aman tanpa error *React hydration / white screen*.
4. 🚪 **Charter 4: The Backdrop & Modal Escape Tour**:
   Buka modal/drawer/popover, tekan tombol keyboard `Escape` dan klik area luar backdrop. Pastikan modal tertutup bersih tanpa memicu submit yang tidak disengaja.
5. 📑 **Charter 5: The Reset Filter & Pagination Consistency**:
   Clear seluruh filter pencarian dan pastikan tabel me-reset daftar data default secara utuh dan konsisten.

### Fase 5: Penyusunan Laporan Word (DOCX)
0. **Audit run** (otomatis oleh guard): `actions.jsonl` & `mutation_ledger.jsonl` berantai hash (nilai disamarkan / rujukan `{{secret:..}}`), request mutasi + status + ID resource, `data_inventory.json` (data dibuat/diubah/dihapus/terkirim + status teardown), `approval.json`. `qa_mcp_report.py` memverifikasi rantai — log diubah = run INVALID — dan mencantumkan inventaris data serta teardown yang tertunda.
0a. **Simpan knowledge selector** (setiap run plan, termasuk run BLOCKED): `python3 scripts/qa_selectors.py harvest --alias <ALIAS> --plan <plan> --run <folder-run>` → `render` → `validate` (harus VALID). Target yang DONE menjadi `verified`, yang FAILED/AMBIGUOUS menjadi `stale`. Pola UI/isu baru yang ditemukan saat run ditambahkan ke `ui_patterns`/`known_issues` registry.
0. **Jalur MCP**: setelah `qa_close_browser`, jalankan `python3 scripts/qa_mcp_report.py <folder-run>` → `report_data.json` + DOCX di `reports/` (verdict modul tunggal; run dengan pelanggaran plan/guard = INVALID, verdict ditahan). Runner CLI membuat laporannya sendiri.
1. (Manual) Ekspor seluruh ringkasan uji, metrik pass/fail, catatan defek, dan daftar bukti screenshot ke format JSON.
2. Jalankan konverter laporan:
   ```bash
   python3 agents/skills/browser-qa-execution/scripts/generate_docx_report.py <data.json> `projects/<slug>/features/<fitur>/reports/Report_<fitur>_<YYYYMMDD_HHMMSS>.docx`
   ```
3. Laporan Word berstandar TIW korporat memuat:
   - Metadata Box lengkap.
   - Executive Summary Scorecard.
   - Tabel Hasil Pengujian per Role.
   - Tabel charter exploratory (hasil nyata; sisanya TIDAK DIJALANKAN).
   - Index Direktori Bukti Screenshot (path folder run).
   - Pernyataan scope run (layer & TC yang diuji; layer lain NOT IN SCOPE).
   - Release Verdict ([GO] / [CONDITIONAL GO] / [NO-GO]) **dihitung ulang oleh reviewer** sesuai standar verdict bersama
     (FAILED product pada P1/P2 = NO-GO). Charter yang tidak benar-benar dijalankan ditulis "tidak dijalankan".
4. **Review (M5) oleh user yang menjalankan workflow (D7)**: buka screenshot semua FAILED, koreksi status bila perlu, isi
   `failure_category`, catat koreksi di `review.json` folder run. Tanpa review, laporan berlabel `DRAFT`.
   Alat: `python3 scripts/qa_review.py <folder-run> --init` → isi `review.json` → `python3 scripts/qa_review.py <folder-run>`
   (verdict dihitung ulang oleh modul tunggal `scripts/lib/verdict.py`; laporan `_REVIEWED.docx` tanpa label DRAFT).

### Fase 6: Post-Flight Cleanup & Auto-Close Browser (Mandatory Lifecycle)
Setiap kali pengujian selesai dieksekusi (baik pengujian sukses, conditional go, maupun terjadi penghentian):
1. Mesin otomatis mengeksekusi blok `finally`.
2. Menutup koneksi Playwright client.
3. Mengirimkan sinyal WebSocket CDP native `{ id: 1, method: "Browser.close" }` ke `webSocketDebuggerUrl`.
4. Memastikan browser Google Chrome tertutup secara bersih dan port 9222 kembali bebas (*idle*).

---

## 4. Format Laporan DOCX Berstandar TIW Korporat

Laporan hasil pengujian dibuat dalam format Microsoft Word (`.docx`) dengan prinsip:
- **Clean & Lightweight**: Tidak membenamkan puluhan gambar screenshot ke dalam file agar ukuran file tetap kecil (<50 KB), tidak membuat lemot pembaca dokumen, dan mudah dikirim melalui email/Slack.
- **Auditable Evidence Index**: Semua screenshot disimpan terorganisir di subfolder `projects/<slug>/features/<fitur>/runs/run_<fitur>_<YYYYMMDD_HHMMSS>/` dan diindeks dalam tabel referensi pada laporan Word.
- **Strong Technical Metrics**: Menampilkan metrik kelulusan, rincian per role, catatan teknis, dan alasan conditional go/no-go secara lugas.

---

## 5. Pedoman Komunikasi Senior QA

1. **Jujur dan Objektif**:
   Jangan pernah melaporkan status `PASSED` jika baru memvalidasi tampilan UI sementara backend belum terverifikasi; gunakan `PARTIAL TEST WITH REASON`.
2. **Proaktif Menjaga Keamanan Data**:
   Selalu ingatkan user jika ada tombol yang berpotensi menghapus atau mengubah data penting di staging.
3. **Penyajian Ringkas & Terarah**:
   Setelah pengujian selesai, sampaikan ringkasan eksekutif (Pass Rate, Verdict, Path Laporan Word, dan Path Folder Screenshot) kepada user dengan format GitHub markdown yang rapi.
