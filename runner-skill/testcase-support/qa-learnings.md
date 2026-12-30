# Continuous QA Learnings — Generik (`qa-learnings.md`)

SSOT pembelajaran **lintas aplikasi** untuk semua skill. Tidak boleh memuat nama aplikasi, menu spesifik, host, akun,
atau data uji; pelajaran yang khusus satu aplikasi dicatat di `projects/<slug>/learnings.md` (lokal). Format entri baru
mengikuti `agents/skills/qa-review-learning/references/learning-entry.md` (Before/After + lokasi perbaikan + bukti tertangkap).

---

### [2026-09-09] Standarisasi multi-platform & 3-Tier Coverage
- **Kategori**: Metodologi.
- **Pelajaran**: skill awal terlalu terikat satu domain dan hanya memeriksa UI.
- **Guardrail**: gerbang klarifikasi 7 dimensi; triple-layer assertion (UI, API/kontrak, DB); 3-tier coverage
  (happy path, boundary/systemic, exploratory); format ID `<PLATFORM>-<MODULE>-<SUBMODULE>-<TYPE>-<SEQ>`.
- **Target**: `prd-analyzer-business`, `generate-testcase`.

### [2026-09-16] Larangan mengarang endpoint API
- **Kategori**: Akurasi teknis.
- **Before**: TC memuat path endpoint tiruan yang tidak ada di dokumen/kontrak resmi.
- **After**: endpoint hanya dari `projects/<slug>/knowledge/api/` atau dokumen sumber; selain itu narasi fungsional
  `[Service/Contract] <service> memvalidasi ...`.
- **Target**: `generate-testcase`, `prd-analyzer-business`.

### [2026-09-16] Navigasi UI wajib grounded
- **Kategori**: Presisi langkah UI.
- **Before**: hierarki menu ditulis tanpa bukti visual.
- **After**: nama menu/CTA/urutan klik diambil persis dari knowledge web/mobile profil atau teks sumber; modul tanpa
  bukti ditulis sebagai modul fungsional netral `[Nama Modul - Role]`.
- **Target**: `generate-testcase`, `prd-analyzer-business`.

### [2026-09-16] Area abu-abu: bertanya, bukan berasumsi
- **Kategori**: Manajemen ambiguitas.
- **After**: pertanyaan terstruktur ke user; bila ditunda → `01-questions.md` dengan status `Open` dan nilai default netral;
  TC turunannya `Blocked by: Q-xx`.
- **Target**: semua skill analisa & desain.

### [2026-09-18] Bedah dokumen menyeluruh
- **Kategori**: Kedalaman parsing.
- **Before**: tabel skenario & sampel kasus di dokumen teknis terlewat karena skimming.
- **After**: traversal awal-akhir; seluruh tabel/sampel diinventarisasi sebagai baseline lalu diperluas; grep-before-answer
  sebelum menyebut ID/tabel; pertanyaan PM yang belum dijawab tidak dijawab sepihak.
- **Target**: `prd-analyzer-business`, `generate-testcase`.

### [2026-10-19] Role batching & clean session (anti RBAC contamination)
> **Usang (2026-12-16):** diganti keputusan D-008 di `agents/shared/DECISIONS.md` — 1 run = 1 role, sesi terisolasi per akun per run. Entri dipertahankan sebagai riwayat.
- **Kategori**: Eksekusi multi-role.
- **Before**: skenario role berbeda dijalankan berurutan pada sesi yang sama; tab menumpuk.
- **After**: satu tab kerja; TC dikelompokkan per role, login sekali per batch, reset cookies/storage (web) atau data app
  (mobile) saat ganti role; laporan dipisah per role.
- **Target**: `browser-qa-execution`, `mobile-qa-execution`.

### [2026-11-19] Prasyarat device mobile memengaruhi validitas run
- **Kategori**: Environment (Phase 0).
- **Before**: seluruh TC FAILED karena pop-up notifikasi/overlay membuat UI tree kosong; hasil sempat dianggap defect.
- **After**: pre-flight wajib — layar tidak terkunci, heads-up off + DND selama sesi; status `READY_WITH_WARNING`
  menghentikan run; FAILED karena device dicatat `failure_category: environment`.
