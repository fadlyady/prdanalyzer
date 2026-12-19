# Arsip: db_validator.js (legacy)

Diarsipkan 2026-12-17 (F5-F). Validasi database kini **hanya** lewat MCP `database-qa-N`
(read-only, alias koneksi dari `projects/<slug>/project.yaml`), sesuai skill `database-qa-validation`.
Skrip npm `db:validate`, `db:inspect`, `db:assert`, `db:handoff` dihapus. Jangan dipakai lagi;
disimpan hanya sebagai referensi.
