# Standar Test Case (M2) — Kontrak Bersama Semua Eksekutor (v2, 2026-12-16)

TC menyatakan niat uji dan hasil teramati per layer dalam bahasa pengguna. Cara teknis (selector, route, endpoint,
query) diambil dari binding di `projects/<slug>/knowledge/<layer>/`. Markdown `02-testcases.md` adalah sumber
kebenaran (kanonik); Excel adalah hasil ekspor **mengikuti template di repo** (§4). Strategi eksekusi per TC: `execution-plan.md`.

## 1. Field wajib (header selalu `- **Nama**:` tanpa tambahan dalam kurung)

| Field | Isi |
| --- | --- |
| Heading | `### <ID>: <judul>` dengan ID `<PLATFORM atau ALL>-<MODUL>-<SUB>-<TIPE>-<SEQ>` (immutable). TIPE: POS, NEG, BVA, SEC, CON, EXP |
| Covers | `AC-xx`, `RSK-xxx`, `Q-xx` |
| Priority / Type / Status | `P1`–`P4` / Functional, Negative, Boundary, Security, Concurrency, Exploratory / Draft, Ready, Deprecated (usang: tidak dijadwalkan; alasan di `Blocked by`) |
| Platforms | `web`, `android`, `ios`, `api`, `db` (satu atau lebih) |
| Layers | layer yang punya expected: `UI`, `API`, `DB`, `LOG` |
| Role | `{{role:<alias>}}` (mis. `{{role:owner}}`); jangan tulis akun asli. Skenario sama untuk beberapa role: `{{role:owner}}, {{role:agent}}` (dijalankan di run setiap role, harus lolos di semua) |
| Blocked by | `Q-xx` / `assumption` / `—` (bukan `—` → TC tidak dijalankan = BLOCKED; `Q-xx (binding layer DB/LOG saja)` tidak menahan UI) |
| Depends on | opsional: ID bagian TC lain yang harus PASSED lebih dulu di run lain (alur lintas role dipecah A/B), mis. `WEB-ORD-ASG-POS-001A` |
| Test data | `{{data.<set>}}` dari `projects/<slug>/data/sets.yaml` (data non-sensitif); data orang/penerima/nomor/akun dari file data uji `.secrets/<ALIAS>.env` lewat `{{secret:KEY}}` / `{{secret:KEY#n.name}}` / `{{secret:KEY#n.phone}}` (nilai tidak pernah ditulis di TC); tanggal relatif `{{date:+35d\|id-long}}`; data buatan run memakai `{{TAG}}`. Kelengkapan dicek `qa_readiness.py tc` (data di-skip → `Blocked by: data ...`) |
| Precondition | kondisi awal bernomor |
| Steps | aksi niat pengguna bernomor; langkah mutasi diberi `[MUTATION:<create|update|delete|state_change|external|financial|session_end>]`; langkah yang memakai kuota diberi `[USES:<jenis>]` (jenis dari `resources.yaml`, mis. `[USES:saldo]`). Ubah/hapus data yang SUDAH ADA wajib menyebut datanya (nama/nilai) di skenario — hanya data yang tertulis yang boleh disentuh |
| Expected | baris per layer: `[UI] ...`, `[API] ...`, `[DB] ...`, `[LOG] ...`, masing-masing diakhiri label sumber |
| Capture | nilai runtime untuk layer lain, mis. `order_id ← nomor order pada [UI]` |
| DB check | opsional, terstruktur: `target=db:main; tabel=<t>; kunci=<k>; kondisi=<...>; timeout=60s` |
| Description | 1–2 kalimat tujuan TC (kolom `description` template) |
| Tags | daftar label, mis. `smoke, regresi`; wave & exec class ditambahkan otomatis saat ekspor |
| Exec class / Integrasi / Mode / Setup group / Chain / Resources / Window | strategi eksekusi — definisi & aturan di `execution-plan.md` §1–§2 |
| Eksekusi | **diisi skrip** (`qa_exec_plan.py build`): `W1 · #012 · 6 mnt · hari 2` — jangan diisi manual |
| X <kolom> | kolom tambahan dari template (`from: ai` di `template.map.yaml`); isi sesuai instruksi `tc_template.py describe` |

