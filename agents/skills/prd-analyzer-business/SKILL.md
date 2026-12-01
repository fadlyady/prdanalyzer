---
name: prd-analyzer-business
description: >-
  Standard operating procedure for performing deep, business-driven & domain-agnostic Product Requirement Document (PRD) analysis.
  Combines SFDIPOT heuristic modeling, optional on-demand live browser UI inspection (with Target URL & Browser State Resolution Gate:
  if browser open, confirms active tab title/URL to prevent tab hijacking; if closed, scans .env for target URL variables, resolves user/role
  credentials with multi-credential disambiguation, and launches Chrome cross-platform with --start-maximized; menu tree & CTA crawler with
  safe-mode anti-mutation gates, per-run timestamped folder logging in `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<timestamp>/`, and
  comparative UI drift diffing), Parallel 3-Tier UI Grounding (Live Staging, Manual Screencaptures, and PRD Text) with mandatory interactive
  conflict clarification gates, living PM questions management, multi-platform architectural adaptation, NFR & security guardrails,
  state & decision matrices, and deep Business Risk Consequence Chains across 6 business impact pillars (Financial, Operational, Customer,
  Compliance, Reputational, Support) with weighted scoring (4/3/2/1). Activate when the user asks to analyze a PRD, review requirements with business
  impact modeling, inspect live web UI menus, or prepare evidence-grade analysis suites.
---

# Universal Business & Technical PRD Analysis Skill (`prd-analyzer-business`)

> [!IMPORTANT]
> **Kepatuhan Pondasi (wajib dibaca sebelum menjalankan skill ini):** `agents/shared/FOUNDATION.md` adalah acuan tertinggi; bila ada aturan di bawah yang bertentangan, Pondasi yang berlaku.
> - **Project aktif:** tentukan dulu project lewat **M0.0 Project resolution** (bagian 6, langkah 0); lalu `python3 scripts/qa_feature.py where` untuk alias `<ALIAS>` dan folder `projects/<slug>/`; artefak fitur ada di `projects/<slug>/features/<fitur>/` (buat dengan `python3 scripts/qa_feature.py init <fitur>` bila belum ada). Bila fitur sudah punya `00-scope.md`, alias di file itu yang dipakai.
> - **Kerahasiaan:** nilai asli (URL, package, akun, DSN) hanya dibaca server/runner dari `.secrets/<ALIAS>.env`; AI tidak membuka file itu dan tidak menulis nama aplikasi, host, package, atau akun asli di artefak — pakai alias (`<ALIAS>`, `{{role:owner}}`, `db:main`).
> - **Standar output:** `agents/shared/standards/analysis.md` — header versi, label sumber di setiap klaim, 14 dimensi (isi atau N/A + alasan), format AC per layer, matriks risiko D5, format `01-questions.md`, dan gate sebelum M2.
> - **Grounding UI:** knowledge di `projects/<slug>/knowledge/web/` (live-analyzer & screenshot per surface) dan `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md` (Tier 1 untuk fitur mobile, termasuk jebakan & known issue).


Skill ini dirancang sebagai standar baku **Senior QA, Quality Architect & Business QA Specialist** untuk melakukan **Analisis PRD/TRD Mendalam, Ekstraksi Requirement Multi-Dimensi (Functional & NFR), Pemodelan State & Decision Matrix, Pemetaan Hak Akses (RBAC/ABAC), Pemodelan Rantai Risiko Bisnis (Business Consequence Chains), On-Demand Live Browser UI Inspection (Grounding Struktur Menu & CTA Riil), dan Penegakan Gerbang Klarifikasi Terstruktur dengan Living PM Questions Management** sebelum test case dibuat.

Tujuan utama: Menghasilkan dokumen analisis yang **tajam secara bisnis, mendalam secara teknis arsitektur, zero-assumption, evidence-grade (layak audit & development), memiliki traceability jelas, bebas dari redundansi, memiliki grounding UI riil yang akurat, dan bersifat Universal/Domain-Agnostic (dapat diterapkan pada Web SPA/SSR, Mobile App Android/iOS, Backend API/Microservices, Event-Driven/Kafka/Webhooks/Queues, Data Pipelines, hingga IoT)**.

---

## 1. Direktori & Fleksibilitas Masukan Dokumen (*Universal Input Architecture*)

Skill ini menggunakan arsitektur masukan yang fleksibel dan modular. **Dokumen pendukung TIDAK bersifat wajib** dan tidak boleh memblokir proses analisis jika tidak tersedia:

- **Dokumen Masukan Utama (*Primary Input Document*)**: dilampirkan user atau diletakkan di `runner-skill/doc-analyzer/inbox/` (misal: `[PRD] Feature_Name.docx`, `.pdf`, `.md`, atau TRD teknis). Setelah project & fitur dipastikan (M0), dokumen dipindah ke `projects/<slug>/features/<fitur>/00-source/`.
- **Berkas Pelengkap & Dokumen Pendukung (*Optional Support Files*)**:
  - `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema): Berkas pelengkap ad-hoc (OpenAPI/Swagger JSON, Postman Collection, GraphQL Schema, DB DDL/ERD, sequence diagram, atau catatan rilis teknis). *Opsional, digunakan sebagai grounding kontrak teknis jika ada.*
  - `projects/<slug>/context/` (glossary, rbac SSOT, PRD induk, struktur menu) + `runner-skill/doc-analyzer/master-context/` (acuan lintas app) + `runner-skill/testcase-support/qa-learnings.md`: Dokumen acuan RBAC/Permissions SSOT, template standar, catatan arsitektur, dan `qa-learnings.md` (knowledge dari review sebelumnya). *Opsional.*
  - `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<timestamp>/`: Basis pengetahuan struktur menu, sub-menu, rute navigasi, dan tombol CTA riil hasil *live browser inspection*. Setiap run crawler menghasilkan subfolder baru berbasis timestamp (`YYYYMMDD_HHMMSS`) dengan pointer `latest.json`/`latest.md` di level app untuk perbandingan histori (*comparative UI drift*). *Opsional, diisi otomatis saat live browser crawling.*
  - `projects/<slug>/knowledge/web/<surface>/`: Tangkapan layar manual (`.png`, `.jpg`), Figma export, atau mockup offline untuk fitur yang belum masuk ke staging. *Opsional, dibaca secara paralel.*
  - `.secrets/<ALIAS>.env` (profil aktif dari `.secrets/<ALIAS>.env` → `QA_ACTIVE_PROFILE`): Konfigurasi environment staging dan kredensial akun uji (`E2E_BASE_URL_STAGING`, `USER_OWNER_<n>`, `PASS_OWNER_<n>`).
- **Target Output Analisis (2 Berkas Terpisah)**:
  1. **Dokumen Analisis Komprehensif**: `projects/<slug>/features/<fitur>/01-analysis.md`
  2. **Living Questions for PM File**: `projects/<slug>/features/<fitur>/01-questions.md`

### 4 Profil Masukan Dokumen (*Input Intake Profiles*):
1. **Profil 1 — Standalone Business PRD (Word / PDF / Markdown)**: Dokumen bisnis murni tanpa TRD. Analisis berfokus pada *User Stories*, *Business Rules*, *Acceptance Criteria*, dan *User Experience/Flow*.
2. **Profil 2 — Standalone Technical TRD / Reliability Fix**: Dokumen teknis murni tanpa PRD (misal perbaikan reliabilitas, optimasi database, refactoring backend). Framing dialihkan secara elegan dari User Persona ke **System Actors** (*Cron Scheduler, Queue Consumer, Upstream Service, Database Engine*) tanpa memaksakan alur menu fiktif.
3. **Profil 3 — Paired Multi-Docs (PRD + TRD + Adhoc Specs)**: Dokumen bisnis didampingi spesifikasi teknis di `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema). Skill mengeksekusi *Cross-Document Triangulation* untuk memverifikasi apakah arsitektur di TRD sudah 100% meng-cover business rules di PRD (*Contract & Business Drift Check*).
4. **Profil 4 — Informal / Adhoc Context Notes**: Memo tertulis singkat, rangkuman chat developer, atau requirement tidak formal. Agent merekonstruksi requirement baseline secara terstruktur, memetakan risiko, dan memvalidasinya ke user melalui gerbang klarifikasi.

