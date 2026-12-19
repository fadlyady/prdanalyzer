# Kalimat runner-ready untuk runner CLI legacy (dipindah dari standards/testcase.md §6, 2026-12-16)

Bagian ini hanya untuk run cepat dengan runner CLI tanpa plan. Untuk eksekusi yang disepakati, tetap tulis TC sebagai niat uji dan letakkan detail UI di plan.

Supaya TC bisa dijalankan dan diverifikasi otomatis tanpa ditebak, tulis Steps dan Expected `[UI]` dengan pola berikut.
Cek dulu dengan `node agents/skills/browser-qa-execution/scripts/universal_executor.js <file> --lint` (tanpa browser):
setiap TC diprediksi `RUNNABLE` / `BLOCKED` / `PARTIAL` / `LOW CONFIDENCE` beserta langkah yang perlu ditulis ulang.

| Kebutuhan | Pola langkah |
| --- | --- |
| Navigasi | `Akses menu A > B > C.` |
| Isi field | `Pada input "Label/placeholder", masukkan "nilai".` |
| Buka dropdown | `Klik dropdown filter "Nama dropdown".` |
| Pilih opsi | `Pilih opsi "Label persis di UI".` / `Cari dan pilih opsi "Label".` |
| Klik | `Klik tombol "Label persis".` (label selalu dalam kutip) |
| Checkbox | `Tekan checkbox pada data pertama` / `… pilih semua` |
| Tunggu | `Tunggu hingga loading selesai.` / `Tekan Enter.` |

- Kondisi awal (sudah login, data tersedia) masuk **Precondition**, bukan Steps.
- Label opsi/tombol ditulis **persis** seperti di UI (mis. `"Opsi A/Opsi B"`, bukan singkatan `"Opsi A"`). Beda nama = TC perlu disesuaikan, bukan defect.
- Langkah yang mengubah data tetap diberi `[MUTATION:<kategori>]`.

| Expected `[UI]` | Arti verifikasi |
| --- | --- |
| `Seluruh baris kolom "C" mengandung "v"` | setiap baris memuat v (substring, tidak peka huruf) — untuk pencarian |
| `Seluruh baris kolom "C" hanya menampilkan "V"` | setiap baris bernilai V utuh ("Active" ≠ "Inactive") — untuk status/enum |
| `Tidak ada data … "V"` | tidak satu baris pun memuat V |
| `… selain "V" tidak ditampilkan` | setiap baris memuat V |
| `Jika tidak ada … ("Pesan kosong")` | dicek hanya saat tabel kosong |
| `Muncul pesan "Teks"` | teks tampil di halaman |
| `Indikator loading muncul … selesai` | lulus bila runner mengamati indikator loading muncul lalu hilang |
| `Jumlah data ter-update …` | lulus bila isi tabel berubah setelah filter/pencarian |
| `Data … lain tidak ditampilkan` | setiap baris terkait nilai filter/pencarian terakhir |

Kalimat lain tanpa teks teramati (mis. "data bisa diaktifasi") tidak bisa dibuktikan otomatis → `PASSED (LOW CONFIDENCE)`
atau `PARTIAL`; ganti dengan teks/pesan yang benar-benar tampil.
