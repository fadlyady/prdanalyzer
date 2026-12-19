# Otoritas sumber, severity, dan fase miss-path

Dipakai di langkah 3 (klasifikasi temuan). Bobot menentukan urutan penanganan dan seberapa kuat temuan boleh mengubah aturan;
keputusan akhir perubahan standar/skill tetap di tangan user.

## Otoritas sumber

| Sumber Feedback (*Source*) | Domain Otoritas Utama | Tingkat Severity & Bobot | Target Skill yang Dikalibrasi |
| :--- | :--- | :--- | :--- |
| **Product Manager (PM) / Business Owner** | Scope fitur, logika bisnis, aturan kuota/pricing, user flow, terminologi bisnis | **HIGH (Weight 3) - CRITICAL (Weight 4)** | `prd-analyzer-business`<br/>• Clarification Checklist<br/>• Business Risk Chains |
| **Tech Lead / Backend / Architect** | API contract, DB persistence, konsistensi data, concurrency, idempotency, NFR, error code | **HIGH (Weight 3) - CRITICAL (Weight 4)** | `prd-analyzer-business` & `generate-testcase`<br/>• Expected per layer yang teramati<br/>• Narasi kontrak API/DB |
| **QA Lead / Senior QA Reviewer** | Test coverage, boundary value (BVA), exploratory charters, negative test scenarios | **MEDIUM (Weight 2) - HIGH (Weight 3)** | `generate-testcase`<br/>• Adversarial Edge Cases<br/>• Standar BVA 3-Value depth |
| **QA Automation / Browser Execution Lead** | Flakiness eksekusi, selector drift, dynamic DOM, delay render dropdown, session reset antar role | **HIGH (Weight 3) - CRITICAL (Weight 4)** | `browser-qa-execution`<br/>• Smart Locators & Dropdown Timing<br/>• Sesi terisolasi & akun per run |
| **Mobile Execution / Device Lead** | Locator LOW, guard event (app keluar), knowledge stale, setting device, flakiness device | **HIGH (Weight 3) - CRITICAL (Weight 4)** | `mobile-qa-execution`<br/>• Knowledge & seed per package<br/>• Plan & status |
| **Data / DB Reviewer** | Asersi DB salah, query tidak tepat, timing async, PII | **HIGH (Weight 3) - CRITICAL (Weight 4)** | `database-qa-validation`<br/>• DB check & polling<br/>• Resep cheatsheet |
| **Bug Escape (Incident Staging / Prod)** | Kebocoran bug nyata yang lolos ke staging/production | **CRITICAL (Weight 4)** *(Mandatory RCA)* | **Semua Skill Terkait**<br/>• Wajib 5-Whys RCA<br/>• Tambah Anti-Miss Guardrail permanen |

## Severity

- **CRITICAL (Weight 4)**: Kerugian finansial langsung, celah keamanan/RBAC bypass, korupsi data, sistem crash/down.
- **HIGH (Weight 3)**: Alur transaksi utama terblokir, perhitungan biaya/limit salah, desinkronisasi status antar service.
- **MEDIUM (Weight 2)**: Skenario edge-case terlewat, boundary limit tidak diuji 3 titik, pesan error ambigu.
- **LOW (Weight 1)**: Typo label, inkonsistensi format penomoran ID, perapian minor format dokumen.

## Fase miss-path (5-Whys)

| Fase Miss Path | Karakteristik Masalah | Contoh Akar Masalah |
| :--- | :--- | :--- |
| **Phase 1: PRD Intake & Grounding** | Halusinasi UI / Mengarang menu fiktif / Salah kutip teks PRD | Tidak membaca `projects/<slug>/knowledge/` atau melewatkan catatan kaki dokumen PRD. |
| **Phase 2: Clarification Gate** | Asumsi sepihak tanpa bertanya ke PM | Menemukan formula ambigu tetapi langsung berasumsi tanpa mencatatnya di tabel Open Questions. |
| **Phase 3: Deep Modeling & Heuristic** | Blind spot pada Concurrency, State Transition, atau NFR | Model SFDIPOT tidak mengeksplorasi kondisi koneksi terputus, timeout, idempotency, atau RBAC. |
| **Phase 4: Test Case Generation** | Assertion dangkal atau skenario pengujian bolong | Hanya memvalidasi respon UI tanpa memverifikasi field payload API atau tabel database. |
| **Phase 5: Browser QA Execution** | Selector drift / Dropdown delay / Session contamination / Mutasi tak sengaja | Locator kaku terhadap dynamic DOM, timing polling dropdown terlalu pendek, cookies role lama belum di-clear, atau mutasi aktif di mode aman. |
| **Phase 6: Mobile QA Execution** | Locator ambigu/LOW, knowledge stale, plan salah target, guard event | Selector dari app lain, knowledge belum diperbarui setelah build baru, langkah navigasi tanpa ID. |
| **Phase 7: Database Validation** | Asersi DB keliru / terlalu cepat | Tidak ada `DB check`, tabel ditebak, pengecekan sebelum consumer async selesai. |
| **Phase 8: Review & Verdict** | Status/verdict salah dilaporkan | Charter default, FAILED skrip dihitung defect, verdict tanpa pernyataan scope. |
| **Phase 0: Environment & Data** | Gagal karena device/staging/data, bukan produk | Data precondition belum siap, akun tidak ada, staging down, pop-up/overlay device. |