- **Target**: `mobile-qa-execution`.

### [2026-11-19] Error state bukan empty state
- **Kategori**: Assertion.
- **Before**: layar error generik terbaca sebagai "data kosong" sehingga TC lolos.
- **After**: setiap halaman data wajib assertion eksplisit "tidak ada error state" (teks/ikon error dari knowledge profil),
  timeout halaman data memadai; error state selalu FAILED.
- **Target**: `mobile-qa-execution`, `browser-qa-execution`, `generate-testcase`.

### [2026-11-19] Runner dapat salah menilai — review wajib sebelum melapor
- **Kategori**: Review & verdict (Phase 8).
- **Before**: soft-fail/guard event diturunkan menjadi OBSERVATION; charter gagal tidak terlihat.
- **After**: reviewer membuka screenshot semua FAILED, LOW CONFIDENCE, dan charter; koreksi dicatat di `review.json`;
  laporan final `_REVIEWED`; temuan tidak konsisten antar run → intermiten, jalankan ulang.
- **Target**: `mobile-qa-execution`, `browser-qa-execution`, `qa-review-learning`.

### [2026-11-19] Bedakan kegagalan skrip dari defect produk
- **Kategori**: Triage (Phase 6/8).
- **Before**: plan menekan elemen yang salah di picker sistem → TC FAILED dan dilaporkan seperti defect.
- **After**: setiap FAILED wajib `failure_category` (product/script/environment/data); hanya `product` yang dihitung defect;
  pelajaran locator dicatat di knowledge profil (`seed.json`) agar tidak berulang.
- **Target**: `mobile-qa-execution`, `qa-review-learning`.

### [2026-11-20] Mutasi via koordinat & elemen tanpa identifier
- **Kategori**: Keamanan eksekusi & testability.
- **After**: mutasi tidak pernah lewat koordinat mentah; koordinat ber-anchor (relatif ke elemen ber-ID) hanya di mode full
  dengan evidence sebelum/sesudah; elemen penting tanpa label/ID dilaporkan sebagai temuan testability ke dev.
- **Target**: `mobile-qa-execution`.

### [2026-11-20] Verifikasi visual/fisik butuh langkah manual terstruktur
- **Kategori**: Eksekusi mobile.
- **After**: aspek yang bergantung posisi fisik device atau media diverifikasi dengan langkah `manual` di plan dan bukti
  frame/metadata; status maksimal `PASSED (LOW CONFIDENCE)` sampai direview.
- **Target**: `mobile-qa-execution`.

### [2026-11-23] Evidence harus jujur & verdict dibatasi scope
- **Kategori**: Integritas evidence (Phase 8).
- **Before**: generator laporan mengisi hasil exploratory default; verdict tidak pernah NO-GO walau ada FAILED; scorecard
  menganggap semua risiko tercover.
- **After**: tidak ada nilai default yang menyerupai hasil; status & verdict mengikuti
  `agents/shared/standards/status-verdict-evidence.md`; setiap laporan memuat pernyataan scope.
- **Target**: semua skill eksekusi & konversi.

### [2026-12-16] Strategi eksekusi: Resources TC lebih kecil dari langkah sebenarnya
- **Sumber & severity**: Eksekusi (persiapan pilot F4) · HIGH 3
- **Fase miss-path**: Phase 4 · **Kategori**: Boundary & Data
- **Before**: TC dengan beberapa submit transaksi (termasuk langkah persiapan) hanya menulis satu pemakaian di `Resources`;
  jadwal harian melebihi kuota akun dan run sebelumnya gagal di tengah karena limit.
- **After**: `Resources` menghitung setiap submit yang memakai kuota, termasuk persiapan state; jadwal harian sesuai kuota.
- **Perbaikan di**: data TC fitur; usulan cek otomatis `Resources` vs langkah di `scripts/qa_tc_selfcheck.py` (F5).
- **Bukti tertangkap**: belum otomatis.

