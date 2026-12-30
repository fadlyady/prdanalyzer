# Bukti DB & penggabungan dengan hasil run UI

## Sumber kebutuhan DB

- Field TC (kontrak `agents/shared/standards/testcase.md`): `DB check` (`target=db:<nama>; tabel=<t>; kunci=<k>; kondisi=<...>; timeout=60s`)
  dan `Capture` (nilai runtime dari layer UI, mis. `order_id ← nomor order pada [UI]`).
- Nilai capture & TAG run ada di `runs/<run>/run_results.json` / `report_data.json` run UI.
- Tanpa `DB check`, tabel dan kondisi boleh diambil dari Expected `[DB]` bila jelas. Detail kurang (DB, tabel, atau kunci tidak
  disebut) → jangan menebak skema: tanya sekali, atau biarkan status PARTIAL dengan alasan "detail DB tidak tersedia".

## Bukti di folder run

Simpan `db_evidence.json` di folder run UI yang divalidasi (bukan di chat):

```json
[{"tc": "TC-001", "target": "db:main", "mcp": "database-qa-1", "query": "SELECT id, status FROM orders WHERE order_no = '<Capture>' LIMIT 10",
  "at": "<ISO>", "attempts": 1, "expected": {"status": "PAID"}, "actual": {"status": "PAID"}, "result": "PASSED",
  "rows_masked": true}]
```

Isi hanya kolom yang dibutuhkan asersi; data orang disamarkan; tanpa kredensial atau host.

## Masuk ke status TC

Runner UI menulis TC dengan layer DB terpilih sebagai maksimal PARTIAL. Status final ditentukan saat review M5
(`agents/skills/browser-qa-execution/references/report-and-review.md`): reviewer mengoreksi TC di `review.json` menjadi PASSED
(atau FAILED + `failure_category`) dengan `reason` yang menunjuk `db_evidence.json`. AI tidak mengubah `report_data.json` sendiri.
