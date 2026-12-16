---
name: generate-testcase
description: >-
  Standard operating procedure for generating production-ready, comprehensive Master Test Case Suites
  (both structured 15-column Excel spreadsheets and automation-ready Gherkin/Markdown files) based on approved PRD analysis.
  Applies 3-Tier Coverage Matrix (Happy Path, Boundary/Systemic Edge Cases, Heuristic Exploratory Charters),
  Mandatory Adversarial Edge-Case Review (min 5 extreme candidates), Risk-Driven BVA Depth (3-value vs 2-value vs EP),
  Redundancy Prevention Rules, Triple-Layer Assertions (UI, API Contract, DB Persistence), and Universal Unique ID format for any platform.
  Activate when the user asks to generate, produce, or export detailed test cases from an approved PRD analysis.
---

# Universal Master Test Case Suite Skill (`generate-testcase`)

> [!IMPORTANT]
> **Kepatuhan Pondasi (wajib dibaca sebelum menjalankan skill ini):** `agents/shared/FOUNDATION.md` adalah acuan tertinggi; bila ada aturan di bawah yang bertentangan, Pondasi yang berlaku.
> - **Profil aktif:** jalankan `python3 scripts/qa_feature.py where` untuk mengetahui alias `<ALIAS>`; artefak fitur ada di `projects/<slug>/features/<fitur>/` (buat dengan `python3 scripts/qa_feature.py init <fitur>` bila belum ada). Bila fitur sudah punya `00-scope.md`, alias di file itu yang dipakai.
> - **Kerahasiaan:** nilai asli (URL, package, akun, DSN) hanya dibaca server/runner dari `.secrets/<ALIAS>.env`; AI tidak membuka file itu dan tidak menulis nama aplikasi, host, package, atau akun asli di artefak — pakai alias (`<ALIAS>`, `{{role:owner}}`, `db:main`).
> - **Kontrak TC:** `agents/shared/standards/testcase.md` — field `Covers`, `Platforms`, `Layers`, `Role` (`{{role:x}}`), `Blocked by`, `Test data` (`{{data.x}}`), `Capture`, langkah `[MUTATION:<jenis>]`, expected per layer berlabel sumber. Prioritas P1–P4 dari matriks risiko.
> - **Excel:** jangan menulis skrip ad-hoc; jalankan `python3 scripts/tc_export_xlsx.py projects/<slug>/features/<fitur>/02-testcases.md` (15 kolom lama + 6 kolom baru) lalu `--verify`.


Skill ini digunakan untuk mentransformasikan hasil analisis PRD (`01-analysis.md`) menjadi **Master Test Case Suite Berstandar Industri** yang komprehensif, terukur, siap eksekusi manual/evidence development, dan siap diotomasi oleh automation framework (Playwright, Cypress, Appium, Pytest, Robot Framework).

Tujuan utama: Menghasilkan test case dengan **Coverage 3-Dimensi**, **Mandatory Adversarial Edge-Case Review**, **Risk-Driven BVA Depth & Redundancy Prevention**, dan **Triple-Layer Assertions (UI + API Contract + Data Persistence)** yang bersifat universal untuk platform Web, Mobile Native, Backend API, maupun Microservices.

---

## 1. Direktori & Lokasi Berkas Dinamis (*File Architecture*)

- **Input Analisis PRD (SSOT)**: `projects/<slug>/features/<fitur>/01-analysis.md` (dihasilkan dari skill `prd-analyzer-business`).
- **Support & Knowledge Base**: `projects/<slug>/` (glossary, rbac) + `runner-skill/testcase-support/qa-learnings.md`
  - Template spreadsheet Excel acuan (15 kolom standar), template Markdown otomasi, dan `qa-learnings.md`.
