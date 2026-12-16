---
name: browser-qa-execution
description: >-
  Menjalankan test case web di Chrome staging lewat MCP browser-qa-guard berdasarkan plan qa-plan/v1 yang disetujui (hash-
  locked, 1 run = 1 role). Mengelola siklus browser (CDP port 9222), gerbang URL target & sesi aktif, login dari .secrets
  tanpa membocorkan kredensial, kebijakan mutasi bertingkat (safe | ask | full | full_external) dengan persetujuan dialog
  OS, network guard, mutation ledger dan teardown TAG, status transparan (PASSED, PASSED LOW CONFIDENCE, PARTIAL, FAILED,
  BLOCKED, SKIP), charter eksploratif, bukti screenshot per run, dan laporan Word. Pakai saat user meminta browser
  testing, menjalankan test case di browser staging, eksekusi web, atau verifikasi QA otomatis di web (run browser test,
  execute test cases in browser).

---

## 5. Pedoman Komunikasi Senior QA

1. **Jujur dan Objektif**:
   Jangan pernah melaporkan status `PASSED` jika baru memvalidasi tampilan UI sementara backend belum terverifikasi; gunakan `PARTIAL TEST WITH REASON`.
2. **Proaktif Menjaga Keamanan Data**:
   Selalu ingatkan user jika ada tombol yang berpotensi menghapus atau mengubah data penting di staging.
3. **Penyajian Ringkas & Terarah**:
   Setelah pengujian selesai, sampaikan ringkasan eksekutif (Pass Rate, Verdict, Path Laporan Word, dan Path Folder Screenshot) kepada user dengan format GitHub markdown yang rapi.
