# Laporan, review M5, dan status gabungan (web & mobile)

Standar status & verdict: `agents/shared/standards/status-verdict-evidence.md`. Verdict hanya dari `scripts/lib/verdict.*`.

## Setelah run

1. Runner otomatis: `report_data.json`, DOCX DRAFT di `reports/`, `triage.json/md`, ringkasan per wave (`waves`), pemakaian
   kuota ke `runs/resource_usage.jsonl`, dan harvest selector (`qa_selectors.py harvest` + `render`). Jalur MCP interaktif:
   setelah `qa_close_browser` jalankan `python3 scripts/qa_mcp_report.py <folder-run>`.
2. Selector: target DONE → `verified`, FAILED/AMBIGUOUS → `stale`. Pola UI/isu baru ke `ui_patterns`/`known_issues` registry;
   `python3 scripts/qa_selectors.py validate --alias <ALIAS>` harus VALID.
3. Run yang belum direview terlihat di `python3 scripts/qa_review.py --pending`.

## Review M5 (D7: reviewer = user yang menjalankan workflow)

1. `python3 scripts/qa_review.py <folder-run> --init` → `review.json` berisi TC FAILED / LOW / PARTIAL / BLOCKED (+ `hint` saran runner).
2. Reviewer membuka screenshot, mengisi `reviewer`, koreksi `status` & `failure_category` (product / script / environment / data)
   beserta `reason`. Bukti layer lain (mis. `db_evidence.json` dari `database-qa-validation`) boleh menaikkan PARTIAL menjadi
   PASSED dengan alasan yang menunjuk file bukti.
3. `python3 scripts/qa_review.py <folder-run>` → verdict dihitung ulang, laporan `_REVIEWED.docx`. Override verdict wajib
   `decision_reason`; run INVALID wajib `acknowledge_violations: true` + catatan.
4. Laporan DRAFT tidak dibagikan sebagai final; konverter M7 menolaknya kecuali `--allow-draft`.

## Status per fitur & per TC

- `python3 scripts/qa_feature_summary.py <fitur>` — status gabungan semua run (1 run = 1 role): terburuk dari hasil terbaru tiap
  pasangan role×platform; role belum dijalankan = BLOCKED. DRAFT sampai semua run penyumbang direview.
- `python3 scripts/qa_tc_status.py <folder fitur> --platform web|android` — status terbaru per TC ke `02-testcases.md`
  (bagian otomatis), `02-testcases.xlsx` (kolom "Status Hasil Uji"), dan `03-execution-plan.xlsx` (Hasil + Riwayat).
- Hasil uji manual dari lembar "Urutan Eksekusi": `npm run qa:manual-import -- <03-execution-plan.xlsx> --refresh`.

## Isi laporan DOCX (`agents/skills/browser-qa-execution/scripts/generate_docx_report.py`)

Metadata, ringkasan (Total = semua kolom, termasuk LOW CONFIDENCE & BLOCKED), tabel hasil per role, ringkasan per wave,
charter (hasil nyata; sisanya TIDAK DIJALANKAN), indeks bukti (path folder run, tanpa gambar tertanam), pernyataan scope (layer &
TC yang diuji; lainnya NOT IN SCOPE), inventaris data & teardown tertunda, dan verdict (`[DRAFT — belum direview]` sampai review).