---

## 2. Prinsip Utama Analisis QA & Heuristik Bisnis (Senior QA Heuristics)

### 1. 📖 EXHAUSTIVE DOCUMENT INGESTION & ZERO-OMISSION DISSECTION (Bedah Dokumen Menyeluruh)
- **Mandatory End-to-End Traversal**: Agent **WAJIB** membaca dan memetakan dokumen sumber dari baris awal hingga baris terakhir secara mendalam. Dilarang keras melakukan *skimming* atau melompat langsung ke sintesis konseptual tingkat tinggi.
- **Total Extraction of Explicit & Implicit Scenarios**:
  - Setiap tabel data, matriks transisi status, diagram alur, sampel skenario pengujian, atau aturan kalkulasi yang tercantum di dalam dokumen input **WAJIB diekstrak 100% ke dalam dokumen analisis**.
  - Agent **TIDAK PERLU TERPATOK** apakah di dokumen awal sudah ada skenario test case formal atau belum; Agent wajib membaca konteks dan mengekstrak seluruh skenario eksplisit maupun implisit yang terkandung di dalam teks menjadi calon skenario pengujian.
- **Proactive Combinatorial Extension**: Setelah seluruh skenario dasar terpetakan, Agent wajib mengembangkan (*extend*) skenario tersebut secara proaktif ke kondisi batas (*boundary*), fluktuasi *in-transit*, *out-of-order events*, *race conditions*, dan skenario kegagalan (*resilience/debt*).
- **Strict Information Preservation (Anti-Loss Policy)**: Setiap perbaikan atau update analisis harus memperkaya dan memperkuat dokumen. **DILARANG MENGURANGI INFORMASI** yang sudah ada tanpa persetujuan eksplisit dari User disertai alasan yang objektif.

### 2. 🛑 STRICT NO-ASSUMPTION & MANDATORY INTERACTIVE CLARIFICATION GATE (Wajib Berhenti & Bertanya)
- **Zero-Wild-Guess Policy**: Agent **DILARANG KERAS** mengasumsikan sendiri aturan bisnis yang belum lengkap, rumus kalkulasi/pricing yang ambigu, batas limit kuota/timeout yang tidak tertulis, penanganan error code yang kosong, perilaku sistem saat kondisi offline/kegagalan, **MENGARANG PATH URL/SCHEMA ENDPOINT API** jika tidak ada OpenAPI/TRD resmi di `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema) (wajib menggunakan narasi pendekatan fungsional yang netral), atau **MENGARANG POHON HIERARKI MENU UI** yang tidak terdapat pada teks PRD, tangkapan layar, atau live browser grounding `projects/<slug>/knowledge/`.
- **Hard Interactive Pause (Wajib Berhenti di Chat Sebelum Mengambil Keputusan)**:
  - Sebelum menulis dokumen analisis final, jika terdapat informasi yang masih **abu-abu / belum lengkap / ambigu**, Agent **DILARANG MENGAMBIL KEPUTUSAN SENDIRI** atau langsung men-generate dokumen final dengan asumsi sepihak.
  - Agent **WAJIB BERHENTI DI CHAT**, memaparkan daftar pertanyaan terstruktur kepada User, dan meminta User memilih:
    1. *User Menjawab di Chat*: Informasi langsung dikunci dan diintegrasikan ke dokumen analisis final untuk memperdalam akurasi (*Phase 2 Deep Dive*).
    2. *User Memilih Skip / Menunda / Belum Ada Data*: Seluruh pertanyaan terbuka tersebut dicatat ke berkas terpisah `projects/<slug>/features/<fitur>/01-questions.md`, ditandai `[PENDING PM CLARIFICATION]`, dan analisis menerapkan **Standar Nilai Default Netral** (UI menggunakan modul fungsional `[Nama Modul - Role]`, API menggunakan narasi kontrak fungsional `[Service/Contract] <Service>...`).
- **Strict Grep-Before-Answer Communication**: Saat menjawab konfirmasi atau menyebutkan ID Test Case, nomor baris, atau nama tabel di dalam chat, Agent **WAJIB melakukan pencarian eksak (`grep_search` / `view_file`) ke file fisik terlebih dahulu** untuk mencegah halusinasi kode ID.
- **7 Dimensi Checklist Klarifikasi Wajib**:
  1. *Business Logic & Formula Invariants*: Rumus eksak kalkulasi, pembulatan desimal, currency conversion, kondisi diskon/tiering.
  2. *Scope Guardrails*: Batasan tegas apa yang **In-Scope** vs **Out-of-Scope** pada iterasi ini.
  3. *Role & Authorization Boundaries*: Izin aksi per role (View, Create, Edit, Delete, Export, Approve, Direct API/URL access).
  4. *Error Response & Failure Fallbacks*: Apa yang terjadi saat provider pihak ketiga down, network timeout 504, saldo habis, atau request gagal?
  5. *Data Lifecycle & Invariants*: Siklus hidup entitas (Draft $\rightarrow$ Active $\rightarrow$ Inactive $\rightarrow$ Soft-deleted), kebijakan retensi data, dan PII masking.
  6. *Concurrency & Idempotency*: Pencegahan transaksi ganda akibat double-click CTA atau retry network.
  7. *Platform & Environment Constraints*: Versi OS/browser minimum, device compatibility, throttling network, token expiry duration.

### 3. 🌐 LIVE BROWSER UI INSPECTION & MENU GROUNDING (ON-DEMAND GATE)

Untuk mencegah **UI/Contract Drift** (perbedaan antara teks di dokumen PRD dengan tampilan menu dan tombol CTA riil pada aplikasi staging), skill ini menyediakan modul inspeksi langsung ke browser dengan 6 gerbang pengamanan:

#### A. Gate 0: Mandatory Initial Browser Inspection Inquiry & Target URL/Tab Resolution Gate
- Proses membuka browser dan membaca struktur menu **HANYA DILAKUKAN JIKA USER MEMINTA**.
- Setiap kali skill analisis ini dijalankan, Agent **WAJIB BERTANYA** kepada User di awal percakapan:
  > *"Apakah Anda ingin melakukan analisa langsung ke aplikasi via browser untuk mendapatkan informasi struktur menu riil dan mendetailkan tombol CTA, atau cukup analisa statis berbasis dokumen PRD/TRD?"*

- **JIKA USER MEMILIH "TIDAK / DOKUMEN SAJA"**:
  - Lanjutkan analisis berbasis dokumen PRD/TRD murni tanpa meluncurkan browser.

- **JIKA USER MEMILIH "YA / BUKA BROWSER" (PENEGAKAN ZERO-WRONG-TAB & URL RESOLUTION GATE)**:
  Sebelum membuka halaman atau menjelajahi menu, Agent **WAJIB MEMERIKSA STATUS BROWSER & MENYELARASKAN TARGET**:

  1. **Kondisi 1: Browser Google Chrome SUDAH Dibuka (Port 9222 Aktif)**:
     - Mesin memindai seluruh tab terbuka melalui endpoint CDP `http://localhost:9222/json`.
     - Mengidentifikasi judul halaman dan URL dari tab aktif saat ini.
     - **WAJIB BERTANYA KEPADA USER**:
       > *"Browser Google Chrome aktif terdeteksi dengan tab saat ini: **[Judul Halaman]** (`[URL]`).*
       > *Apakah tab ini yang ingin digunakan untuk analisa live?*
       > *(A) Ya, gunakan tab aktif saat ini.*
       > *(B) Buka tab baru di browser dengan URL target.*
       > *(C) Pilih dari daftar tab lain yang sedang terbuka."*
     - Hanya lanjutkan penelusuran pada tab yang telah disetujui eksplisit oleh user untuk mencegah pembajakan tab kerja lain (Jira, email, internal tools).

  2. **Kondisi 2: Browser Google Chrome BELUM Dibuka**:
     - **Langkah 1 (Resolusi Variabel URL Target)**:
       - Agent **WAJIB BERTANYA** variabel URL mana yang digunakan dari `.secrets/<ALIAS>.env` (misal `BASE_URL`, `STAGING_URL`, `APP_URL`).
       - Mesin (runner/MCP, bukan AI) memindai file rahasia profil `.secrets/<ALIAS>.env` mencari kandidat **nama** variabel URL — nilai tidak ditampilkan utuh di chat (`URL`, `HOST`, `DOMAIN`):
         - Jika ditemukan kandidat di `.secrets/<ALIAS>.env`:
           > *"Ditemukan variabel URL pada file rahasia profil `.secrets/<ALIAS>.env`:*
           > *1. `[KEY_1]` (host disamarkan, mis. `stag***.***`)*
           > *2. `[KEY_2]` (host disamarkan)*
           > *Variabel mana yang ingin digunakan sebagai target URL analisa aplikasi ini?"*
         - Jika file rahasia profil `.secrets/<ALIAS>.env` belum memuat URL atau belum ada file rahasia profil `.secrets/<ALIAS>.env`:
           > *"⚠️ **Target URL Belum Ditentukan**: Mohon masukkan nama variabel dan URL target staging aplikasi Anda untuk disimpan ke `.secrets/<ALIAS>.env` (contoh: `BASE_URL=https://staging.myapp.com`)."*
     - **Langkah 2 (Resolusi Variabel Kredensial User / Role)**:
       - Tanyakan variabel kredensial apa di `.secrets/<ALIAS>.env` yang digunakan untuk role analisis (mengecek `USER_<ROLE>_<n>`).
     - **Langkah 3 (Peluncuran Chrome Cross-Platform Agnostik)**:
       - Mesin mendeteksi binary Google Chrome menggunakan mekanisme *Multi-Path Auto-Discovery* (mendukung macOS, Windows Program Files / LocalAppData, dan Linux).
       - Membuka Chrome secara otomatis dengan port remote debugging 9222, profile dedicated, `--start-maximized`, dan mengarahkan langsung ke URL target.

  3. **Penentuan Cakupan Menu (Scope Resolution)**:
     - Agent **WAJIB BERTANYA LANJUTAN** terkait lingkup menu yang ingin dianalisa:
       > *"Apakah Anda ingin menganalisa **spesifik menu** tertentu atau **ke semua menu** aplikasi?"*
     - **Pilihan 1: Spesifik Menu**:
       - User **WAJIB MENYERTAKAN URL / Path** target (atau jika User belum menyertakan URL, Agent wajib meminta: *"Mohon berikan URL lengkap menu/halaman spesifik yang ingin dianalisa"*).
       - Agent bernavigasi ke URL spesifik tersebut dan fokus melakukan deep in-page exploration pada menu tersebut beserta seluruh form, drawer, dan aksi baris tabel di dalamnya.
     - **Pilihan 2: Semua Menu**:
       - Agent membaca dan menelusuri seluruh menu utama, sub-menu, accordion, tombol aksi, dan struktur yang ada pada browser secara komprehensif, lalu mengekstraknya ke arsitektur knowledge modular.

