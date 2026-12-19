# Browser, sesi, URL, dan akun (web)

Dikerjakan runner/MCP, bukan AI. Bagian ini menjelaskan perilakunya agar pesan runner bisa diteruskan ke user dengan benar.

## Browser & sesi

- Chrome QA memakai port CDP 9222. Belum terbuka → mesin mencari binary Chrome (macOS, Windows, Linux) dan meluncurkannya dengan
  profil khusus QA, `--start-maximized`.
- Tab yang sudah ada **tidak dipakai dan tidak ditutup** (bisa milik aplikasi atau run lain). Runner/MCP selalu membuat sesi
  terisolasi sendiri (cookie, storage, cache kosong) untuk satu role/akun per run.
- Akhir run: semua sesi run ditutup (login tidak tersimpan di profil). Chrome ditutup bila diluncurkan runner/MCP atau tidak ada
  tab lain berisi halaman. Sesi putus di tengah run → TC berjalan & sisanya BLOCKED (bukan FAILED).
- Target tidak bisa diakses → semua TC BLOCKED (environment), laporan tetap dibuat.

## URL target

- Nama variabel URL ada di `projects/<slug>/project.yaml` (surface) atau dipilih dengan `--url-var <NAMA>`; nilainya hanya dibaca
  mesin dari `.secrets/<ALIAS>.env`. AI tidak membuka file itu. Domain allowlist staging diperiksa setiap navigasi.
- Variabel belum ada → minta user menambahkannya sendiri ke `.secrets/<ALIAS>.env` (contoh nama: `E2E_BASE_URL_STAGING`).
  `npm run qa:env -- --need web` menunjukkan apa yang kurang.

## Akun & role

- Role dari plan (1 run = 1 role); akun dari `project.yaml › roles` (alias `OWNER_1`, dst.). Role dengan >1 akun wajib `account`
  di plan atau `--account <suffix>`; tanpa itu `validate` memberi peringatan dan runner menolak menebak.
- Akun belum ada → TC role itu BLOCKED; beri tahu user untuk melengkapi `.secrets` atau memilih role lain.
- Login diverifikasi (`LOGIN_OK`). Form login tidak muncul di sesi baru → akun tidak bisa dipastikan → TC BLOCKED.
- Lease: runner mengunci akun di `projects/<slug>/.locks` selama run (hanya mencegah dua run bersamaan di komputer yang sama).
  Akun sedang dipakai → runner berhenti dengan nama pemegang lease. Lease yatim: `npm run qa:resource -- release <fitur> --account <AKUN>`;
  `--force-lease` hanya bila yakin run lain sudah berhenti.
