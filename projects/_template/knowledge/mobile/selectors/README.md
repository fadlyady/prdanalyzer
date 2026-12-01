# Knowledge selector (per project, per platform)

Tujuan: run berikutnya pada aplikasi yang sama tidak menebak ulang selector.

| File | Isi |
| --- | --- |
| `_index.json` | Bagian lintas halaman (schema `qa-selectors/v1`): `call_rules`, `ui_patterns`, `flows`, `known_issues` |
| `pages/<page>.json` | Satu file per halaman/layar: `paths`, `elements` → `target`, `confidence` |
| `SELECTORS.md` | Tampilan manusia — hasil `python3 scripts/qa_selectors.py render --alias <ALIAS>` (jangan edit manual) |

Siklus: `lookup` / `hints` sebelum plan → run ber-guard → `harvest` → `render` → `validate`.
Tingkat keyakinan: verified (DONE di run ber-guard) · probed · inspected · candidate · stale.
Aturan isi: tanpa host/URL lengkap, kredensial, email, nomor asli; data lewat `{{data.<set>.<field>}}`.
