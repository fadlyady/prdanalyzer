# Inspeksi UI live (read-only)

Dipakai hanya bila Gate 0 (`qa_knowledge.py coverage`) meminta dan user menyetujui. Tujuannya mencegah selisih antara dokumen
dan aplikasi staging (menu, CTA, form, rute). Tidak ada data yang diubah kecuali user mengizinkan satu aksi tertentu.

## 1. Jalur alat

| Jalur | Kapan | Catatan |
| --- | --- | --- |
| MCP `browser-qa-guard` mode `safe` (`qa_init_browser`, `qa_navigate`, `qa_snapshot`, `qa_read_text`, `qa_probe_targets`) | default | network guard aktif; mutasi diblokir engine |
| Crawler menu `scripts/inspect_menu_structure.js` / `npm run browser:inspect` | menelusuri seluruh menu sekaligus | membaca URL & kredensial lewat `scripts/lib/qa-env.cjs`; pasif; label khas app lewat `--popover-trigger` / `--reset-path` |
| Probe mobile `mcp/mobile-probe/` | knowledge mobile kosong/berubah build | dijalankan user di Mac, read-only |

## 2. Resolusi sebelum membuka halaman

1. **Browser sudah terbuka (CDP aktif):** tampilkan judul & URL tab aktif, tanyakan: pakai tab ini / tab baru ke URL target /
   pilih tab lain. Jangan memakai tab kerja lain (email, tracker, tools internal) tanpa persetujuan.
2. **Browser belum terbuka:** tanyakan **nama key** URL target di `.secrets/<ALIAS>.env` (mesin menampilkan nama key dan host
   tersamar, nilai tidak ditampilkan). Belum ada → minta user menambahkannya sendiri ke file rahasia.
3. **Cakupan:** spesifik menu (minta URL/path) atau semua menu.
4. **Role & kredensial:** role dari skenario; tanpa role → owner (hierarki menu terlengkap).
   - Lebih dari satu akun untuk role itu (`USER_<ROLE>_1`, `_2`) → tanyakan akun mana; jangan menebak.
   - Akun role tidak ada → minta user menambah `USER_<ROLE>_<n>`/`PASS_<ROLE>_<n>`; jangan memakai kredensial dari chat.
   - Sesi aktif berbeda role → tanyakan: ganti akun atau lanjut dengan role aktif.
5. **OTP/2FA/CAPTCHA saat login:** minta user menyelesaikannya di jendela browser, lalu lanjut setelah user mengonfirmasi.

## 3. Aturan penelusuran

- **Kelompok menu:** catat label grup sidebar dan kelompokkan menu di bawahnya.
- **Elemen navigasi non-standar:** komponen UI modern sering merender item menu sebagai `span[role="link"]` atau `div` dengan
  kelas `menu-button`, bukan `a`/`button`. Selector pencarian mencakup `[class*="menu-button" i]`, `[data-sidebar="menu-button"]`,
  `span[role="link"]`, `button`, `a`; klik langsung pada elemen itu agar routing SPA terpanggil.
- **CTA mandiri di sidebar** (mis. "Buat <entitas>") dicatat sebagai `sidebar-action-cta` dengan `isMutation: true`, tidak diklik.
- **Eksplorasi dalam halaman:** buka popover aksi utama dan catat opsinya; buka aksi baris pertama tabel (ikon gear/titik tiga)
  dan sub-view baca; buka modal/form pembuatan untuk mendata field, placeholder, tipe, dropdown, dan tombol. Tutup dengan Escape
  atau "Batal" — **tidak pernah submit**.

## 4. Gerbang submit

Alur yang hanya bisa dilihat dengan submit (create, edit, delete, nonaktifkan, batalkan transaksi) → berhenti dan tanyakan:
modul, tombol, jenis aksi, dan data yang akan berubah di staging. Diizinkan → jalankan aksi itu saja (data diberi TAG).
Ditolak → tutup aman dan catat metadata form yang terlihat.

## 5. Penyimpanan knowledge

- Folder per run: `projects/<slug>/knowledge/web/live-analyzer/<app>/<YYYYMMDD_HHMMSS>/`, file per menu
  `menu_structure_<grup>_<menu>_<ts>.md/.json` + pointer `_latest`.
- Di level app: `latest.md`, `latest.json`, `latest_run.json` (run, alias, `surface`, mode read-only, role, rute, jumlah submit).
  Isi `surface` agar `qa_knowledge.py` memetakan run ke surface (atau `live_app` di `project.yaml`).
- **Drift:** bila ada run sebelumnya, bandingkan dan laporkan menu baru, menu hilang/berpindah, label CTA berubah; tempel
  ringkasannya di `latest.md`.
- Hasil dirujuk di analisa dengan `[UI-LIVE <run>]`; screenshot manual `[UI-SHOT <file>]`.

## 6. Grounding mobile

- Sumber: `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md` (layar, cara mencapai, jebakan, known issue) dan
  `knowledge/mobile/live-analyzer/<package>/<ts>/`. Satu folder = satu package; jangan memakai knowledge app lain.
- Knowledge belum ada atau build berubah → minta user menjalankan probe read-only. Tanpa grounding: klaim layar diberi `[ASUMSI]`
  dan masuk `01-questions.md`.
- Catat per role: akun yang dibutuhkan (1 run = 1 role), data per role, dan alur lintas role (dipecah A/B di test case).