#### B. Role & Multi-Credential Resolution Gate (.env Strict Verification & Interactive Selection)
- **Penetapan Role Target Berdasarkan Skenario**:
  - Skenario pengujian atau analisis PRD dapat mensyaratkan role pengguna tertentu (misal: *"sebagai CS"*, *"sebagai Owner"*, *"sebagai Admin"*, dsb).
  - Jika skenario tidak menyebutkan role secara eksplisit, gunakan role **Owner** secara default agar memperoleh hak akses hierarki menu terlengkap tanpa terpotong batas RBAC.
- **Pemeriksaan File `.secrets/<ALIAS>.env` di Root Workspace**:
  - Cari variabel kredensial yang sesuai dengan role target (misal: prefix `USER_CS_*` / `PASS_CS_*` untuk CS, atau `USER_OWNER_*` / `PASS_OWNER_*` untuk Owner).
- 🛑 **ATURAN RESOLUSI KREDENSIAL SERUPA & AMBIGUITAS ROLE**:
  - **Kasus 1: Ditemukan Lebih Dari 1 Kredensial Serupa / Memiliki Prefix Sama di `.secrets/<ALIAS>.env`**:
    - Jika skenario menyebutkan *"sebagai CS"* dan di `.secrets/<ALIAS>.env` ditemukan lebih dari 1 kredensial CS (misal `USER_CS_01` dan `USER_CS_02`), atau skenario menyebutkan *"sebagai Owner"* dan ditemukan lebih dari 1 kredensial Owner (misal `USER_OWNER_1` dan `USER_OWNER_2`):
    - Agent **DILARANG MENEBAK atau memilih kredensial secara sepihak!**
    - Agent **WAJIB BERHENTI & BERTANYA** kepada User:
      > *"Skenario membutuhkan akses sebagai [Role: e.g. CS / Owner], dan ditemukan lebih dari 1 kredensial dengan prefix serupa di `.secrets/<ALIAS>.env`: `[Daftar Kredensial: e.g. USER_CS_1, USER_CS_2]`. Mohon konfirmasi kredensial mana yang ingin digunakan."*
  - **Kasus 2: Kredensial untuk Role Tersebut TIDAK DITEMUKAN di `.secrets/<ALIAS>.env`**:
    - Agent **DILARANG MENEBAK username/password default**.
    - Agent **WAJIB MEMBERI INFO KE USER UNTUK UPDATE `.secrets/<ALIAS>.env`**:
      > *"Kredensial untuk role [Role Target: e.g. CS / Owner] tidak ditemukan di file `.env`. Mohon update berkas `.secrets/<ALIAS>.env` Anda dengan menambahkan kredensial yang sesuai (misal: `USER_CS=...` dan `PASS_CS=...`), atau berikan kredensial di chat agar dapat saya gunakan."*
  - **Kasus 3: Browser Sudah Login tapi Akun Aktif Berbeda Role dengan Skenario**:
    - Jika saat browser Chrome QA (`port 9222`) terhubung ditemukan sesi yang sudah login, namun akun/role yang sedang aktif **BERBEDA DENGAN ROLE YANG DIBUTUHKAN PADA SKENARIO** (misal: browser aktif sebagai Owner, namun skenario membutuhkan role CS):
    - Agent **DILARANG LANGSUNG MEMAKSAKAN ANALISA DENGAN ROLE YANG SALAH ATAU LOGOUT TANPA IZIN!**
    - Agent **WAJIB BERTANYA KEPADA USER**:
      > *"Sesi browser saat ini sedang aktif login sebagai `[Akun aktif ter-masking: e.g. OWNER_1 (o***@***)]`, sedangkan skenario analisis membutuhkan role `[Role Target: e.g. CS]`. Apakah Anda ingin saya logout dan mengganti ke user lain (`[Kredensial Target dari .env]`), atau tetap melanjutkan analisa dengan role yang sudah aktif saat ini?"*
  - **Kasus 4: Ditemukan Tepat 1 Kredensial yang Sesuai & Sesi Cocok**: Konfirmasikan penggunaan kredensial tersebut ke User lalu lanjutkan.
- **Human Handshake Gate (OTP / 2FA / CAPTCHA)**: Jika saat login muncul tantangan OTP (WhatsApp/SMS/Email), Google Authenticator 2FA, atau Cloudflare CAPTCHA: Agent **DILARANG timeout/crash**. Agent wajib memberitahu User di chat:
  > *"Terdeteksi verifikasi OTP/CAPTCHA di browser Chrome. Silakan masukkan kode langsung di jendela Chrome yang terbuka, lalu beri tahu saya di chat jika sudah masuk ke dashboard."*

#### C. Heuristic Multi-Category Grouping & Universal DOM Element Resolution (Zero-Drop Mandate)
- **Multi-Category Group Scoping**:
  - Aplikasi web modern umumnya mengorganisasi menu ke dalam beberapa Kategori Group (misal: `TRANSAKSI`, `OPERASIONAL`, `LAPORAN`, `PENGATURAN`).
  - Crawler wajib mendeteksi kontainer grup (`[data-sidebar="group"]`) dan membaca label kategori (`[data-sidebar="group-label"]`). Setiap menu dan sub-menu yang tercatat wajib dikelompokkan berdasarkan kategori bisnis induknya.
