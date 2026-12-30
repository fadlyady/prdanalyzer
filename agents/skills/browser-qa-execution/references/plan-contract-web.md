# Plan web sebagai kontrak (qa-plan/v1)

Satu persetujuan di awal per run per app; setelah itu yang tertulis di plan jalan tanpa ditanya, yang tidak tertulis ditolak.
Kontrak eksekutor umum: `agents/shared/standards/executor-contract.md`. Skema & perintah: docstring `scripts/qa_plan.py`.

## Isi langkah

- **Kunci nilai:** `fill/select/upload` wajib `value` dan dikirim persis sama. Data di luar plan = `PLAN_VIOLATION`.
- **Rujukan data** (diresolve guard; nilai rahasia tidak pernah tampil ke AI/log): `{{TAG}}`, `{{secret:KEY}}`,
  `{{secret:KEY#n.name}}`, `{{secret:KEY#n.phone}}`, `{{date:+35d}}` / `{{date:+35d|id-long}}` / `{{date:+35d|months-ahead}}`,
  `{{lit:1}}` untuk teks berkurung kurawal ganda. Boleh di `value`, `target`, `selector`, `check.expected`.
  Data orang/penerima/nomor dari `.secrets` tidak boleh literal (validator menolak).
- **Target:** dari registry (`qa_selectors.py lookup`), atau `qa_snapshot` (role+name / testId / placeholder / text).
  `navigate` memakai `path`/`urlVar`, bukan URL lengkap. Selector boleh lewat `selector` atau `target.selector`.
- **Langkah opsional & cek:** `"optional": true` (dilewati bila elemen tidak ada) dan
  `"check": [{"assert": "<tipe>", "expected": "..."}]` (dijalankan sebagai `qa_assert_element`). `toast_seen` menangkap toast
  sejak aksi terakhir walau sudah hilang. Expected P1/P2 tanpa `check` → hasil maksimal `PASSED (LOW CONFIDENCE)`
  (`validate` memberi peringatan).
- **Dialog:** `beforeunload`/alert diterima otomatis, confirm/prompt ditolak; semua dicatat. Aksi `delete`/`state_change`
  yang memunculkan dialog konfirmasi wajib diikuti langkah konfirmasi/tutup (`validate` memberi peringatan).
- **Akun:** role dengan >1 akun di `project.yaml` wajib `account` (atau `platform_accounts`) agar tidak ambigu.

## Mutasi

- Deklarasi per langkah: `mutation: {category, record?, lifecycle?, keep?, teardown?, allowUntagged?, data?}`.
  Kategori: `create`, `update`, `delete`, `state_change`, `external` (pesan ke orang), `financial`, `session_end`, `navigation`.
  Kirim/submit ke sistem luar tanpa penerima manusia = `create` + Integrasi (bukan `external`).
- Tombol yang teksnya terbaca mutasi tetapi tidak dideklarasikan → `CATEGORY_MISMATCH` (dijalankan tanpa jendela mutasi; request
  mutasi dibatalkan network guard). `financial`, `session_end`, `external` tanpa deklarasi = `PLAN_VIOLATION`.
- Data dibuat run memuat `{{TAG}}`. Edit/hapus/ubah status hanya pada `mutation.record` (dicocokkan dari baris tabel atau form).
  Data tanpa TAG hanya bila `allowUntagged` + `data` tertulis di skenario TC.
- Data terjadwal (`lifecycle: "scheduled"`): `python3 scripts/qa_plan.py add-teardown <plan>` membuat kasus `TD-nn` (nonaktifkan).
  Data yang harus tetap aktif: `"keep": true`.
- Aturan keras (tidak bisa disetujui): host production (`QA_PROD_HOSTS_DENY`) selalu ditolak dan keluar staging memaksa safe;
  finansial hanya bila dicentang terpisah di dialog (atau `QA_FINANCIAL_SANDBOX=true`); kirim/broadcast hanya ke penerima data uji
  di `.secrets` (`QA_TEST_RECIPIENT_ALLOWLIST`, `QA_TEST_RECIPIENTS`, `QA_SAMPLE_CUSTOMER`, dicek dari teks layar termasuk nilai input)
  dan bila izin kirim dicentang; logout hanya `session_end`.
- Network guard membatalkan PUT/PATCH/DELETE/GraphQL mutation di luar aksi yang disetujui (ikon, dropdown, keyboard, autosave).

## Persetujuan

`node scripts/qa_plan_approve.mjs <plan>` di komputer user: **Full testing** / **Dibatasi (hanya-baca)** / Tolak, centang terpisah
untuk finansial dan izin kirim. Berlaku satu run, `QA_PLAN_APPROVAL_TTL_HOURS` (default 24 jam), hanya untuk app (alias + host) itu.
Plan diubah = setujui ulang (dialog menampilkan perbedaannya). Granularitas: `plan` (mutasi yang dideklarasikan langsung jalan),
`tc` (dialog sekali per TC), `action` (dialog per aksi). Dibatasi = safe: langkah mutasi menjadi `PARTIAL TEST WITH REASON`.

## Audit run (otomatis)

`actions.jsonl` & `mutation_ledger.jsonl` berantai hash (nilai disamarkan), `data_inventory.json` (data dibuat/diubah/dihapus/terkirim
+ status teardown), `approval.json`, `plan_conformance.json`. `qa_mcp_report.py` memverifikasi rantai; log diubah atau pelanggaran
plan/guard = run INVALID, verdict ditahan sampai reviewer mengakui (`acknowledge_violations`).
