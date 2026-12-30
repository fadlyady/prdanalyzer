# Fase 1 — eksplorasi interaktif lewat MCP `browser-qa-guard`

Dipakai **hanya** untuk target yang disebut gerbang `qa_plan.py ready` atau `triage.md` (BARU, belum terbukti, `stale`), saat
user menyebut ada build/deploy UI baru, atau untuk debug. Bukan untuk menjalankan TC satu per satu.

## Tool MCP

| Tool | Fungsi |
| --- | --- |
| `qa_check_browser_state` | port CDP 9222 & daftar tab (path saja, host disamarkan) |
| `qa_init_browser` | luncurkan/sambung Chrome dengan `urlVar` (nama variabel URL di `.secrets` — AI tidak perlu tahu host), domain allowlist, network guard |
| `qa_list_available_roles` / `qa_login_role` | role tersamar; login diisi server lalu diverifikasi (`LOGIN_OK`/`LOGIN_FAILED`); role ambigu → `NEEDS_DECISION` |
| `qa_set_mutation_permission` | mode `safe`; mode lain hanya dari plan yang disetujui (tanpa plan → `PLAN_REQUIRED`) |
| `qa_load_plan` / `qa_plan_status` | kunci plan yang disetujui; aksi di luar plan = `PLAN_VIOLATION` |
| `qa_snapshot` / `qa_read_text` | elemen interaktif ber-`ref`, heading, dialog, toast, teks tersamar — dasar memilih target |
| `qa_probe_targets` | uji daftar target `{key:"<halaman>.<elemen>", target|selector}` → `UNIQUE` / `NOT_FOUND` / `AMBIGUOUS` (`probe_results.json`) |
| `qa_navigate` | pindah halaman via `path`/`urlVar` dengan domain guard |
| `qa_execute_action` | click, dblclick, fill, select, check, uncheck, press, keyboard, upload, hover, reload, scroll, wait_for_selector; target `{ref|testId|role+name|label|placeholder|text}`; ambigu → `AMBIGUOUS` |
| `qa_assert_element` | visible, not_visible, contains_text, text_visible, text_not_visible, value_equals, attribute_equals, count_equals, enabled, disabled, url_contains, toast_seen |
| `qa_record_result` / `qa_get_page_signals` | hasil per TC ke `run_results.json`; console error & request gagal (bahan `failure_category`) |
| `qa_capture_evidence`, `qa_get_mutation_ledger`, `qa_reset_session`, `qa_close_browser` | bukti, ledger mutasi, sesi baru kosong, tutup (tulis `plan_conformance.json`, `network_signals.json`, reset ke safe) |

## Urutan eksplorasi target

1. `qa_init_browser` (mode safe) → `qa_login_role` role plan.
2. Buka halaman target (`qa_navigate`). Untuk form/modal di balik tombol "Buat…": `qa_execute_action` dengan
   `mutationType:"navigation"` (request mutasi selama aksi dibatalkan network guard).
3. `qa_snapshot`, lalu `qa_probe_targets` untuk semua target di daftar gerbang sekaligus.
4. `qa_close_browser`, lalu `python3 scripts/qa_selectors.py harvest-probe --alias <ALIAS> --run <folder-run>`.
5. Perbaiki plan untuk target `NOT_FOUND`/`AMBIGUOUS`, ulangi `qa_plan.py ready`.

Selector registry: `projects/<slug>/knowledge/web/selectors/` (`_index.json` + `pages/<page>.json`, tampilan `SELECTORS.md`).
`python3 scripts/qa_selectors.py lookup --alias <ALIAS> --page <path>` sebelum menulis target; `hints --plan <plan>` setelahnya.
Entri `verified`/`probed` dipakai langsung; selector yang sudah ada tidak ditebak ulang. Elemen tanpa `data-testid`
dikumpulkan `qa_selectors.py testid-request --alias <ALIAS>` → `testid-requests.md` untuk diminta ke dev.

## Kategori triase runner (`triage.md`)

| Kategori | Status TC | Tindakan |
| --- | --- | --- |
| `product` | FAILED | assertion gagal — bahan review, bukan eksplorasi |
| `selector` | BLOCKED | target tidak ditemukan/ambigu → eksplorasi target itu |
| `ui-change-or-defect` | BLOCKED | target yang dulu `verified` hilang → cek dulu: UI berubah atau fitur rusak |
| `blocked-by-overlay` | BLOCKED | klik tertutup overlay/dialog/backdrop → tambah langkah tutup/konfirmasi di plan |
| `data` / `environment` | BLOCKED | perbaiki lewat readiness (akun, data, env) |
| `guard` | BLOCKED | `PLAN_VIOLATION` → perbaiki plan, setujui ulang |
| `gate` | BLOCKED | TC wave berikutnya tidak dijalankan karena gate W0 gagal (product/environment) |

Run berhenti total hanya bila login/akun gagal, env tidak bisa diakses, persetujuan ditolak/dihentikan, atau sesi putus.
Pemutus beruntun (`--breaker N`, default 3): N TC berturut-turut gagal selector di halaman yang sama → sisa TC halaman itu BLOCKED.
