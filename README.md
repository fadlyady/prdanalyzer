# PRD Analyzer & QA Workflow (Agnostik)

Workflow QA berbasis AI agent untuk siklus SDLC: dari dokumen kebutuhan sampai test case, eksekusi (web, mobile, API, DB),
review, verdict, dan pembelajaran — **satu repo untuk banyak aplikasi**. Acuan tertinggi: [`agents/shared/FOUNDATION.md`](agents/shared/FOUNDATION.md).

## Prinsip singkat

- **Agnostik:** skill & skrip tidak menyebut aplikasi apa pun; yang spesifik aplikasi ada di project lokal `projects/<slug>/`.
- **Inti wajib, sisanya modular:** Intake → Analisa → Test case selalu ada; eksekusi dipilih sesuai kebutuhan
  (mis. PRD → TC → UI saja, atau PRD → TC → DB saja). Verdict selalu menyebut scope.
- **Rahasia tidak keluar:** nilai asli hanya di `.secrets/<ALIAS>.env` dan dibaca runner/MCP; artefak memakai alias.
- **Evidence jujur:** tidak ada hasil default; status & verdict mengikuti standar bersama; review oleh user yang menjalankan workflow.

## Struktur

Peta lokasi tunggal: `scripts/lib/qa-paths.json` (dibaca `scripts/lib/qa-env.cjs` & `scripts/lib/qa_paths.py`).
Ubah struktur folder di file itu, bukan di skrip.

```text
agents/                           (di-commit; `.agents` = symlink kompatibilitas)
  shared/FOUNDATION.md            Pondasi (prinsip, modul, project, peran)
  shared/standards/               analysis.md · testcase.md · status-verdict-evidence.md · api-module-design.md
  skills/                         prd-analyzer-business · generate-testcase · convert-with-calculation
                                  browser-qa-execution · mobile-qa-execution · database-qa-validation · qa-review-learning
  plugins/  mcp_config.json       registrasi MCP per klien agent
  _archive/                       skill lama yang tidak dipakai
mcp/                              (di-commit) browser-qa · mobile-qa (+ runner) · database-qa · mobile-probe — lihat mcp/README.md
runner-skill/                     (di-commit, agnostik) doc-analyzer/{inbox,master-context,review-templates,checklists}
                                  testcase-support/{fixtures,qa-learnings.md} · */_unassigned-runs · mobile-execution/system-knowledge
projects/                         satu folder per produk — lihat projects/README.md
  _template/                      scaffold project (satu-satunya isi projects/ yang di-commit)
  <slug>/                         LOKAL: project.yaml, context/, knowledge/{web,mobile,api,db}/ (+ selectors per halaman),
                                  data/sets.yaml, builds/, features/<fitur>/{00-source,00-scope,01-*,02-*,test-data,plans,runs,reports}
.secrets/<ALIAS>.env              LOKAL: URL, package, akun USER_<ROLE>_<n>, DSN DB_<FUNGSI>_*
scripts/                          CLI inti: qa_feature (M0) · qa_readiness · qa_plan · qa_selectors · tc_export_xlsx · qa_guard_scan · ...
scripts/lib/                      qa-paths.json · qa-env.cjs · qa_paths.py · verdict · tc_parser
docs/                             PANDUAN_PENGGUNAAN_QA_SKILLS.md (alur) · SETUP_MOBILE.md (setup Android)
```

## Mulai

1. Instal dependensi: `pip3 install -r requirements.txt` dan `npm install` (root; `mcp/mobile-qa/` & `mcp/mobile-probe/` bila memakai mobile).
2. Siapkan klien agent (aturan inti, MCP, skill, pengaman) dari satu sumber: `python3 scripts/qa_client_setup.py --client claude`
   (atau `antigravity` / `cursor`; cek sinkron: `--check`). Aturan inti: `agents/shared/CORE_RULES.md`.
3. Aktifkan penjaga commit: `git config core.hooksPath .githooks` (otomatis saat `npm install` lewat skrip `prepare`). Cek manual kapan saja: `npm run qa:guard`.
4. Buat project (satu per produk):
   ```bash
   cp -R projects/_template projects/<slug>            # isi project.yaml: alias APP_A, slug, display_name, detect_keywords
   mkdir -p .secrets && cp projects/_template/secrets.env.example .secrets/APP_A.env   # isi nilai asli
   echo "QA_ACTIVE_PROFILE=APP_A" > .env
   python3 scripts/qa_feature.py where
   ```
   Daftarkan di `projects/_registry.yaml` dan tambahkan istilah identitas aplikasi ke `.secrets/denylist.txt` (satu per baris).
5. Mulai fitur: `python3 scripts/qa_feature.py init <nama-fitur>` lalu jalankan skill sesuai modul:

| Modul | Skill | Output utama |
| --- | --- | --- |
| M1 Analisa | `prd-analyzer-business` | `01-analysis.md`, `01-questions.md` |
| M2 Test case | `generate-testcase` | `02-testcases.md` + `02-testcases.xlsx` |
| M4a UI Web | `browser-qa-execution` | `runs/`, `reports/` |
| M4b UI Mobile | `mobile-qa-execution` | `plans/`, `runs/`, `reports/` |
| M4d Database | `database-qa-validation` | bukti DB di folder run |
| M7 Dokumen formal | `convert-with-calculation` (`--no-calc` = konversi saja) | `.docx` / `.pdf` |
| M8 Learning | `qa-review-learning` | `qa-learnings.md` / `projects/<slug>/learnings.md` |

**Eksekusi dua fase (web & mobile):** fase 1 = eksplorasi interaktif lewat MCP *hanya* untuk target yang belum terbukti;
fase 2 = runner batch tanpa AI. Urutan run: `npm run qa:ready -- <plan>` (gerbang) → `npm run qa:run:web -- <plan>` /
`npm run qa:run:mobile -- <plan>` → baca `<run>/triage.md` → eksplorasi terarah bila perlu → run ulang `--only <TC>`.

Panduan langkah demi langkah: `docs/PANDUAN_PENGGUNAAN_QA_SKILLS.md`.

## Yang tidak pernah di-commit

`.env`, `.secrets/`, `projects/<slug>/` (semua data produk, termasuk run & build), `runner-skill/*/_unassigned-runs/`,
`runner-skill/mobile-execution/system-knowledge/`, isi `inbox/` & `master-context/`, APK, video, log, dan `.backup/`. Pre-commit menolak file tersebut, nilai rahasia, istilah di denylist, serta pola token/password.