- **UI & Interface Knowledge (Parallel 3-Tier Grounding)**:
  - **Tier 1 (Staging Live Reality)**: `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<timestamp>/` (mengacu pada app yang sesuai dan tanggal/timestamp terbaru).
  - **Tier 2 (Manual Screencaptures & Offline Knowledge)**: `projects/<slug>/knowledge/web/<surface>/` (tangkapan layar manual `.png`, `.jpg`, atau mockup offline).
  - **Mobile (TC `Platforms: android`)**: `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md` (nama layar, cara mencapai, jebakan, known issue) + `knowledge/mobile/live-analyzer/<package>/<ts>/` (hasil probe). Langkah TC mobile memakai nama layar/elemen dari knowledge ini — **bukan** hierarki menu web. Knowledge belum ada → minta probe read-only (`mcp/mobile-probe/`) atau tandai `Blocked by: binding mobile`.
  - **Tier 3 (PRD & TRD Text Grounding)**: Dokumen spesifikasi tertulis PRD/TRD.
- **Technical & API Contracts**: `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema) (OpenAPI, Postman, DB schema).
- **Target Output Test Cases**:
  1. **Master Spreadsheet Excel (Tahap 1)**: `projects/<slug>/features/<fitur>/02-testcases.xlsx`
  2. **Automation-Ready Markdown (Tahap 2)**: `projects/<slug>/features/<fitur>/02-testcases.md`

---

## 2. Model Cakupan Uji 3-Tier (3-Tier Test Coverage Engine)

Setiap fitur yang diuji **WAJIB** mencakup 3 tingkatan coverage pengujian berikut:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        3-TIER TEST COVERAGE MATRIX                     │
├────────────────────────────────────────────────────────────────────────┤
│  TIER 1: HAPPY PATH (Golden Business Journey)                          │
│  - End-to-end nominal user journey dari inisiasi hingga selesai       │
│  - Valid inputs, standard payment, default configuration               │
│  - Standard CRUD state lifecycles & authorized role access             │
├────────────────────────────────────────────────────────────────────────┤
│  TIER 2: BOUNDARY, SYSTEMIC & SECURITY EDGE CASES                      │
│  - Data Boundaries: Min-1, Min, Max, Max+1, UTF-8/Emoji, Precision    │
│  - Concurrency & Race: Double-click CTA, simultaneous multi-user edit  │
│  - Network & Resiliency: 3G throttling, 504 Timeout, offline reconnect │
│  - Security & RBAC: Direct URL access, IDOR/BOLA tampering, exp token │
├────────────────────────────────────────────────────────────────────────┤
│  TIER 3: EXPLORATORY TESTING CHARTERS (Heuristic Tours)                │
│  - The FedEx Tour: Melacak data melintasi event queue, 3rd party & DB  │
│  - The Saboteur / Chaos Tour: Injeksi payload rusak, abort di tengah   │
│  - The Impatient / Rushed User: Multi-tab, fast clicks, back-button loop│
│  - The Rogue / Security Tour: Privilege escalation & parameter mutate  │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Disiplin Desain Test ISTQB: BVA Depth & Redundancy Prevention

Untuk menjaga agar test suite tetap **tajam, berdaya uji tinggi, dan tidak membengkak secara sia-sia (lean & high ROI)**, terapkan disiplin berikut:

### 1. Risk-Driven BVA Depth (Kedalaman BVA Berbasis Level Risiko)
Kedalaman pengujian nilai batas (BVA) ditentukan secara langsung oleh tingkat risiko dari AC/modul terkait:

| Level Risiko | Kedalaman BVA | Titik Nilai yang Wajib Diuji |
| :--- | :--- | :--- |
| **Critical Risk** | **3-Value BVA** | $\text{Min}-1, \text{Min}, \text{Min}+1, \text{Max}-1, \text{Max}, \text{Max}+1$ |
| **High Risk** | **3-Value BVA** | $\text{Min}-1, \text{Min}, \text{Min}+1, \text{Max}-1, \text{Max}, \text{Max}+1$ |
| **Medium Risk** | **2-Value BVA** | $\text{Min}-1, \text{Min}, \text{Max}, \text{Max}+1$ |
| **Low Risk** | **EP Only** | 1 Valid Partition, 1 Invalid Partition (tanpa BVA kecuali diminta eksplisit) |

### 2. Aturan Pencegahan Redundansi (Redundancy Prevention Rules)
1. **BVA adalah bagian dari Partisi EP**: Nilai valid pada BVA (misal: $\text{Min}$ dan $\text{Max}$) sudah mencakup valid equivalence partition. Jangan membuat test case "Happy Path" terpisah jika nilai BVA valid sudah mengujinya.
2. **Kombinasi Validasi Multi-Field**: Gabungkan validasi form standar dalam 1 test case terstruktur jika logis, alih-alih membuat 10 test case terpisah untuk field kosong pada form yang sama.
3. **Pemberian Skor Prioritas (dari matriks risiko D5)**:
   - Risiko Critical $\longrightarrow$ `P1` · High $\longrightarrow$ `P2` · Medium $\longrightarrow$ `P3` · Low $\longrightarrow$ `P4`.
   - Di Excel kolom lama `priority` diisi otomatis: P1=Critical, P2=High, P3=Normal, P4=Low.

---

## 4. 🛑 Gerbang Wajib: Adversarial Edge-Case Review (Min. 5 Kandidat)

Sebelum menghasilkan berkas Excel dan Markdown final, Agent **WAJIB berperan skeptis/adversarial** untuk mencari celah yang berpotensi merusak integritas sistem atau luput dari dokumen PRD.

Agent **WAJIB merumuskan dan menyajikan minimal 5 kandidat Adversarial Edge Cases** kepada User dengan format:

| # | AC / Modul Terkait | Skenario Adversarial Edge Case | Mengapa Ini Kritis (Potensi Dampak Kegagalan) |
|---|---|---|---|
| 1 | Billing / Checkout | User klik Bayar bersamaan pada 2 tab browser berbeda dengan sisa saldo hanya cukup untuk 1 transaksi | Mencegah negative balance (saldo minus) |
| 2 | Pricing Engine | Injeksi angka desimal tak hingga / floating-point precision (contoh: Rp 99.99999) | Mencegah selisih pembulatan akuntansi pada mutasi DB |
| 3 | Order Lifecycle | Network timeout tepat saat third-party gateway memproses webhook sukses | Mencegah order berstatus pending selamanya (zombie order) |
| 4 | RBAC / Permission | User role Viewer melakukan direct POST request ke endpoint mutasi menggunakan session cookie yang valid | Mencegah privilege escalation / BOLA vulnerability |
| 5 | Data Lifecycle | Transaksi di-cancel saat status sudah berpindah ke fase In-Progress | Mencegah state invariant violation di DB |

> **Konfirmasi User**: User memilih nomor kandidat mana saja yang disetujui untuk dimasukkan ke dalam suite (`Semua`, `1, 2, 4`, atau `Lewati`). Kandidat yang disetujui akan diikutsertakan ke dalam Master Suite.

---

## 5. Standar Triple-Layer Assertions (AAA Pattern) & Strict Zero-Wild-Guess

Langkah pengetesan (`step_desc`) dan ekspektasi hasil (`expected_desc`) **WAJIB** mencakup verifikasi pada **3 Layer**:

| Layer Verifikasi | Target Verifikasi | Contoh Penulisan pada `expected_desc` |
| :--- | :--- | :--- |
| **Layer 1: Client / UI State** | Visual components, button states, toasts, modals, badges, responsive. | 1. Button CTA berubah menjadi `Disabled (Loading Spinner)`.<br>2. Modal form tertutup otomatis.<br>3. Muncul toast alert hijau: `"Data berhasil disimpan"`.<br>4. Status badge berubah menjadi `"Active"`. |
| **Layer 2: Network / API Contract** | HTTP status codes, payload contract schema, response time SLA. | 5. API request / Contract Service merespons dengan HTTP `201 Created` (atau jika endpoint belum ada spesifikasi resmi di `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema), gunakan **narasi pendekatan fungsional kontrak service**: `[Service/Contract] Pricing Engine memproses parameter user_id, category, country...`). |
| **Layer 3: DB / State Persistence** | Database tables, timestamps, audit logs, event bus triggers. | 7. Data tersimpan di tabel persistensi data dengan kolom `status = 'ACTIVE'` dan `created_at` berformat UTC.<br>8. Record baru terbentuk di log audit transaksi. |