Navigasi ditulis lewat menu/layar ("Buka menu Pengaturan > Profil"), bukan URL/route, kecuali route terdokumentasi.
Endpoint, tabel, dan menu hanya boleh ditulis bila ada di knowledge profil atau dokumen sumber; selain itu narasi fungsional.

## 2. Contoh (agnostik)

```markdown
### ALL-ORD-CHKO-POS-001: Checkout dengan saldo cukup menghasilkan order lunas
- **Covers**: AC-03, RSK-002
- **Priority**: P1 | **Type**: Functional | **Status**: Ready
- **Description**: Memastikan pembeli dengan saldo cukup dapat menyelesaikan checkout dan order tercatat lunas.
- **Tags**: checkout
- **Platforms**: web, android, db
- **Layers**: UI, API, DB
- **Role**: {{role:buyer}}
- **Blocked by**: —
- **Test data**: {{data.buyer_balance_ok}}, {{data.product_a}}
- **Exec class**: core (alasan: pembayaran adalah inti alur checkout) | **Integrasi**: payment-gateway | **Mode**: auto
- **Setup group**: SG-01 saldo cukup
- **Resources**: saldo:1@buyer
- **Precondition**:
  1. Saldo akun {{data.buyer_balance_ok}} lebih besar dari harga {{data.product_a}}.
- **Steps**:
  1. Buka detail produk {{data.product_a.name}}.
  2. Pilih Beli.
  3. Konfirmasi pembayaran. [MUTATION:financial] [USES:saldo]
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

## 4. Ekspor Excel — mengikuti template di repo (D-030)

Format Excel **tidak** ditulis di standar ini. Kolom, urutan, nama, domain nilai, dan gaya diambil dari template aktif
`agents/shared/templates/testcase/<template>/template.xlsx` lewat `template.map.yaml` (default di `registry.yaml`, bisa ditimpa
`project.yaml › testcase_template`).

- `python3 scripts/tc_template.py check` → template & mapping sinkron (template berubah = merah + daftar selisih).
- `python3 scripts/tc_template.py describe` → field yang wajib diisi & domain nilai (dibaca skill saat menulis TC).
- `python3 scripts/tc_template.py export <02-testcases.md>` → `<slug>_<fitur>_02-testcases.xlsx`; lalu `verify`.
- Template berubah → `inspect` mengusulkan mapping baru → user mengonfirmasi → tidak ada perubahan prompt/skill.
- Status hasil uji per TC ditulis ke kolom paling kanan "Status Hasil Uji" (`result_column`) oleh `qa_tc_status.py` (D-038).

## 5. Eksekusi: kesepakatan, role & kriteria masuk

- **TC = niat uji** (apa yang diuji & hasil teramati). **Plan per run = kesepakatan eksekusi** (bagaimana tepatnya: elemen UI dari knowledge, data terisi, mutasi terdaftar). Plan dibuat dari TC (`scripts/qa_plan.py init`), divalidasi (langkah plan ↔ langkah TC), lalu **disetujui user di awal** (`scripts/qa_plan_approve.mjs`) — persetujuan ini sekaligus izin mutasi. Langkah/mutasi di luar plan tidak dijalankan.
- **1 run = 1 role.** TC multi-role masuk ke plan setiap role; TC role lain = NOT IN SCOPE pada run itu. Alur yang melibatkan beberapa role (A membuat → B memverifikasi) **dipecah** jadi bagian A/B dengan `Depends on`; run B memakai TAG data dari run A.
- **Kriteria masuk eksekusi:** `Status: Ready`, `Blocked by: —`, platform cocok, akun role tersedia, data uji tersedia. Tidak terpenuhi → BLOCKED (bukan FAILED).
- **Ringkasan fitur:** `python3 scripts/qa_feature_summary.py <fitur>` menggabungkan hasil terbaru setiap TC per role/platform (terburuk menang; role belum dijalankan = BLOCKED).


## 6. Kalimat runner-ready (runner CLI legacy)

Dipindah ke `agents/_archive/browser-qa-execution-legacy/runner-cli-sentences.md` (arsip; hanya untuk runner CLI lama tanpa plan).