- **Pencegahan Jebakan DOM Non-Standar (Radix UI / shadcn / Tailwind Trap)**:
  - Pada framework UI modern, tombol navigasi menu seringkali **TIDAK DI-RENDER SEBAGAI ELEMEN `<button>` ATAU `<a>` STANDAR**, melainkan sebagai `<span role="link" class="peer/menu-button ...">` atau `<div class="peer/menu-button ...">`.
  - Jika selector hanya mencari `button[data-sidebar="menu-button"]` atau `a`, **lebih dari 75% menu utama akan hilang/terlewat** (hanya menangkap accordion yang kebetulan menggunakan tag `<button>`).
  - **Aturan Selector Universal**: Selector pencarian menu wajib mencakup `[class*="menu-button" i]`, `[data-sidebar="menu-button"]`, `span[role="link"]`, `button`, dan `a`.
- **Sub-Menu Event Target Dispatch**:
  - Pada Single Page Application (React/Next.js), event listener navigasi (`onClick`) diikat langsung pada elemen `<span role="link">` atau `<button>`, bukan pada pembungkus luar (`<li>` atau `<ul>`).
  - Crawler wajib melakukan klik langsung (*direct event dispatch*) pada elemen `span[role="link"]`, `a`, atau `button` agar routing client-side terpanggil secara akurat tanpa reload halaman yang gagal.
- **Standalone Sidebar Action CTAs (Aksi Khusus di Sidebar)**:
  - Jika di dalam sidebar terdapat tombol aksi mandiri (seperti tombol `Buat <entitas>` di bawah sebuah grup menu), elemen tersebut wajib dicatat sebagai `sidebar-action-cta` dan diberi penanda `isMutation: true`.
  - Tombol aksi ini tidak boleh diklik secara sembarangan saat passive crawling, melainkan dicatat ke dalam katalog CTA untuk analisis risiko bisnis.

#### D. Sub-Menu & In-Page Deep Action Exploration Protocol (Tier-2 Grounding)
- **1. Popover Action Buttons & Options Traversal**:
  - Tombol aksi utama pada konten halaman (seperti tombol `Buat <entitas>` pada halaman daftar `/<entitas>`) seringkali membuka popover dialog yang memuat cabang alur pembuatan data (misal: opsi `<Varian A>` dan opsi `<Varian B>`).
  - Crawler wajib membuka popover tersebut, mengekstrak seluruh opsi yang tersedia, dan menelusuri masing-masing link form pembuatan data (`/<entitas>/<varian-a>`, `/<entitas>/<varian-b>`) untuk membedah field input (nama, tipe, target, template/isi) serta tombol CTA. Setelah data terekstrak, crawler kembali ke halaman utama secara aman tanpa submit data.
- **2. Table Row Actions & Gear Icon Menus**:
  - Pada tabel data utama, setiap baris data umumnya memiliki tombol aksi per-baris (berupa icon gear, icon titik tiga/more-vertical, atau dropdown aksi).
  - Crawler wajib mengklik tombol aksi pada baris pertama untuk mengungkap seluruh opsi operasional (misal: `PENGATURAN: Aktifkan (toggle)`, `AKSI: Lihat detail, Ubah, Hapus`).
  - Jika opsi mengarahkan ke halaman/sub-view (seperti `Lihat detail` menuju `/<entitas>/<id>` atau `Ubah` menuju `/<entitas>/<id>/edit`), crawler menelusuri sub-view tersebut untuk mencatat katalog CTA (misal: `Unduh`, `Ubah status`, `Ganti file`, `Unggah`), kemudian kembali ke halaman utama.
- **3. Modal Drawer & Sub-Page Form Inspection (Creation Workflows)**:
  - Tombol penambahan data pada setiap modul (seperti `Tambah <entitas>` di `/<modul>` atau `Buat <entitas> baru` di `/<modul>/new`) wajib dibuka secara terprogram untuk memetakan spesifikasi form.
  - Crawler mendata seluruh field input (placeholder, nama field, tipe input, dropdown), tombol CTA di dalam modal, lalu menutup modal secara aman (*Safe Close via Escape atau Batalkan*) tanpa pernah men-submit data.

#### E. Modular Per-Menu Knowledge Architecture (`projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<timestamp>/`)
- **Pemisahan Berkas per Run & per Menu (Clean & Modular Storage - Option B)**:
  - Setiap run *live browser inspection* menghasilkan satu subfolder baru berbasis timestamp: `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<YYYYMMDD_HHMMSS>/` (di mana `<app-slug>` diambil dari hostname base URL yang disanitasi, misal `staging-example-com` atau alias profil).
  - Di dalam folder run tersebut, hasil analisis disimpan terpisah per menu/sub-menu:
    - Format JSON: `menu_structure_<groupSlug>_<menuSlug>_<timestamp>.json`
    - Format Markdown: `menu_structure_<groupSlug>_<menuSlug>_<timestamp>.md`
    - Pointer Terkini di folder run: `menu_structure_<groupSlug>_<menuSlug>_latest.md` dan `.json`
  - Contoh penamaan file modular:
    - `menu_structure_<grup>_<menu>_<timestamp>.md` (memuat halaman dasar `/<modul>`, form turunannya, dan sub-view aksi baris)
- **Master Index & App Pointer (`latest.md`, `latest.json`, & `latest_run.json`)**:
  - Di level folder app `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/`, sistem selalu memperbarui `latest.md`, `latest.json`, dan `latest_run.json` yang memuat metadata run terkini (path folder run, timestamp, base URL).
  - Berkas ini bertindak sebagai Master Index yang memuat tabel ringkasan kategori grup, menu utama, sub-menu, rute URL, serta tautan langsung (*clickable markdown link*) ke berkas modular per menu.

#### F. Safe-Mode Crawling & Destructive Action Safety Gate (Anti-Mutation & Mandatory Pre-Submit Verification Gate)
- **Prinsip Non-Mutasi (Read-Only Inspection)**: Selama tahap penelusuran struktur, crawler membaca data secara pasif: membaca sidebar, header, klik menu, expand accordion/submenu, klik tab filter, membuka drawer/modal read-only, dan membaca opsi tombol/form.
- 🛑 **MANDATORY PRE-SUBMIT VERIFICATION GATE (CREATE / EDIT / DELETE)**:
  - Pada saat melakukan analisa di browser, jika menemukan alur (*flow*) yang **MENGHARUSKAN MELEWATI PROSES SUBMIT DATA**—baik itu aksi **CREATE** (submit form baru, simpan data baru), **EDIT** (simpan perubahan data, perbarui profil/setting), maupun **DELETE** (hapus data, nonaktifkan, batalkan transaksi):
  - Agent **DILARANG KERAS MELAKUKAN SUBMIT SECARA OTOMATIS TANPA PERSETUJUAN!**
  - Agent **WAJIB BERHENTI & MEMINTA KONFIRMASI EKSPLISIT DARI USER SEBELUM MELAKUKAN SUBMIT**:
    > *"Ditemukan alur yang mengharuskan proses submit data `[CREATE / EDIT / DELETE]` pada modul `[Nama Modul / Form]` dengan menekan tombol `[Nama Tombol Submit: e.g. Simpan dan buat broadcast / Hapus / Update]`. Apakah Anda mengizinkan saya melakukan submit data ini pada lingkungan staging?"*
  - Jika User **MENGIZINKAN**: Agent dapat melanjutkan klik tombol submit sesuai instruksi spesifik User.
  - Jika User **TIDAK MENGIZINKAN**: Agent wajib menutup form/dialog secara aman (*Safe Close* via tombol Escape atau tombol `Batalkan`), lalu mencatat seluruh metadata field form yang terlihat sebagai knowledge tanpa mengubah data staging.