> ⚠️ **STRICT ZERO-WILD-GUESS POLICY (API & UI/MENU)**:
> 1. **Dilarang Mengarang Endpoint API**: Dilarang mengarang/mengasumsikan path URL endpoint API (misal mengarang `GET /api/v1/pricing/resolve` atau `/api/v1/sessions/...` jika tidak ada file OpenAPI/TRD resmi di `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema)). Gunakan **narasi pendekatan fungsional** yang netral dan deskriptif.
> 2. **Dilarang Mengarang Hierarki Menu UI**: Dilarang mengarang pohon hierarki menu (misal mengarang `Admin > Pengaturan Harga > Harga Dasar` jika tidak ada bukti visual di `projects/<slug>/knowledge/` atau teks PRD).

---

## 6. Standar Navigasi Menu & Parallel 3-Tier UI Grounding

Untuk memastikan penulisan prasyarat (`precondition`) dan langkah pengetesan (`step_desc`) 100% akurat dan siap dieksekusi oleh tester manual maupun automation QA:

1. **Parallel 3-Tier UI Grounding (Wajib Dijalankan Serentak)**:
   - **Tier 1 (Staging Live Reality)**:
     - Cari folder aplikasi yang sesuai di `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/`.
     - Ambil folder run dengan **tanggal & timestamp terbaru** (atau baca `latest.json` / `latest.md` di level app).
     - Dapatkan bukti nyata hierarki menu aktif, tombol CTA riil, input form, dan rute URL di staging saat ini.
   - **Tier 2 (Manual Screencaptures & Offline Grounding)**:
     - **TETAP DIJALANKAN PARALEL**: Jangan abaikan Tier 2 meskipun Tier 1 sudah ada!
     - Periksa folder tangkapan layar manual di `projects/<slug>/knowledge/web/<surface>/` (satu folder per surface aplikasi).
     - Ini sangat esensial untuk mendeteksi fitur atau menu baru yang **tertulis di PRD tetapi belum dideploy ke staging**.
   - **Tier 3 (PRD & TRD Text Grounding)**:
     - **TETAP DIJALANKAN PARALEL**: Periksa informasi tertulis, alur modul, dan mockups yang tertulis dalam dokumen PRD/TRD.

2. **🛑 MANDATORY CONFLICT CLARIFICATION GATE (Zero Wild Assumptions)**:
   - Jika terdapat perbedaan informasi / kontradiksi antara hasil Tier 1, Tier 2, dan Tier 3 terkait:
     * Susunan / hierarki menu (misal letak menu berbeda antara staging live vs gambar manual)
     * Penamaan menu atau tombol CTA
     * Alur form atau state interaksi yang membuat ragu untuk dijadikan acuan pengujian:
   - Agent **DILARANG MENGAMBIL KEPUTUSAN / ASUMSI SENDIRI**.
   - Agent **WAJIB BERHENTI & BERTANYA KE USER** menggunakan tool `ask_question`:
     * Tampilkan perbandingan temuan:
       - *Tier 1 (Staging Live Terbaru):* `[Nama/Hierarki Menu]`
       - *Tier 2 (Screenshot Manual):* `[Nama/Hierarki Menu]`
       - *Tier 3 (Teks PRD):* `[Nama/Hierarki Menu]`
     * Pertanyaan: *"Terdapat perbedaan hierarki menu / alur antarmuka antara Staging Live, Capture Manual, dan PRD. Data mana yang valid untuk dijadikan acuan pengujian?"*
     * Berikan opsi jawaban jelas kepada user.
   - Pilihan User:
     - **User Menentukan Acuan Valid**: Terapkan informasi valid yang dipilih user sebagai SSOT ke langkah pengujian.
     - **User Memilih Skip / Belum Menjawab**: Simpan pertanyaan ke berkas `projects/<slug>/features/<fitur>/01-questions.md`.
     - **User Meminta Default / Data Belum Ada**: Gunakan penamaan modul fungsional netral `[Nama Modul - Role]` tanpa mengarang hierarki menu fiktif.

3. **Penyusunan Alur Navigasi Eksak (Exact Navigation Flow)**:
   - Susun urutan aksi klik yang presisi dan realistis berdasarkan data yang telah tervalidasi:
     - *Format*: `1. Buka menu [Menu Utama] > [Submenu]. 2. Klik tombol CTA [Nama Tombol]. 3. Pada modal [Nama Modal], pilih/isi [Data] lalu klik [Submit].`
     - *Contoh*: `1. User membuka menu Pengaturan > Tagihan.` atau `1. User membuka halaman Detail Pesanan > Klik ikon 'Opsi' di pojok kanan atas > Aktifkan toggle 'Notifikasi'.` (nama menu wajib berasal dari knowledge profil/dokumen sumber)

4. **Penanganan Modul Non-Terdokumentasi (Internal / Backend / Non-Mockup)**:
   - Jika suatu modul (misal modul internal back-office) **tidak memiliki data di Tier 1, 2, maupun 3**, gunakan penamaan modul fungsional resmi PRD secara netral:
     - *Contoh*: `1. Login sebagai {{role:internal_admin}}. 2. Akses modul fungsional [Manajemen Kredit - Admin].`
     - *Dilarang*: Mengarang struktur menu fiktif seperti `Admin > Pengaturan Harga > Harga Dasar`.

---

## 7. Format Penomoran ID Universal (`unique_id`)

Format immutable (tidak diubah saat revisi): `<PLATFORM>-<MODULE>-<SUBMODULE>-<TYPE>-<SEQ>`

- **`<PLATFORM>`**: `WEB`, `MOB`, `API`, `DB`, `JOB`, `CLI`, atau `ALL` untuk TC lintas platform (eksekutor dipilih dari field `Platforms`).
- **`<MODULE>` / `<SUBMODULE>`**: kode modul fungsional dari analisa (bukan nama produk/aplikasi).
- **`<TYPE>`**: `POS`, `NEG`, `BVA`, `SEC`, `CON`, `EXP`.
- **`<SEQ>`**: 3 digit (`001`, `002`, ...).

---

## 8. Spesifikasi Excel (`projects/<slug>/features/<fitur>/02-testcases.xlsx`) — D6

Excel adalah **hasil ekspor** dari Markdown, dibuat dengan `python3 scripts/tc_export_xlsx.py projects/<slug>/features/<fitur>/02-testcases.md`
(jangan menulis skrip openpyxl ad-hoc). Sheet `Test Cases`, header navy `#1F4E78` putih bold, wrap text & border abu-abu.

- **15 kolom lama tidak diubah** (urutan & nama, termasuk `decription`): `project_id`, `suite_id`, `unique_id`, `title`, `decription`,
  `precondition`, `priority` (Critical/High/Normal/Low dari P1–P4), `type`, `status`, `tags`, `steps`, `step_desc`, `expected_desc`,
  `is_automated`, `user_story`.
- **6 kolom baru di kanan**: `platforms`, `layers`, `role`, `covers`, `blocked_by`, `test_data`. Untuk tools internal yang hanya
  menerima 15 kolom, user cukup menghapus kolom 16–21.
- Setelah ekspor wajib `--verify` (Excel vs Markdown 1-ke-1, tanpa orphan).

---

## 9. Format Markdown (`projects/<slug>/features/<fitur>/02-testcases.md`) — sumber kebenaran

Ikuti `agents/shared/standards/testcase.md`. Header file wajib memuat versi & rujukan analisa:

```markdown
# Test Case Suite: [Nama Fitur]
> Versi: 1.0 | Analisa: 01-analysis.md v1.0 | Alias: <ALIAS> | Penulis: <runner> | Tanggal: YYYY-MM-DD

## Modul: [Nama Modul / User Story]

### ALL-ORD-CHKO-POS-001: Checkout dengan saldo cukup menghasilkan order lunas
- **Covers**: AC-03, RSK-002
- **Priority**: P1 | **Type**: Functional | **Status**: Ready
- **Platforms**: web, android, db
- **Layers**: UI, API, DB
- **Role**: {{role:buyer}}
- **Blocked by**: —
- **Test data**: {{data.buyer_balance_ok}}, {{data.product_a}}
- **Precondition**:
  1. Saldo akun {{data.buyer_balance_ok}} lebih besar dari harga {{data.product_a}}.
- **Steps**:
  1. Buka detail produk {{data.product_a.name}}.
  2. Pilih Beli.
  3. Konfirmasi pembayaran. [MUTATION:financial]
- **Expected**:
  - [UI] Tampil status pembayaran berhasil beserta nomor order baru. [PRD §4.2]
  - [API] Permintaan pembayaran berhasil (2xx) dan mengembalikan nomor order. [API checkout#create]
  - [DB] Order {{capture.order_id}} berstatus lunas; saldo berkurang sebesar harga. [DB orders]
- **Capture**: order_id ← nomor order pada [UI]
```

Aturan tambahan:
- Header field selalu `- **Nama**:` tanpa sufiks dalam kurung (parser browser & mobile membacanya sama).
- **Siap dieksekusi (kesepakatan run):** satu TC = satu niat uji; `Role` boleh beberapa (skenario sama per role: `{{role:owner}}, {{role:agent}}`). Alur yang butuh beberapa role berurutan (A membuat → B memverifikasi) **dipecah** jadi dua TC (`…-001A`, `…-001B`) dengan `- **Depends on**: <ID bagian A>`; data penghubung memakai `{{TAG}}`. Langkah yang mengubah data yang sudah ada wajib menyebut datanya (nama/nilai) dan diberi `[MUTATION:...]`. Kondisi awal (sudah login, data tersedia) masuk Precondition; langkah di luar aplikasi ditulis sebagai precondition/manual. TC baru `Status: Ready` hanya bila tidak menunggu Q-PM.
- Layer `[API]`/`[DB]` hanya memakai nama operasi/tabel yang ada di `projects/<slug>/knowledge/api|db` atau dokumen sumber; selain itu
  narasi fungsional `[Service/Contract] ...`.
- TC turunan AC berlabel `[ASUMSI]` / `[PENDING Q-xx]` wajib `Blocked by` yang sesuai.
- Data asli (email, nomor telepon, nama pelanggan, ID produksi) dilarang — pakai variabel `{{data.x}}` / `{{TAG}}`.

---

## 10. Urutan Proses Eksekusi Wajib (*Execution SOP*)

1. **Baca dan Validasi Input (Exhaustive Source Parsing)**:
   - Baca dokumen `projects/<slug>/features/<fitur>/01-analysis.md` dan dokumen PRD/TRD sumber dari awal hingga akhir.
   - **Ekstraksi Skenario Eksplisit Sumber**: Jika dokumen sumber (PRD/TRD) memuat tabel skenario/sampel uji resmi, seluruh skenario tersebut **WAJIB dimasukkan 100%** ke dalam Master Test Suite sebagai baseline pengujian (Tier 1).
   - **Proactive Combinatorial Extension**: Kembangkan skenario dasar tersebut secara proaktif ke permutasi kondisi batas (*in-transit rate changes*, *downgrades*, *out-of-order webhooks*, *debt accumulation*).
2. **Review Knowledge UI & Screen Captures (`projects/<slug>/knowledge/`) & Technical Specs (`projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema))**:
   - Periksa seluruh berkas tangkapan layar di `projects/<slug>/knowledge/` (satu folder per surface aplikasi) serta teks tertulis PRD untuk memverifikasi keberadaan menu, tombol CTA, modal dialog, dan alur antarmuka nyata.
   - **Tentukan Alur Navigasi Nyata**: Susun alur klik Menu A $\rightarrow$ Submenu B $\rightarrow$ CTA C yang 100% grounded pada tangkapan layar.
   - **Menu Non-Terdokumentasi**: Jika suatu modul tidak ada di `projects/<slug>/knowledge/` dan tidak memiliki mockup di PRD, gunakan penamaan modul fungsional resmi PRD (misal `[Manajemen Kredit - Admin]`) tanpa mengarang hierarki menu fiktif.
3. **Adversarial Edge-Case Review (Mandatory Gate)**:
   - Rumuskan minimal **5 kandidat edge case ekstrim**.
   - Ajukan ke User di chat dan tunggu pilihan skenario yang disetujui.
4. **Terapkan Risk-Driven BVA & Redundancy Prevention**:
   - Susun data uji BVA (3-value untuk Critical/High, 2-value untuk Medium, EP untuk Low).
   - Pastikan partisi valid BVA melebur ke dalam Happy Path.
5. **Tulis Markdown (sumber kebenaran)**: `projects/<slug>/features/<fitur>/02-testcases.md` sesuai bagian 9 dan standar testcase.
6. **🛑 Kebutuhan data lengkap di tahap ini (keputusan user 2026-12-01)**:
   - Jalankan `python3 scripts/qa_readiness.py tc projects/<slug>/features/<fitur>/02-testcases.md` → `01-data-requirements.md` (Tersedia / Kurang / Di-skip per item: `{{data.*}}` sets.yaml, `{{secret:KEY}}` .secrets, `{{role:x}}`, file uji — dicari di `projects/<slug>/features/<fitur>/test-data/files/` lalu `runner-skill/testcase-support/fixtures/`).
   - **Sumber data**: data uji yang menyangkut orang/penerima/nomor/akun **mengacu ke file data uji di `.secrets/<ALIAS>.env`** dan ditulis di TC/plan sebagai rujukan `{{secret:KEY}}`, `{{secret:KEY#n.name}}`, `{{secret:KEY#n.phone}}` — nilainya tidak pernah ditulis di TC, sets.yaml, atau plan. `sets.yaml` hanya data non-sensitif. **Lokasi data**: data khusus fitur ditulis di `projects/<slug>/features/<fitur>/test-data/sets.yaml` (overlay; nilai fitur menimpa project); `projects/<slug>/data/sets.yaml` hanya untuk data lintas fitur atau yang dirujuk registry selector. `qa_readiness.py` membaca keduanya dan mencantumkan sumbernya di `01-data-requirements.md`. Tanggal relatif pakai `{{date:+35d|id-long}}` (bukan tanggal tetap).
   - Item **Kurang** → tampilkan ke user dan minta dilengkapi **sebelum** lanjut. Item yang user putuskan di-skip → `python3 scripts/qa_readiness.py tc <file> --mark-blocked` (TC Ready terdampak diberi `Blocked by: data ...`).
   - Dilarang memakai data di luar yang tertulis di TC/sets.yaml/.secrets saat eksekusi nanti (guard mengunci nilai sesuai plan).
7. **Ekspor Excel**: `python3 scripts/tc_export_xlsx.py projects/<slug>/features/<fitur>/02-testcases.md` lalu `--verify`.
8. **🛑 Cross-File Consistency Verification Gate & Pelaporan**:
   - **Verifikasi Integritas 1-ke-1**: `python3 scripts/tc_export_xlsx.py projects/<slug>/features/<fitur>/02-testcases.md --verify` wajib `VERIFY OK`.
   - **Uji parser**: `python3 agents/skills/mobile-qa-execution/scripts/parse_mobile_testcase.py <file> --platform android` dan/atau `python3 agents/skills/browser-qa-execution/scripts/parse_testcase.py <file>` harus `PASSED` untuk TC platform terkait.
   - **Strict Grep-Before-Answer**: Dilarang menyebutkan kode Test Case ID, nomor baris, atau nama tabel dalam percakapan tanpa melakukan pencarian eksak (`grep_search` / `view_file`) ke file fisik terlebih dahulu untuk mencegah halusinasi kode ID.
   - Pastikan tidak ada orphan test cases (semua test case memiliki referensi AC/Story yang sah).
   - Hitung distribusi prioritas (P1/P2/P3), breakdown tipe test, dan laporkan ringkasan ke user.

---

## 11. Protokol Anti-Regresi & Pencegahan Konflik Aturan (Universal Guardrail)

> [!CAUTION]
> **PRINSIP KEKEBALAN DAN KONSISTENSI SKILL (ANTI-REGRESSION POLICY):**
> 1. **Dilarang Mengubah/Menghapus Rule Tanpa Persetujuan**: Seluruh aturan fundamental yang sudah stabil pada skill ini **TIDAK BOLEH diubah, diganti, atau dihapus sepihak oleh AI**, kecuali penambahan aturan baru tersebut terbukti objektif lebih baik dan telah disetujui oleh User.
> 2. **Pre-Calibration Sanity & Conflict Check**: Setiap pembaruan atau penambahan aturan baru harus dipastikan **TIDAK BERTENTANGAN** dengan guardrail fundamental (*Triple-Layer Assertions*, *3-Tier Coverage Matrix*, grounding visual `projects/<slug>/knowledge/`, *Adversarial Edge-Case Review*, *Risk-Driven BVA*). Aturan baru harus bersifat memperketat / melengkapi (*additive/enriching*), bukan membatalkan aturan dasar.

