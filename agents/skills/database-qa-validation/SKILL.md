---
name: database-qa-validation
description: >-
  Validasi database read-only untuk QA: inspeksi data tabel dan asersi deterministik (PASSED/FAILED) lewat MCP database-qa
  dengan jaminan tanpa mutasi (transaksi read-only, allowlist AST, satu statement, kredensial read-only). Memilih target
  database terdaftar (DB_TARGET_* di .secrets) dengan konfirmasi bila ambigu, mendukung pencarian tabel tunggal, daftar
  tabel, parsial, dan kata kunci tanpa full scan, melanjutkan TC berstatus PARTIAL dari eksekusi browser/mobile secara
  opsional, membaca resep validasi dari knowledge/db/db-validation-cheatsheet.md, dan menyamarkan PII. Pakai saat user
  meminta validasi data database, cek isi tabel, melanjutkan verifikasi layer DB, atau asersi persistensi data (validate
  database, inspect table, DB check).

---

## 7. Format Output & Komunikasi Terminal Senior QA

1. **Selalu Tampilkan Target DB & Tabel**: Setiap output terminal wajib dengan jelas menyatakan database dan tabel mana yang sedang diperiksa.
2. **Format Tabel Bersih**: Gunakan tabel Markdown sederhana untuk pratinjau data.
3. **Penyembunyian PII**: Jangan pernah menampilkan password hash atau secret token di terminal.
4. **Tegas & Lugas**: Berikan kesimpulan apakah data valid atau terjadi *defect* persistensi pada backend.
