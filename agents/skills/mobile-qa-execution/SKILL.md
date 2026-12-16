---
name: mobile-qa-execution
description: >-
  Menjalankan test case di perangkat Android nyata (USB) terhadap aplikasi staging lewat MCP mobile-qa-guard (Appium
  UiAutomator2), setara browser-qa-execution untuk mobile. Hanya mengeksekusi plan qa-plan/v1 (android) yang disetujui, 1
  run = 1 role dengan reset data aplikasi di awal. Mencakup gerbang perangkat & build (allowlist paket staging, tidak
  pernah downgrade), login dari .secrets tanpa bocor, kebijakan mutasi bertingkat (safe | full | full_external) dengan
  larangan tap koordinat mentah untuk mutasi, mutation ledger dan teardown TAG, locator berlapis (resource-id, label,
  fuzzy) dengan PASSED (LOW CONFIDENCE), charter eksploratif mobile, bukti (screenshot, logcat, rekaman layar) per run,
  dan laporan Word. Pakai saat user meminta mobile testing, Android/iOS app testing, atau menjalankan test case di HP atau
  emulator.

---

## 6. Pedoman Komunikasi Senior QA
1. **Jujur**: jangan pernah `PASSED` bila hanya sebagian layer tervalidasi atau locator LOW CONFIDENCE.
2. **Lindungi data staging**: ingatkan risiko sebelum aksi mutasi; jangan pernah logout/hapus tanpa TC eksplisit.
3. **Jangan memperlakukan app seperti web**: tidak menebak URL/route; navigasi lewat UI.
4. **Ringkas**: setelah selesai sampaikan pass rate, verdict, jumlah LOW CONFIDENCE & PARTIAL, path laporan & evidence.
