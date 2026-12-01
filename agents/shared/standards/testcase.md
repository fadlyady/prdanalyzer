# Standar Test Case (M2) — Kontrak Bersama Semua Eksekutor

TC menyatakan niat uji dan hasil teramati per layer dalam bahasa pengguna. Cara teknis (selector, route, endpoint,
query) diambil dari binding di `projects/<slug>/knowledge/<layer>/`. Markdown `02-testcases.md` adalah sumber
kebenaran; Excel adalah hasil ekspor.

## 1. Field wajib (header selalu `- **Nama**:` tanpa tambahan dalam kurung)

| Field | Isi |
| --- | --- |
| Heading | `### <ID>: <judul>` dengan ID `<PLATFORM atau ALL>-<MODUL>-<SUB>-<TIPE>-<SEQ>` (immutable). TIPE: POS, NEG, BVA, SEC, CON, EXP |
| Covers | `AC-xx`, `RSK-xxx`, `Q-xx` |
| Priority / Type / Status | `P1`–`P4` / Functional, Negative, Boundary, Security, Concurrency, Exploratory / Draft, Ready |
| Platforms | `web`, `android`, `ios`, `api`, `db` (satu atau lebih) |
| Layers | layer yang punya expected: `UI`, `API`, `DB`, `LOG` |
| Role | `{{role:<alias>}}` (mis. `{{role:owner}}`); jangan tulis akun asli. Skenario sama untuk beberapa role: `{{role:owner}}, {{role:agent}}` (dijalankan di run setiap role, harus lolos di semua) |
| Blocked by | `Q-xx` / `assumption` / `—` (bukan `—` → TC tidak dijalankan = BLOCKED; `Q-xx (binding layer DB/LOG saja)` tidak menahan UI) |
| Depends on | opsional: ID bagian TC lain yang harus PASSED lebih dulu di run lain (alur lintas role dipecah A/B), mis. `WEB-ORD-ASG-POS-001A` |
| Test data | `{{data.<set>}}` dari `projects/<slug>/data/sets.yaml` (data non-sensitif); data orang/penerima/nomor/akun dari file data uji `.secrets/<ALIAS>.env` lewat `{{secret:KEY}}` / `{{secret:KEY#n.name}}` / `{{secret:KEY#n.phone}}` (nilai tidak pernah ditulis di TC); tanggal relatif `{{date:+35d\|id-long}}`; data buatan run memakai `{{TAG}}`. Kelengkapan dicek `qa_readiness.py tc` (data di-skip → `Blocked by: data ...`) |
| Precondition | kondisi awal bernomor |
| Steps | aksi niat pengguna bernomor; langkah mutasi diberi `[MUTATION:<create|update|delete|state_change|external|financial|session_end>]`. Ubah/hapus data yang SUDAH ADA wajib menyebut datanya (nama/nilai) di skenario — hanya data yang tertulis yang boleh disentuh |
| Expected | baris per layer: `[UI] ...`, `[API] ...`, `[DB] ...`, `[LOG] ...`, masing-masing diakhiri label sumber |
| Capture | nilai runtime untuk layer lain, mis. `order_id ← nomor order pada [UI]` |
| DB check | opsional, terstruktur: `target=db:main; tabel=<t>; kunci=<k>; kondisi=<...>; timeout=60s` |

Navigasi ditulis lewat menu/layar ("Buka menu Pengaturan > Profil"), bukan URL/route, kecuali route terdokumentasi.
Endpoint, tabel, dan menu hanya boleh ditulis bila ada di knowledge profil atau dokumen sumber; selain itu narasi fungsional.

## 2. Contoh (agnostik)

```markdown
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

## 3. Pemilihan eksekutor & binding

1. Eksekutor mengambil TC bila salah satu `Platforms` miliknya, dan hanya memvalidasi layer yang ia kuasai; layer lain
   dicatat `NOT IN SCOPE` pada run itu.
2. Binding belum ada → TC berstatus `BLOCKED (binding)`; jangan menebak selector/endpoint/tabel.
3. Status akhir per TC = gabungan run per layer (UI dari run web + DB dari run DB).
4. `Capture` meneruskan nilai antar eksekutor (pengganti `execution_context.json`).

## 4. Ekspor Excel (D6)

`python3 scripts/tc_export_xlsx.py projects/<slug>/features/<fitur>/02-testcases.md` → `02-testcases.xlsx`, sheet `Test Cases`.
15 kolom lama **tidak diubah** (urutan, nama — termasuk `decription` — dan isi), lalu 6 kolom baru di kanan:

| # | Kolom | Sumber |
| --- | --- | --- |
| 1–15 | project_id, suite_id, unique_id, title, decription, precondition, priority, type, status, tags, steps, step_desc, expected_desc, is_automated, user_story | format lama |
| 16 | platforms | `Platforms` |
| 17 | layers | `Layers` |
| 18 | role | `Role` |
| 19 | covers | `Covers` |
| 20 | blocked_by | `Blocked by` |
| 21 | test_data | `Test data` |

Untuk tools internal yang hanya menerima 15 kolom, hapus kolom 16–21. `--verify` membandingkan Excel vs Markdown 1-ke-1.

## 5. Eksekusi: kesepakatan, role & kriteria masuk

- **TC = niat uji** (apa yang diuji & hasil teramati). **Plan per run = kesepakatan eksekusi** (bagaimana tepatnya: elemen UI dari knowledge, data terisi, mutasi terdaftar). Plan dibuat dari TC (`scripts/qa_plan.py init`), divalidasi (langkah plan ↔ langkah TC), lalu **disetujui user di awal** (`scripts/qa_plan_approve.mjs`) — persetujuan ini sekaligus izin mutasi. Langkah/mutasi di luar plan tidak dijalankan.
- **1 run = 1 role.** TC multi-role masuk ke plan setiap role; TC role lain = NOT IN SCOPE pada run itu. Alur yang melibatkan beberapa role (A membuat → B memverifikasi) **dipecah** jadi bagian A/B dengan `Depends on`; run B memakai TAG data dari run A.
- **Kriteria masuk eksekusi:** `Status: Ready`, `Blocked by: —`, platform cocok, akun role tersedia, data uji tersedia. Tidak terpenuhi → BLOCKED (bukan FAILED).
- **Ringkasan fitur:** `python3 scripts/qa_feature_summary.py <fitur>` menggabungkan hasil terbaru setiap TC per role/platform (terburuk menang; role belum dijalankan = BLOCKED).

## 6. Kalimat runner-ready (eksekutor web CLI — opsional)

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