### [2026-12-16] Pengetahuan login tidak boleh tinggal di catatan plan
- **Sumber & severity**: Eksekusi (run pilot F4) · HIGH 3
- **Fase miss-path**: Phase 5 · **Kategori**: Eksekusi
- **Before**: selector form login khusus aplikasi hanya tertulis di `notes` plan lama (dipakai manual lewat MCP interaktif);
  runner batch gagal login dan semua TC BLOCKED.
- **After**: selector login disimpan per aplikasi di `project.yaml › surfaces.<web>.login`, disalin ke plan, diteruskan runner.
- **Perbaikan di**: `scripts/qa_plan.py`, `mcp/browser-qa/runner/run_plan.mjs` (commit `a14298e`).
- **Bukti tertangkap**: pesan LOGIN_FAILED kini menunjuk tempat mengisi selector; selftest runner web.

### [2026-12-16] Run hanya-baca bukan hasil uji
- **Sumber & severity**: Review pilot F4 · MEDIUM 2
- **Fase miss-path**: Phase 8 · **Kategori**: Review & verdict
- **Before**: run yang disetujui "Dibatasi" (semua mutasi diblokir) menghasilkan verdict CONDITIONAL GO dan bisa menimpa hasil nyata
  di ringkasan fitur.
- **After**: run "Dibatasi" selalu INSUFFICIENT DATA dan tidak ikut status gabungan.
- **Perbaikan di**: `scripts/lib/verdict.py`, `scripts/lib/verdict.cjs`, `scripts/qa_feature_summary.py` (D-047).
- **Bukti tertangkap**: `scripts/lib/verdict_selftest.mjs` (vektor "run Dibatasi").

### [2026-12-30] Cakupan: skenario resmi PRD/TRD terlewat karena cakupan hanya dicek AC→TC
- **Sumber & severity**: QA Lead (retrospektif fitur besar PRD+TRD+mockup) · HIGH 3
- **Fase miss-path**: Phase 1–2 · **Kategori**: Business Logic
- **Before**: TC diturunkan dari AC analisa; validator hanya memastikan AC punya TC. Satu AC dokumen tidak pernah jadi AC
  analisa, ±7 skenario kritis di bagian testing TRD belum ber-TC, dan satu klausa AC tidak terbawa ke expected TC. Dokumen teknis
  panjang dibaca sekali; setelah percakapan diringkas, kerja berikutnya memakai ringkasan sehingga detail hilang. Satu TC hanya
  menulis "jalankan contoh X dokumen", sehingga kasus paling rawan di contoh itu tidak terlihat saat review.
- **After**: inventaris sumber (`01-source-inventory.md`) dibuat dari pindaian dokumen + butir manual sebelum AC ditulis; setiap
  butir dipetakan ke AC atau dikecualikan beralasan, setiap contoh/skenario uji resmi punya TC sendiri. Detail dibaca ulang dari
  file lewat inventaris, bukan dari ringkasan.
- **Perbaikan di**: skrip `scripts/qa_source_inventory.py` + `scripts/lib/source_inventory.py`; cek di `qa_analysis_check.py` dan
  `qa_tc_quality.py`; standar `analysis.md` §5/§9, `artifacts.md`; skill `prd-analyzer-business` langkah 1/3, `generate-testcase`
  langkah 1 (D-053).
- **Bukti tertangkap**: `qa_analysis_check.py` (butir belum dipetakan / AC tak dikenal = error), `qa_tc_quality.py` (AC atau
  skenario resmi tanpa TC = error); `scripts/lib/tc_quality_selftest.py`.

### [2026-12-30] Pertanyaan terbuka: TC dibuat Draft dengan expected kosong sehingga tidak bisa dijalankan
- **Sumber & severity**: QA Lead · HIGH 3
- **Fase miss-path**: Phase 2 · **Kategori**: Assertion
- **Before**: setiap AC yang menunggu Q-xx menjadi TC `Draft` + `Blocked by: Q-xx` dengan expected seperti "tampil/tidak sesuai
  jawaban Q-02" atau "sesuai desain Q-32" — tidak dijalankan dan tidak memberi patokan, padahal nilai terbaik tersedia dari TRD,
  mockup, atau asumsi QA yang wajar.
