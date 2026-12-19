---
name: database-qa-validation
description: >-
  Validasi database read-only untuk QA lewat MCP database-qa-N (slot dari project.yaml › databases): inspeksi data dan asersi
  deterministik (PASSED/FAILED) tanpa mutasi dan tanpa full scan, untuk layer DB test case (field DB check & Capture) setelah
  run UI web/mobile atau permintaan ad-hoc. Memilih target database dengan konfirmasi bila ambigu, mendukung pencarian satu
  tabel, daftar tabel, parsial, dan kata kunci, memakai resep cheatsheet DB project, menyamarkan PII, menyimpan bukti
  db_evidence.json di folder run untuk review M5. Pakai saat user meminta validasi data database, cek isi tabel, verifikasi
  layer DB, atau asersi persistensi data (validate database, inspect table, DB check).
metadata:
  authoring: v1
---

# Database QA Validation

Memeriksa apakah data di database staging sesuai Expected `[DB]`, atau sekadar menampilkan isi data untuk user, dengan jaminan
read-only dari server MCP. Hasilnya menjadi bukti yang dipakai reviewer untuk menutup status layer DB.

Acuan: `agents/shared/CORE_RULES.md`, `agents/shared/standards/testcase.md` (`DB check`, `Capture`),
`standards/status-verdict-evidence.md`.

## Masukan & keluaran

| | Artefak |
| --- | --- |
| Masukan | TC dengan `DB check`/`Capture`/Expected `[DB]` di `02-testcases.md`; `runs/<run>/run_results.json` run UI; permintaan ad-hoc user |
| Knowledge | `projects/<slug>/project.yaml › databases` (alias `db:<nama>`, urutan = slot MCP), `projects/<slug>/knowledge/db/db-validation-cheatsheet.md` |
| Keluaran | `runs/<run>/db_evidence.json` (konteks run/TC) atau tabel ringkas di chat (inspeksi ad-hoc) |

## Langkah

1. **Cek koneksi.** `npm run qa:env -- --need db` → baris `db:<nama> -> MCP database-qa-N`. Server tidak terhubung → minta user
   restart klien dan memeriksa daftar MCP; kredensial DB hanya diisi user di `.secrets/<ALIAS>.env`.
2. **Tentukan target DB.** Dari `DB check` atau permintaan user. Tidak disebut dan ada >1 database → tanya user dengan daftar
   alias dari `project.yaml` (tanpa host/DSN).
3. **Kumpulkan kunci.** Dalam konteks run: baca nilai `Capture` dan TAG dari `run_results.json` run UI. Detail kurang → tanya
   sekali atau biarkan PARTIAL ("detail DB tidak tersedia").
4. **Cek resep.** Ada resep cocok di cheatsheet → ikuti urutan tabelnya.
5. **Cari & periksa** sesuai bentuk permintaan (`references/search-and-assert.md`): metadata dulu, kolom eksplisit, `LIMIT`,
   hanya tabel yang relevan. Sistem async → ulangi sampai `timeout`.
6. **Nilai hasil.** Ada expected → asersi per kolom (PASSED/FAILED); tanpa expected → inspeksi.
7. **Simpan bukti** (konteks run/TC) ke `runs/<run>/db_evidence.json` (`references/evidence-and-review.md`).
8. **Ringkasan ke user** dan arahkan ke review M5 untuk menutup status TC.

## Aturan inti

- **Read-only.** Tidak ada INSERT/UPDATE/DELETE/DDL; server menolaknya dan AI tidak mencoba jalan lain (tidak ada `psql` atau
  klien DB langsung). Hanya lewat MCP `database-qa-N`.
- **Tanpa asumsi target.** DB, tabel, dan kolom tidak ditebak; skema dibaca dari metadata sebelum query.
- **Tanpa full scan.** Kolom eksplisit + `LIMIT`; pencarian kata kunci dibatasi 3–5 tabel kandidat.
- **PII.** Data orang tidak ditampilkan utuh di chat atau ditulis di artefak; query memakai nilai Capture, bukan data orang literal.
- **Status lewat review.** Hasil DB tidak mengubah `report_data.json` langsung; reviewer memakai `db_evidence.json` di `review.json`.
- **Cheatsheet milik user.** Tidak ditambah atau diubah tanpa diminta.

## Ringkasan akhir (format)

```text
DB check <fitur> · run <run-id> · target db:<nama> (database-qa-N)
TC: PASSED a · FAILED b · belum bisa dicek c (alasan)
Bukti: runs/<run>/db_evidence.json — tutup status lewat qa_review.py <run> (review M5)
```

## Referensi

- `references/search-and-assert.md` — empat bentuk pencarian, contoh query, resep, mode inspeksi/asersi, async.
- `references/evidence-and-review.md` — sumber kebutuhan DB, format `db_evidence.json`, penggabungan ke status TC.
- `mcp/database-qa/README.md` — arsitektur pengaman dan daftar tool server.