#### G. Comparative UI Drift Analysis (Run N vs Run N-1)
- Jika di dalam folder `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/` sudah terdapat riwayat folder run sebelumnya:
  - Agent melakukan komparasi otomatis (*diffing*) antara struktur run terbaru vs run sebelumnya.
  - Laporkan ringkasan perubahan di chat dan sematkan pada bagian bawah file Master Index Markdown:
    - **Menu Baru**: Menu/submenu yang baru ditambahkan di staging.
    - **Menu Hilang / Berubah Posisi**: Menu yang dihilangkan atau dipindahkan.
    - **Perubahan Label CTA / Selector**: Tombol aksi yang berubah nama teks atau class-nya.

#### H. Parallel 3-Tier UI Grounding & Mandatory Conflict Clarification Gate
Untuk memastikan agent memperoleh pemahaman UI yang kaya dan tidak terjebak pada asumsi sepihak, proses verifikasi antarmuka **WAJIB DIJALANKAN SECARA PARALEL PADA KETIGA TIER**:

1. **Tier 1 (Staging Live Reality)**:
   - Ambil run terbaru dari `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/<latest-timestamp>/` (atau pointer `latest.json`/`latest.md`).
   - Menyediakan bukti konkret elemen DOM, tombol CTA riil, input form, dan rute URL yang aktif di staging.
2. **Tier 2 (Manual Screencaptures & Offline Knowledge)**:
   - **TETAP DIJALANKAN PARALEL**: Jangan pernah melewatkan Tier 2 meskipun data Tier 1 sudah didapatkan!
   - Periksa folder tangkapan layar manual di `projects/<slug>/knowledge/web/<surface>/` (satu folder per surface, mis. `web-admin/`, `web-agent/`).
   - Sangat krusial untuk menangkap menu, modal dialog, atau tombol yang **sudah dirancang/diminta di PRD tetapi belum dideploy ke staging**.
3. **Tier 3 (PRD & TRD Text Specifications)**:
   - **TETAP DIJALANKAN PARALEL**: Periksa spesifikasi hierarki navigasi, mockups, atau alur modul yang tertulis langsung pada teks dokumen PRD/TRD.

🛑 **MANDATORY CONFLICT CLARIFICATION GATE (Zero Wild Assumptions)**:
- Jika terdapat perbedaan informasi / kontradiksi antara Tier 1, Tier 2, dan Tier 3 terkait susunan menu, penamaan tombol CTA, atau hierarki navigasi yang menimbulkan keraguan untuk dijadikan acuan pengujian:
  - Agent **DILARANG KERAS MENGAMBIL ASUMSI SENDIRI**.
  - Agent **WAJIB BERHENTI & BERTANYA KE USER** menggunakan tool `ask_question`:
    * Tampilkan perbandingan temuan:
      - *Tier 1 (Staging Live):* `[Nama/Hierarki Menu]`
      - *Tier 2 (Manual Screenshot):* `[Nama/Hierarki Menu]`
      - *Tier 3 (Teks PRD):* `[Nama/Hierarki Menu]`
    * Pertanyaan: *"Terdapat perbedaan hierarki menu / alur antarmuka antara Staging Live, Manual Screenshot, dan Teks PRD. Data mana yang valid untuk dijadikan acuan pengujian?"*
    * Pilihan Opsi:
      - `(Recommended) Mengacu pada Staging Live (Tier 1)`
      - `Mengacu pada Tangkapan Layar Manual / Mockup (Tier 2)`
      - `Mengacu pada Spesifikasi Teks PRD (Tier 3)`
  - Gunakan respons user sebagai *Single Source of Truth* yang mengikat.

#### H2. Grounding UI Mobile (fitur dengan platform Android/iOS)
- Sumber Tier 1 mobile: `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md` (layar, cara mencapai, jebakan, known issue) dan hasil probe `knowledge/mobile/live-analyzer/<package>/<ts>/`. Satu folder = satu package; knowledge app lain tidak boleh dipakai.
- Knowledge belum ada / build berubah → minta user menjalankan probe **read-only** di Mac (`mcp/mobile-probe/`, tanpa login atau dengan login yang disetujui; tidak ada aksi mutasi). Tanpa grounding, klaim layar/menu mobile diberi label `[ASUMSI]` dan masuk `01-questions.md`.
- Analisa mencatat per role: akun uji yang dibutuhkan (1 run = 1 role saat eksekusi), data uji per role, dan alur yang melibatkan lebih dari satu role (akan dipecah A/B dengan `Depends on` di test case).

#### I. Grounding Balik ke Dokumen Analisis PRD & Test Case
- Hasil inspeksi browser dan triangulasi 3-tier langsung diintegrasikan ke dokumen PRD Analysis:
  - **Section 1 (Referensi Interface)**: Mencantumkan referensi live run `projects/<slug>/knowledge/web/live-analyzer/<app-slug>/latest.md` serta tangkapan layar manual `projects/<slug>/knowledge/web/<surface>/`.
  - **Section 7 (RTM)**: Seluruh target modul, tombol CTA, dan sub-view formulir menggunakan penamaan eksak hasil validasi (*Ground Truth*), menghilangkan ketidakpastian dan placeholder.

---

### 4. 🎯 BUSINESS RISK CONSEQUENCE CHAINS (6 Business Impact Pillars)
Setiap risiko tidak boleh hanya ditulis sebagai temuan teknis dangkal ("tombol error" atau "menu terbuka"), melainkan wajib dimodelkan menggunakan **Rantai Konsekuensi Bisnis**:

$$\mathbf{[\text{Failure Scenario}] \longrightarrow [\text{Chain of Consequences}] \longrightarrow [\text{Business Impact}]}$$

Setiap risiko wajib dievaluasi terhadap **6 Pilar Dampak Bisnis**:
1. **Financial**: Potensi kerugian finansial langsung, salah kalkulasi tarif/diskon, refund, denda, kebocoran saldo/ongkir.
2. **Operational**: Disrupsi alur operasional internal/CS/gudang, penanganan manual yang memakan waktu, penurunan produktivitas tim.
3. **Customer**: Komplain pengguna, churn rate meningkat, hilangnya kepercayaan pelanggan, pelanggaran SLA transaksi.
4. **Compliance**: Pelanggaran regulasi perbankan/keuangan, kegagalan audit, kebocoran data pribadi (PII).
5. **Reputational**: Kerusakan citra brand, ulasan negatif publik/media sosial, penurunan rating aplikasi.
6. **Support**: Lonjakan volume tiket komplain, eskalasi penanganan ke manajemen, beban tim CS meningkat.

#### Sistem Penilaian Risiko & Bobot (*Weighted Risk Scoring*) — Matriks D5 (wajib)
- **Impact**: High / Medium / Low | **Likelihood**: High / Medium / Low. Level **tidak boleh ditentukan bebas**; wajib dari matriks:

| Impact \ Likelihood | Low | Medium | High |
| --- | --- | --- | --- |
| High | Medium | High | Critical |
| Medium | Low | Medium | High |
| Low | Low | Low | Medium |

- Aturan tambahan: pilar Financial, Compliance, atau keamanan/otorisasi dengan Impact High → minimal **High**.
- Bobot: Critical 4, High 3, Medium 2, Low 1. Prioritas turunan: Critical→P1, High→P2, Medium→P3, Low→P4.
- Panduan Impact: High = kerugian finansial/kepatuhan/keamanan, alur inti gagal; Medium = disrupsi operasional dengan workaround; Low = kosmetik/minor.

