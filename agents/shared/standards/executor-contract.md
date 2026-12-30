# Kontrak Eksekutor — aturan yang dipegang alat eksekusi (v1, 2026-12-16)

Aturan di bawah ini ditegakkan oleh kode eksekutor (parser, `qa_plan.py`, engine `browser-qa-guard`/`mobile-qa-guard`).
Test case yang melanggarnya tetap "patuh standar" tetapi akan ditolak atau BLOCKED saat dijalankan. Karena itu TC diperiksa
terhadap kontrak ini **saat dibuat** (Tool A): `python3 scripts/qa_tc_selfcheck.py <02-testcases.md>` (juga dipanggil
`qa_readiness.py tc`). Kemampuan lingkungan diperiksa dengan `python3 scripts/qa_env_check.py`.

## 1. Role & akun

- Role ditulis `{{role:<alias>}}` dengan alias huruf kecil, angka, garis bawah (mis. `owner_vip`). Alias harus ada di
  `project.yaml › roles`; akun di `.secrets` memakai `USER_<ROLE>_<n>` / `PASS_<ROLE>_<n>` (huruf besar).
- **1 run = 1 role.** TC dengan beberapa role dijalankan sekali per role; alur berurutan antar-role dipecah A/B + `Depends on`.
- Bila satu alias role adalah awalan alias lain (`owner` vs `owner_unverified`), akun **harus** ditetapkan eksplisit per platform
  di `project.yaml › platform_accounts`; tanpa itu runner bisa mengambil akun yang salah.

## 2. Kriteria masuk (parser `tc_parser.not_ready_reason`)

- `Status: Ready`; `Draft` → BLOCKED (kecuali `qa_plan.py init --include-draft`).
- `Blocked by: —` → boleh jalan. Selain itu BLOCKED, dengan dua bentuk yang dikenali parser:
  - `Q-xx (binding layer DB/LOG saja)` → UI tetap dijalankan;
  - `Q-xx (binding android saja)` / `(binding ios saja)` / `(binding mobile saja)` → hanya run platform itu yang tertahan.
  Bentuk keterangan lain dalam kurung **tidak** dikenali dan menahan TC sepenuhnya.
- `Konfirmasi: Q-xx` **tidak** menahan TC (D-054): TC dijalankan; baris Expected berlabel `[PENDING Q-xx]`/`[ASUMSI …]` yang tidak
  sesuai dicatat `PARTIAL TEST WITH REASON` (menunggu konfirmasi), bukan FAILED, sampai pertanyaan dijawab.
- `Depends on` menunjuk ID yang ada; TC bergantung ikut BLOCKED bila induknya tidak PASSED.

## 3. Mutasi

Setiap langkah yang mengubah data diberi `[MUTATION:<kategori>]`. Engine mengklasifikasi ulang dari teks tombol/elemen memakai
kata kunci di `mcp/browser-qa/src/policy.js › CATEGORY_KEYWORDS` (urutan = kategori paling berisiko menang); daftar terkini:
`python3 scripts/qa_tc_selfcheck.py --keywords`. Label di TC tidak boleh lebih ringan dari klasifikasi engine.

| Kategori | Syarat agar dijalankan | Dampak ke TC |
| --- | --- | --- |
| `create` | mode `full`/`full_external`/`ask` | data baru memakai `{{TAG}}` (prefiks `QAAUTO`) |
| `update`, `delete` | data ber-TAG, atau record yang disebut plan & terlihat di layar, atau persetujuan eksplisit "data tanpa TAG" | sebut nama data persis di langkah |
| `state_change` | seperti update | sebut datanya |
| `external` | mode `full_external` + penerima di layar cocok dengan `QA_TEST_RECIPIENT_ALLOWLIST`/`QA_TEST_RECIPIENTS` di `.secrets` | hanya untuk pesan ke orang; penerima ditulis `{{secret:QA_TEST_RECIPIENTS#n.phone}}`; isi `Integrasi`. Submit ke sistem luar tanpa penerima orang (template ke Meta, webhook) = `create` + `Integrasi` |
| `financial` | dicentang di dialog persetujuan plan, atau `QA_FINANCIAL_SANDBOX=true` | catat di risiko efek samping; `Resources` bila ada kuota |
| `session_end` | hanya bila langkah memang logout (dideklarasikan eksplisit) | — |
| `navigation` | tombol berlabel kata kunci mutasi yang hanya membuka form (mis. "Tambah") — boleh diturunkan **di plan** | — |

- Mode `safe`: semua mutasi dilewati → TC berakhir `PARTIAL TEST WITH REASON`.
- Mobile: mutasi lewat tap koordinat/vision diblokir; koordinat ber-anchor hanya dengan kategori eksplisit dan bukti before/after.
- Network guard web membatalkan request mutasi yang tidak dideklarasikan plan.

## 4. Data & file

- Nilai di plan dikunci: `fill/select/upload/press` dijalankan dengan nilai yang sama persis dengan plan.
- Data non-sensitif `{{data.<set>.<field>}}` (sets.yaml project + overlay fitur); orang/nomor/akun `{{secret:KEY}}`;
  tanggal relatif `{{date:+Nd|format}}`; data buatan run `{{TAG}}`.
- File upload dicari berdasarkan **nama file** di `features/<fitur>/test-data/files/` lalu `runner-skill/testcase-support/fixtures/`.

## 5. Langkah manual & layer

- Langkah di luar sistem yang diuji (membaca OTP dari WhatsApp/SMS/email, menyiapkan data di backoffice) menjadi langkah
  `manual` di plan. Di TC: `Mode: semi`/`manual`. Di prompt runner QA menjawab: Enter = selesai sesuai harapan; teks = catatan;
  `gagal <alasan>` = tidak sesuai.
- Status (D-048): langkah manual **tanpa catatan QA** yang diikuti asersi otomatis (`check`/assert) → TC boleh `PASSED`.
  Ada catatan QA, atau tidak ada asersi otomatis sesudah langkah manual terakhir → maksimal `PASSED (LOW CONFIDENCE)`.
  Jawaban `gagal` → `FAILED` (product, dikonfirmasi saat review). Tanpa terminal interaktif → `BLOCKED`.
- TC `Mode: manual` dijalankan lewat lembar "Urutan Eksekusi" (`qa_manual_results.py`), bukan runner; plan runner mencatatnya
  NOT IN SCOPE.
- `[API]` dan `[DB]` hanya dijalankan bila layer dipilih untuk run (`--layers`); DB read-only lewat MCP `database-qa`.
  Layer tidak dipilih = `NOT IN SCOPE`, tidak menurunkan status.
- `[LOG]` (pesan terkirim, notifikasi) diverifikasi manual kecuali ada binding.

## 6. Lingkungan

| Kapabilitas | Dibutuhkan untuk | Diperiksa `qa_env_check.py` |
| --- | --- | --- |
| Chrome + CDP (port 9222), Playwright di `mcp/browser-qa` | web | binary, port, modul |
| adb + perangkat, Appium (port 4723), `mcp/mobile-qa` | android | jumlah perangkat, status Appium |
| binary `mcp/database-qa/bin/postgres-mcp-go`, key `DB_<FUNGSI>_*` | db | binary, nama key |
| key URL & akun role di `.secrets/<ALIAS>.env` | semua | **nama** key saja, nilai tidak ditampilkan |
| penerima uji (`QA_TEST_RECIPIENT_ALLOWLIST`/`QA_TEST_RECIPIENTS`) | TC `external` | ada/tidak |