- **After**: dampak pertanyaan dipilah (expected / cara menjalankan / tidak mungkin dijalankan). Dua yang pertama → `Ready` +
  `Konfirmasi: Q-xx` + expected sementara berlabel; hasil berbeda → PARTIAL menunggu konfirmasi, lalu expected diperbarui.
  Draft hanya bila skenario memang tidak bisa dijalankan, dengan langkah & expected tetap lengkap. Data uji diisi default +
  keterangan TC pemakai, bukan dibiarkan kosong.
- **Perbaikan di**: standar `testcase.md` §1/§6, `analysis.md` §1, `executor-contract.md` §2, `status-verdict-evidence.md` §1;
  parser `tc_parser.py` (field `Konfirmasi`); skill `generate-testcase` aturan inti, `prd-analyzer-business` langkah 5 (D-054).
- **Bukti tertangkap**: `qa_tc_quality.py` (expected tanpa nilai sementara, Draft yang hanya menunggu Q, expected sementara tanpa
  Konfirmasi), `qa_analysis_check.py` (AC hanya PENDING) — peringatan; selftest `tc_quality_selftest.py`, `analysis_check_selftest.py`.

### [2026-12-30] Bahasa TC: istilah teknis dokumen membuat TC tidak bisa dipahami tanpa membuka PRD/TRD
- **Sumber & severity**: QA Lead · MEDIUM 2
- **Fase miss-path**: Phase 2 · **Kategori**: Assertion
- **Before**: langkah/expected memakai nama kolom, kode error, istilah proses, label contoh dokumen, notasi internal (SG-xx, capture),
  dan beberapa nama berbeda untuk hal yang sama; tester harus bolak-balik ke dokumen teknis.
- **After**: `02-testcases.md` dibuka dengan bagian `## Istilah` (istilah → arti sederhana → dilihat di mana); kalimat memakai nama
  bisnis dengan nama teknis dalam kurung; satu nama untuk satu hal; variabel selalu bersama deskripsinya; tanpa rujukan kosong ke
  dokumen — nilai & urutan disalin ke TC.
- **Perbaikan di**: standar `testcase.md` §7; skill `generate-testcase` langkah 5 & aturan inti; contoh baik/buruk di
  `references/examples.md` (D-055).
- **Bukti tertangkap**: `qa_tc_quality.py` (istilah di luar bagian Istilah, rujukan dokumen tanpa nilai, notasi internal di langkah).

### [2026-12-30] Konteks eksekusi baru diketahui setelah TC jadi (mode, pelaku, akun, acuan dokumen)
- **Sumber & severity**: QA Lead · MEDIUM 2
- **Fase miss-path**: Phase 0–2 · **Kategori**: Eksekusi
- **Before**: TC ditulis dengan asumsi runner otomatis dan adanya admin platform; setelah TC jadi baru diketahui semua dijalankan
  manual, aksi tertentu dikerjakan tim lain, akun diambil dari profil lain, dan dokumen teknis menjadi acuan bila bertentangan dengan
  dokumen produk — satu putaran revisi penuh (role, mode, data, status konflik).
- **After**: `00-scope.md › Konteks eksekusi` (mode default, pelaku per aksi, sumber akun, kebijakan data, acuan bila sumber
  berbeda, dukungan pihak lain) diisi di M0/awal M2. Mode tetap ditentukan per TC dari kriteria, sehingga fitur campuran
  auto/manual berjalan di satu rencana (runner + lembar manual, hasil digabung). TC yang butuh pihak lain diberi tag `butuh-<pihak>`.
- **Perbaikan di**: template `projects/_template/features/_feature/00-scope.md`; standar `execution-plan.md` §1a, `testcase.md` (Tags);
  skill `prd-analyzer-business` langkah 0, `generate-testcase` langkah 4 (D-058).
- **Bukti tertangkap**: `qa_tc_quality.py` (langkah butuh pihak lain tanpa tag); konteks lain belum otomatis — dijaga jeda konfirmasi.

