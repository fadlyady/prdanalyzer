# Arsip runner CLI lama browser (dipindah 2026-12-16, CS-30)

Isi folder ini **tidak dipakai untuk run baru**. Jalur resmi: plan qa-plan/v1 → `npm run qa:ready` → `npm run qa:run:web`
(lihat `agents/skills/browser-qa-execution/SKILL.md`). Disimpan sebagai rujukan sejarah dan untuk membaca run lama.

| File | Isi |
| --- | --- |
| `universal_executor.js` | runner CLI tanpa plan (menebak langkah dari kalimat TC) |
| `test_runner_bridge.js` | peluncuran Chrome & bantuan runner CLI di atas |
| `runner-cli-sentences.md` | pola kalimat langkah/expected yang dikenali runner CLI |

Catatan: path di dalam skrip masih mengacu lokasi lama (`agents/skills/browser-qa-execution/scripts/`); bila perlu dijalankan
untuk investigasi, salin kembali sementara ke lokasi itu dan jangan di-commit.

## Perilaku runner CLI (salinan dari SKILL.md sebelum CS-30)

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
