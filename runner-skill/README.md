# runner-skill/ — Pendukung runtime skill (AGNOSTIK, tanpa data aplikasi)

| Folder | Isi |
| --- | --- |
| `doc-analyzer/inbox/` | Dokumen masuk sebelum project dipastikan (M0). Setelah dikonfirmasi, dipindah ke `projects/<slug>/features/<fitur>/00-source/` |
| `doc-analyzer/master-context/` | Acuan lintas app (standar perusahaan, template PRD, glosarium umum). Master context **per app** ada di `projects/<slug>/context/` |
| `doc-analyzer/review-templates/` | Template input review/walkthrough |
| `doc-analyzer/checklists/` | Checklist analisa (risk matrix, heuristik, template pertanyaan PM) |
| `testcase-support/fixtures/` | File uji generik (lihat README di dalamnya) |
| `testcase-support/qa-learnings.md` | Pembelajaran generik (tanpa data aplikasi) |
| `browser-execution/_unassigned-runs/` | Run web tanpa fitur terdaftar (lokal; target selalu kosong) |
| `mobile-execution/_unassigned-runs/` | Run mobile tanpa fitur terdaftar (lokal) |
| `mobile-execution/system-knowledge/` | UI komponen OS Android (picker file, kamera, dialog izin) — lintas project (lokal) |

Selector & UI knowledge per aplikasi **tidak** di sini, melainkan di `projects/<slug>/knowledge/<platform>/selectors/`.
Lokasi diatur di `scripts/lib/qa-paths.json`.