### 5. 🌐 UNIVERSAL MULTI-PLATFORM & DOMAIN-SPECIFIC ADAPTER
Analisis menyesuaikan karakteristik arsitektur target secara dinamis:
- **Web Applications (SPA / SSR)**: Evaluasi browser history, multiple tabs sync, cookie/session management, responsive layout, reload page state, keyboard navigation.
- **Mobile Applications (iOS / Android / Flutter / React Native)**: Evaluasi app lifecycle (background/kill/resume), permission requests (Camera, GPS, Storage), push notification payload, biometrics (FaceID/Fingerprint), offline local storage (SQLite/Hive) sync.
- **Backend APIs & Microservices (REST / GraphQL / gRPC)**: Evaluasi HTTP Status Code (2xx, 4xx, 5xx), request-response JSON contract schema, headers (Authorization, X-Request-ID, Idempotency-Key), rate limiting (429), payload validation, BOLA/IDOR vulnerability.
- **Event-Driven & Asynchronous Systems (Webhooks / Message Broker / Kafka / RabbitMQ / NSQ / SNS-SQS)**: Evaluasi message delivery guarantee (at-least-once), retry policy & exponential backoff, dead-letter queue (DLQ), payload deduplication, out-of-order event handling, clock drift & buffer window.
- **Modular Domain Add-ons**:
  - *Domain AI & Agentic UX*: Preview Sandboxing (Read-only vs State-Mutating POST execution blocking), Dynamic Auto-locking Tool Dependencies, Non-deterministic Fallbacks (Timeout, Token Exhaustion, Repeated Intent).
  - *Domain Fintech / Payment Gateway*: Fee deduction timing (pre-deduct vs post-settlement), 3x24h SLA settlement calculation, multi-state async callback reconciliation (Unpaid $\rightarrow$ Paid $\rightarrow$ Settled/Expired/Failed).
  - *Delta & Cutover Migration*: Analisis data *in-flight/in-transit* saat deployment untuk mencegah *data loss* atau kebocoran saldo.

### 6. 🧠 SFDIPOT HEURISTIC REQUIREMENT MODELING
Gunakan kerangka berpikir SFDIPOT (James Bach HTSM) untuk membedah setiap requirement secara holistik:
- **Structure**: Struktur kode, dependensi library, konfigurasi environment flag.
- **Function**: Seluruh fungsionalitas input-proses-output yang dilakukan oleh sistem.
- **Data**: Karakteristik data input/output, boundary values, tipe data, enkripsi, dan mutasi DB.
- **Interfaces**: UI components, REST endpoints, webhooks, file import/export (CSV, Excel, PDF).
- **Platform**: Platform eksekusi, OS, web browser, hardware limit, network bandwidth.
- **Operations**: Pola penggunaan user nyata, variasi persona, volume beban harian.
- **Time**: Asinkronus, delay timeout, masa kedaluwarsa token/OTP, timezone UTC vs Local time.

### 7. 🔒 NON-FUNCTIONAL REQUIREMENTS (NFR) & ANTI-REDUNDANCY GUARDRAILS
- **Idempotency & Concurrency**: Memastikan request mutasi kritis (pembayaran, top-up limit, pengurangan kuota) aman dari eksekusi ganda melalui *Distributed Lock* dan *Unique Reference Key*.
- **State Invariants**: Entitas tidak boleh melompati status yang dilarang (misal: dari `Failed` langsung menjadi `Settled`).
- **Zero Redundancy Rule**: Setiap bab dokumen analisis harus menyajikan data yang terfokus tanpa menduplikasi teks yang sama di beberapa section.

---

## 3. Metodologi Pengujian & Skala Prioritas Industri

### A. Testing Methods
- **Decision Table Testing (DT)**: Pemetaan seluruh kombinasi logika multi-variabel.
- **State Transition Testing (ST)**: Pemodelan siklus hidup status data beserta transisi valid vs invalid.
- **Boundary Value Analysis (BVA)**: Pengujian nilai batas (Min-1, Min, Normal, Max, Max+1, Extreme Values).
- **Equivalence Partitioning (EP)**: Pembagian kelas input valid vs invalid.
- **Access Control & RBAC/BOLA Testing (AC)**: Pengujian hak akses per role, direct URL access, dan otorisasi API backend.
- **Negative & Resiliency Testing (RES)**: Penanganan invalid payload, network drop, timeout, dan rollback integritas data.
- **Concurrency & Race Condition Testing (CONC)**: Pengujian klik simultan, multi-user update pada baris data yang sama.
- **Exploratory & Tour Testing (EXP)**: Pengujian heuristik (Saboteur, FedEx, Impatient User).

### B. Priority Matrix Standar Industri
- **P1 (Critical / Blocker - Bobot: 4)**: Alur transaksi keuangan/kredit, mutasi data inti, penegakan isolasi tenant/data security, rollback integrity, pencegahan bypass auth, dan core happy path.
- **P2 (High - Bobot: 3)**: Validasi otorisasi RBAC, kalkulasi real-time, filter/sorting/pagination kompleks, boundary data, format input wajib, dan ekspor data.
- **P3 (Medium / Normal - Bobot: 2)**: Alur sekunder dengan workaround, kesalahan reporting minor, filter lambat.
- **P4 (Low - Bobot: 1)**: Format visual UI/UX, tooltip, micro-animation, log sekunder, dan pesan error minor.

---

## 4. Struktur Standar Dokumen Hasil Analisis (`projects/<slug>/features/<fitur>/01-analysis.md`)

Dokumen analisis wajib mengikuti `agents/shared/standards/analysis.md`: diawali **header versi**, setiap aturan/angka/menu berlabel sumber (`[PRD §x]`, `[UI-LIVE <run>]`, `[UI-SHOT <file>]`, `[API <spec#op>]`, `[DB <schema>]`, `[PM Q-xx]`, `[ASUMSI]`, `[PENDING Q-xx]`), dan memakai hierarki berikut:

```markdown
# Analisis PRD & Perancangan Test Matrix: [Nama Fitur]

> Versi: 1.0 | Sumber: <nama file> (versi/tanggal/hash) | Alias: <ALIAS> | Penulis: <runner> | Tanggal: YYYY-MM-DD

## 1. Ringkasan Fitur & Scope Guardrails
- **Tujuan Fitur**: Penjelasan nilai bisnis dan fungsionalitas inti (1-2 paragraf).
- **Arsitektur & Domain Platform**: [Web SPA / Mobile App iOS-Android / Backend API / Event-Driven Microservice].
- **Referensi Interface & Pengetahuan Pendukung**: [Path UI di `projects/<slug>/knowledge/web/<surface>/latest.md`, Spesifikasi di `projects/<slug>/knowledge/api/` (kontrak) / `knowledge/db/` (skema), atau "Non-UI / Backend-Only Flow" jika murni servis latar belakang].
- **In-Scope**: Modul, alur, dan batasan fungsional yang secara tegas diuji pada iterasi ini.
- **Out-of-Scope**: Fitur/modul di luar cakupan yang tidak terdampak atau ditunda pada rilis ini.

## 2. Prasyarat Sistem & Konfigurasi Lingkungan (Pre-requisites)
- Konfigurasi environment flag, akun uji, role permissions, master data awal, dependency service, atau token autentikasi.

## 3. Matriks Hak Akses & Otorisasi Keamanan (RBAC & Authorization Matrix)
- Tabel pemetaan Role Pengguna vs Modul/Endpoint/Aksi (View, Create, Edit, Delete, Export, Approve, Direct API).
- Penegakan proteksi BOLA/IDOR di layer API backend.

## 4. Product Risk Register & Business Consequence Chains
| Risk ID | Failure Scenario & Business Consequence Chain | Impact | Likelihood | Risk Level | Weight | Pillar | Mitigation Strategy | Covered by (AC) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [FTR]-RSK-001 | [Failure Scenario] -> [Chain of Consequences] -> [Business Impact] [PRD §x] | High | High | Critical | 4 | Financial | 3-Value BVA + API & DB Assertion | AC-01, AC-03 |

## 5. Pemodelan Logika Bisnis, State Transition & Decision Matrix
- **Decision Table / BVA Matrix**: Tabel kombinasi logika bisnis multi-kondisi beserta expected action.
- **State Transition Flow & Invariants**: Diagram/tabel siklus hidup status entitas (termasuk transisi yang dilarang).

## 6. Non-Functional Requirements, Integrasi Teknis & Error Handling
- **Idempotency & Concurrency Guardrails**: Mekanisme penanganan double-submit dan simultaneous update.
- **API & Third-Party Integration Resiliency**: Timeout threshold, fallback responses, circuit breaker, retry policy.
- **Validation & Sanitization**: Validasi format field, batas ukuran file, sanitasi XSS/SQLi.
- **Data Persistence & Rollback Impact**: Integritas data DB saat transaksi dibatalkan atau gagal di tengah jalan.
- **In-Flight Data & Cutover Invariants (jika ada migrasi/refactor)**: Penanganan data in-transit saat rilis.

## 7. Requirements Traceability Matrix (RTM)
| User Story / Section | Acceptance Criteria (AC) | Target Modul / Area Pengujian | Referensi Risiko | Target Prioritas | Testing Method |
| :--- | :--- | :--- | :--- | :---: | :---: |
| US-01 | AC1, AC2 | [Modul Target dari knowledge/web project] | [FTR]-RSK-001 | P1 | Decision Table, BVA |

## 8. Dampak Regresi (Impact & Regression Scope)
- Fitur existing, modul upstream/downstream, dan database schema yang berpotensi terdampak oleh perubahan ini.

## 9. Catatan Klarifikasi & Keputusan Produk (Clarification & Alignment Log)
- Rangkuman pertanyaan terstruktur yang telah diajukan ke User beserta keputusan final yang telah disepakati (merujuk ke `01-questions.md`).

## 10. Acceptance Criteria Terstruktur (dasar semua jenis test case)
| AC-ID | Aktor/Role | Precondition | Pemicu | Expected per layer ([UI]/[API]/[DB]/[LOG]) | Sumber | Risiko | Prioritas |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: |

## 11. Observability & Kebutuhan Data Uji
- Per AC/alur: di mana hasil teramati (layar/elemen, operasi API/event, tabel/kolom, log) — layer tanpa observability ditulis N/A + alasan.
- Data uji: akun per role (alias `{{role:x}}`), data awal, data negatif, penyiap data.

## 12. Checklist 14 Dimensi & Gate M1 → M2
- Tabel 14 dimensi (scope, aktor/otorisasi, aturan bisnis, state, data, integrasi, error/fallback, concurrency, platform, NFR, risiko, regresi, observability, data uji): status `Diisi (bagian X)` atau `N/A — alasan`.
- Gate (semua wajib centang sebelum generate-testcase): tanpa klaim tanpa label sumber; 14 dimensi lengkap; setiap AC punya expected teramati; setiap risiko Critical/High terhubung ke AC; pertanyaan terbuka tercatat dengan AC terblokir; konflik antar sumber sudah diputuskan.
```