### [2026-12-30] Klausa AC dan `Layers` tidak konsisten dengan Expected TC
- **Sumber & severity**: QA Lead · MEDIUM 2
- **Fase miss-path**: Phase 2 · **Kategori**: Assertion
- **Before**: AC dengan banyak klausa dipadatkan; klausa tertentu tidak muncul di expected TC penutupnya. Satu TC menulis layer UI di
  `Layers` tanpa baris `[UI]` di Expected, sehingga filter "TC ber-UI" tidak akurat.
- **After**: setiap klausa expected AC punya baris di salah satu TC penutupnya; label baris Expected = isi `Layers`.
- **Perbaikan di**: standar `testcase.md` §7 butir 6; `qa_tc_quality.py` (D-059).
- **Bukti tertangkap**: `qa_tc_quality.py` (layer/klausa AC yang tidak terlihat di TC penutupnya; `Layers` ≠ label Expected).

### [2026-12-30] Penggabungan skenario untuk eksekusi manual tanpa merusak eksekusi otomatis
- **Sumber & severity**: QA Lead · LOW 1
- **Fase miss-path**: Phase 2–4 · **Kategori**: Eksekusi
- **Before**: suite besar (>100 TC) dengan banyak cek kecil di layar yang sama dipecah per TC; menyiapkan kondisi berulang.
- **After**: cek digabung hanya bila role, platform, setup, layar, prioritas, dan kelas sama, tanpa mutasi pengubah state di tengah,
  maks. ±10 baris expected; skenario resmi inventaris tetap ber-TC sendiri. Hasil per baris di bukti; status TC satu.
- **Perbaikan di**: standar `testcase.md` §8; `references/coverage-and-bva.md` §3 (D-056).
- **Bukti tertangkap**: `qa_tc_quality.py` (TC >10 baris expected).

### [2026-12-30] Artefak turunan (.docx) tertinggal dari Markdown sumbernya
- **Sumber & severity**: QA Lead · MEDIUM 2
- **Fase miss-path**: Phase 1 · **Kategori**: Eksekusi
- **Before**: pertanyaan baru ditambahkan ke Markdown, tetapi `.docx` yang dibaca pemangku kepentingan masih versi lama, sehingga
  pertanyaan itu "tidak ditemukan".
- **After**: setiap Markdown analisa/pertanyaan berubah, pendamping `.docx` dibuat ulang di langkah yang sama; versi header harus sama.
- **Perbaikan di**: standar `analysis.md` §10; skill `prd-analyzer-business` langkah 6; `qa_analysis_check.py` (D-057).
- **Bukti tertangkap**: `qa_analysis_check.py` (versi `.docx` ≠ Markdown / `.docx` lebih lama) — peringatan; selftest `tc_quality_selftest.py`.

### [2026-12-30] Review flow: perbaikan flow tidak boleh menunggu retrospektif besar di akhir fitur
- **Sumber & severity**: QA Lead · MEDIUM 2
- **Fase miss-path**: Phase 1–8 · **Kategori**: Eksekusi
- **Before**: hal yang kurang pas (skenario terlewat, revisi karena konteks baru diketahui, artefak tertinggal versi) baru dirangkum
  setelah fitur hampir selesai, dari ingatan percakapan; yang berjalan baik tidak tercatat sehingga bisa ikut terganti.
- **After**: checkpoint review flow di akhir M1, M2, dan setiap review eksekusi. Sinyal objektif dihitung skrip; user dan agent mengisi
  "Berjalan baik", "Kurang pas", "Usulan perbaikan" di `04-flow-review.md`; butir yang disetujui menjadi learning + perbaikan.
- **Perbaikan di**: skrip `scripts/qa_flow_review.py`; standar `artifacts.md` §3; skill `prd-analyzer-business` langkah 8,
  `generate-testcase` langkah 9, `qa-review-learning` langkah 1 (D-060).
- **Bukti tertangkap**: `qa_flow_review.py` (sinyal: TC `tambahan-*`, revisi, Draft/Konfirmasi, peringatan mutu per learning, run & koreksi);
  selftest `tc_quality_selftest.py`.

