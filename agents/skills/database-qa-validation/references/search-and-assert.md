# Pencarian data & asersi (read-only, tanpa full scan)

Semua query lewat MCP `database-qa-<N>` (slot = urutan entri di `project.yaml › databases` profil aktif; `npm run qa:env -- --need db`
menampilkan pemetaan `db:<nama> -> MCP database-qa-N`). Tool utama: `assert_record`, `search_tables`, `execute_sql`,
`list_schemas`, `list_objects`, `get_object_details`, `explain_query`.

Pengaman di server (bukan tanggung jawab AI, tetapi jangan dicoba dilewati): transaksi read-only, satu statement, allowlist AST
statement & fungsi, kredensial SELECT-only. Kolom sensitif (password, token, secret, otp, card) dimasking `[REDACTED_PII]`.

## Empat bentuk permintaan

| Bentuk | Contoh | Cara |
| --- | --- | --- |
| 1. DB + satu tabel + kunci | "cek tabel `orders` untuk nomor order X di `db:main`" | `get_object_details` (pastikan kolom) → `assert_record` / `execute_sql` dengan kolom eksplisit dan `LIMIT 10` |
| 2. DB + daftar tabel + kunci | "cari order X di `orders`, `order_items`, `shipments`" | cari kolom relasi tiap tabel, `search_tables` hanya pada daftar itu (`LIMIT 5`); tabel lain tidak disentuh |
| 3. Parsial | tabel tanpa DB, atau DB tanpa tabel | tabel tanpa DB → tanya DB yang mana (daftar dari `project.yaml`); DB tanpa tabel → bentuk 4 |
| 4. Kata kunci saja | "cari data terkait INV-123" | pastikan DB dulu; baca metadata `information_schema.columns` untuk kolom kandidat (`LIMIT 20`), pilih 3–5 tabel paling relevan, query masing-masing `LIMIT 5` |

Contoh query yang benar (kolom eksplisit, parameter dari Capture, tanpa data orang literal):

```sql
SELECT id, status, amount, updated_at FROM orders WHERE order_no = '<nilai Capture>' LIMIT 10;
```

`SELECT *` tanpa batas, query beruntun ke banyak tabel, dan `EXPLAIN ANALYZE` tidak dipakai.

## Resep berulang

Sebelum menelusuri skema, cek `projects/<slug>/knowledge/db/db-validation-cheatsheet.md` (template:
`projects/_template/knowledge/db/db-validation-cheatsheet.md`). Bila ada resep yang cocok, ikuti urutan tabelnya.
File ini diisi **manual oleh user**; AI tidak menambah atau mengubah resep tanpa diminta.

## Dua mode hasil

- **Inspeksi** (tanpa expected): tampilkan tabel ringkas (target DB, tabel, kolom yang relevan), tanpa status PASSED/FAILED.
- **Asersi** (ada expected): bandingkan per kolom.

```text
[PASSED] db:main.orders — status: expected "PAID" | actual "PAID" (cocok); amount: expected 50000 | actual 50000 (cocok)
[FAILED] db:main.orders — status: expected "PAID" | actual "PENDING" (tidak cocok)
```

Sistem async (queue, webhook): ulangi pengecekan sampai `timeout` di `DB check` (default 60 s, interval 5 s) sebelum FAILED.
Email, nomor telepon, dan nama orang tidak ditampilkan utuh di chat walau engine belum memaskingnya.