---

## 5. Format Berkas Living Questions for PM (`projects/<slug>/features/<fitur>/01-questions.md`)

```markdown
# Questions for Product Manager (PM): [Nama Fitur]

> Dokumen ini berisi daftar pertanyaan klarifikasi terkait aturan bisnis, validasi, toleransi SLA, dan edge case yang belum tercantum secara eksplisit pada dokumen input.
> Mohon diisi pada kolom **Answer** sebelum proses perancangan test case difinalisasi.

| Q-ID | Dimensi | AC/Section | Pertanyaan & konteks | Dampak bila tidak dijawab | AC terblokir | Status | Jawaban | Tanggal jawab |
|---|---|---|---|---|---|---|---|---|
| Q-01 | Business Logic | AC-01 / §3.1 | [Pertanyaan spesifik] | [Dampak] | AC-01 | Open | | |

> Status: `Open` / `Answered` / `Waived`. Saat dijawab: perbarui analisa (label `[PM Q-xx]`) dan tandai TC yang `Covers` Q itu sebagai `needs-update`.
```

---

## 6. Langkah Kerja Bertahap (SOP Analisis PRD)

```mermaid
graph TD
    A["1. Terima Dokumen Input (PRD / TRD / Informal Notes)"] --> B{"Gate 0: Wajib Bertanya ke User<br>'Ingin lakukan analisa langsung ke aplikasi via browser?'"}
    B -- "Tidak (Dokumen Saja)" --> P["Grounding Struktur Menu & CTA Terkunci"]
    B -- "Ya (Buka Browser)" --> B_CHECK{"Periksa Status Browser<br>(Port 9222 Aktif?)"}
    
    B_CHECK -- "SUDAH DIBUKA" --> B_TAB{"Tanya Tab Aktif:<br>Tab saat ini: '[Judul]' ('[URL]')<br>Gunakan tab ini / Tab baru / Pilih tab lain?"}
    B_TAB --> B2{"Tanya Scope Analisis:<br>'Spesifik Menu (perlu URL)' atau 'Semua Menu'?"}
    
    B_CHECK -- "BELUM DIBUKA" --> B_URL{"Langkah 1: Tanya Variabel URL .env<br>(Scan .env: BASE_URL, STAGING_URL, dsb)"}
    B_URL --> B_CRED{"Langkah 2: Tanya Variabel Kredensial .env<br>(USER_<ROLE>_<n>)"}
    B_CRED --> B_LAUNCH["Langkah 3: Luncurkan Chrome Cross-Platform<br>(--start-maximized & Port 9222)"]
    B_LAUNCH --> B2
    
    B2 -- "Spesifik Menu" --> C["Minta / Baca URL Spesifik"]
    B2 -- "Semua Menu" --> C["Cakupan Semua Menu"]
    C --> D{"Periksa Role Skenario & Kredensial .env"}
    D -- ">1 Kredensial Serupa (CS/Owner)" --> E["🛑 Tanya User: Pilih Kredensial yang Mana"]
    D -- "Tidak Ada di .env" --> F["🛑 Info User: Minta Update .env"]
    D -- "Tepat 1 Kredensial" --> G["Gunakan Kredensial Tersebut"]
    E --> H["Sambungkan Chrome CDP Port 9222"]
    F --> H
    G --> H
    H --> I{"Sudah Login?"}
    I -- "Belum" --> J["Login Akun Sesuai (Handshake jika OTP/CAPTCHA)"]
    I -- "Sudah Login" --> K{"Role Login Sama dengan Skenario?"}
    K -- "Berbeda Role" --> L["🛑 Tanya User: Ganti User / Tetap di Role Aktif?"]
    K -- "Sama" --> M["Lanjut ke Sesi Aktif"]
    L --> M
    J --> M
    M --> N{"Alur Mengharuskan Submit Data (Create/Edit/Delete)?"}
    N -- "Ya (Wajib Konfirmasi)" --> O["🛑 Tanya Izin User Sebelum Submit Data"]
    N -- "Tidak (Safe Read)" --> Q["Simpan Knowledge di `projects/<slug>/knowledge/web/live-analyzer/` (.json & .md)"]
    O -- "User Setuju" --> Q
    O -- "User Tolak" --> Q
    Q --> R{"Ada Visit Sebelumnya?"}
    R -- "Ya" --> S["Tampilkan Ringkasan UI Drift / Perubahan Menu"]
    R -- "Tidak" --> P
    S --> P
    P --> T["2. Bedah Total SFDIPOT, NFR, State Lifecycle & Business Consequence Chains"]
    T --> U["3. Evaluasi Gap & Ekstraksi Ambiguitas (7 Dimensi Checklist)"]
    U --> V{"Ada Poin Ambigu / Pilihan Keputusan?"}
    V -- "Ya (Wajib)" --> W["4. 🛑 HARD INTERACTIVE PAUSE: Susun Pertanyaan (7 Dimensi) & Minta User Memilih (Jawab / Skip)"]
    W --> X{"Pilihan User?"}
    X -- "User Menjawab" --> Y["5a. Kunci Jawaban & Integrasikan Detail ke Analisis Final"]
    X -- "User Skip / Ditunda" --> Z["5b. Simpan Pertanyaan ke questions-for-pm.md (Mark PENDING) & Terapkan Default Netral"]
    V -- "Tidak" --> Y
    Y --> AA["6. Susun & Simpan PRD_Analysis_<Feature_Name>.md di `projects/<slug>/features/<fitur>/`"]
    Z --> AA
    AA --> AB["7. Laporkan Ringkasan ke User & Siap Lanjut ke generate-testcase"]
```

0. **M0.0 Project resolution (wajib, sebelum analisa)** — satu project per produk; surface (web/mobile/dashboard) ada di dalamnya:
   - Baca judul, nama produk, nama modul/surface, dan istilah domain di dokumen. Cocokkan dengan `projects/_registry.yaml` (`detect_keywords`, `surfaces`) dan `projects/*/project.yaml`.
   - **Konfirmasi ke user dalam satu pertanyaan** (tidak boleh diputuskan diam-diam): *"Dokumen ini untuk project `<slug>` (alias `<ALIAS>`), surface `<surface>` — benar?"* Bila ada lebih dari satu kandidat, tampilkan pilihannya.
   - **Project sudah ada** → pastikan `QA_ACTIVE_PROFILE=<ALIAS>` (di `.env` atau per perintah), lanjut M0.
   - **Project belum ada** → buat dulu: `cp -R projects/_template projects/<slug>`, isi `project.yaml` (`alias`, `slug`, `display_name`, `detect_keywords`, `surfaces`, `platforms`), salin `projects/_template/secrets.env.example` ke `.secrets/<ALIAS>.env` (user yang mengisi nilai asli), daftarkan di `projects/_registry.yaml`, tambahkan istilah identitas produk ke `.secrets/denylist.txt`.
   - Dokumen dari `runner-skill/doc-analyzer/inbox/` dipindah ke `00-source/` fitur setelah M0 selesai.
0. **M0 Intake (wajib)**: jalankan `python3 scripts/qa_feature.py where`, konfirmasi alias & nama fitur ke user, lalu `python3 scripts/qa_feature.py init <fitur>` bila belum ada. Isi `00-scope.md` (jenis perubahan, kedalaman Lite/Standard/Full, modul dipilih & tidak dipilih). Simpan dokumen sumber (atau rujukannya) di `projects/<slug>/features/<fitur>/00-source/`.
1. **Eksplorasi Input & Gerbang Inspeksi Browser On-Demand**:
   - Baca dokumen utama (PRD / TRD / Catatan informal) dari awal hingga akhir (*end-to-end traversal*).
   - **Gate 0 Mandatori**: Wajib bertanya kepada User di awal percakapan: *"Apakah Anda ingin melakukan analisa langsung ke aplikasi via browser untuk mendapatkan informasi struktur menu riil dan mendetailkan tombol CTA, atau cukup analisa statis berbasis dokumen PRD/TRD?"*
     - **Jika User Memilih "Ya (Buka Browser)" (PENEGAKAN TARGET URL & BROWSER STATE RESOLUTION GATE)**:
       - **Kondisi 1: Browser SUDAH Dibuka (Port 9222 aktif)**: Mesin memindai seluruh tab terbuka via CDP (`/json`), menampilkan tab aktif saat ini (`[Judul Tab] ([URL])`), dan **WAJIB BERTANYA** kepada User: (A) Gunakan tab aktif saat ini, (B) Buka tab baru dengan URL target, atau (C) Pilih dari daftar tab lain yang terbuka (mencegah pembajakan tab kerja Jira/email/dsb).
       - **Kondisi 2: Browser BELUM Dibuka**:
         - *Langkah 1 (Resolusi Variabel URL Target)*: Agent wajib bertanya variabel URL mana dari `.secrets/<ALIAS>.env` yang digunakan (scan `.secrets/<ALIAS>.env` untuk kandidat `URL`/`HOST`/`DOMAIN`, tampilkan opsi jika ada, atau minta User mengisi jika belum ada).
         - *Langkah 2 (Resolusi Variabel Kredensial User)*: Agent bertanya variabel kredensial apa di `.secrets/<ALIAS>.env` yang digunakan untuk role analisis (mengecek `USER_<ROLE>_<n>`).
         - *Langkah 3 (Peluncuran Chrome Cross-Platform Agnostik)*: Auto-detect Chrome binary lintas OS (Mac/Win/Linux), luncurkan dengan `--start-maximized`, port 9222, dan navigasikan ke target URL.
       - **Resolusi Scope Analisis**: Wajib bertanya apakah ingin menganalisa **spesifik menu** (wajib menyertakan URL/path target) atau **ke semua menu** aplikasi.
       - **Resolusi Role & Kredensial via `.secrets/<ALIAS>.env`**: Jika ditemukan >1 kredensial dengan prefix serupa (misal multiple CS / Owner), wajib bertanya ke User mana yang digunakan; jika tidak ada di `.secrets/<ALIAS>.env`, wajib menginfokan User untuk update `.env`.
       - **Deteksi Sesi Login Chrome QA (`port 9222`)**: Jika sudah login namun berbeda dengan role skenario, wajib bertanya apakah ingin berganti user atau tetap menggunakan role aktif.
       - **Safe crawling & Deep in-page exploration**: Jika menemukan alur yang mengharuskan submit data (Create/Edit/Delete), wajib meminta konfirmasi eksplisit User sebelum submit data.
       - Simpan output secara terpisah dan modular per menu di `projects/<slug>/knowledge/web/<surface>/`, dan tampilkan auto-diff jika ada visit sebelumnya.
     - **Jika User Memilih "Tidak (Dokumen Saja)"**: Lanjutkan analisis berbasis dokumen PRD/TRD murni.
2. **Bedah Kebutuhan secara Mendalam (SFDIPOT, NFR & Business Risk Chains)**:
   - Identifikasi alur logika bisnis, state lifecycle, rumus, batasan limit, integrasi pihak ketiga, dan potensi celah keamanan.
   - Susun **Product Risk Register** dengan format rantai konsekuensi bisnis (`[Failure] -> [Chain] -> [Impact]`) dan 6 pilar dampak bisnis (Financial, Ops, Customer, Compliance, Reputational, Support) serta bobot $4/3/2/1$.
3. **Ekstraksi Ambiguitas & Evaluasi Gap**:
   - Identifikasi seluruh area abu-abu, batasan limit yang belum didefinisikan, atau fallback error yang belum tertulis.
4. **🛑 Hard Interactive Clarification Pause (Gerbang Klarifikasi 7 Dimensi)**:
   - **Susun daftar pertanyaan yang mencakup 7 Dimensi Checklist Klarifikasi Wajib**: 1) *Business Logic & Formula*, 2) *Scope Guardrails*, 3) *Role & Authorization*, 4) *Error Response & Fallbacks*, 5) *Data Lifecycle & Invariants*, 6) *Concurrency & Idempotency*, 7) *Platform Constraints*.
   - **WAJIB BERHENTI DI CHAT**. Tampilkan daftar pertanyaan terstruktur tersebut kepada User dan minta User memilih apakah ingin menjawab sekarang di chat atau menyimpannya sebagai living questions.
5. **Penyusunan & Penyimpanan Dokumen Analisis Final**:
   - Susun dokumen analisis komprehensif mengikuti Bagian 4 dan simpan ke: `projects/<slug>/features/<fitur>/01-analysis.md`.
   - Simpan berkas living questions (jika ada pertanyaan yang di-skip) ke: `projects/<slug>/features/<fitur>/01-questions.md`.
6. **Laporan & Handover**:
   - Laporkan ringkasan temuan kritis dan informasikan bahwa dokumen siap diturunkan ke skill `generate-testcase`.

---

## 7. Protokol Anti-Regresi & Pencegahan Konflik Aturan (Universal Guardrail)

> [!CAUTION]
> **PRINSIP KEKEBALAN DAN KONSISTENSI SKILL (ANTI-REGRESSION POLICY):**
> 1. **Dilarang Mengubah/Menghapus Rule Tanpa Persetujuan**: Seluruh aturan fundamental yang sudah stabil pada skill ini **TIDAK BOLEH diubah, diganti, atau dihapus sepihak oleh AI**, kecuali penambahan aturan baru tersebut terbukti objektif lebih baik dan telah disetujui oleh User.
> 2. **Pre-Calibration Sanity & Conflict Check**: Penambahan live browser UI inspection bersifat memperkaya (*enriching*) dan memperkuat grounding *Zero-Wild-Guess Policy*, tanpa membatalkan aturan dasar lainnya (*Living PM Questions Management*, *Hard Interactive Clarification Pause*, *Business Risk Chains*).

