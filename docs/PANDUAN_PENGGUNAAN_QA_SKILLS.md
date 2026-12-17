# Panduan Penggunaan QA Workflow (PRD-Analyzer)

> Versi: 2.0 | Tanggal: 2026-12-17 | Menggantikan panduan v1 (alur `PRD_Analysis_*`, `questions-for-pm`, `db:validate`).
> Acuan tertinggi: `agents/shared/FOUNDATION.md` dan standar di `agents/shared/standards/`. Bila panduan ini berbeda, acuan itu yang berlaku.

## 1. Gambaran singkat

Workflow ini membantu QA dari membaca dokumen produk sampai laporan hasil uji. Isinya dua alat yang hanya
berkomunikasi lewat file di folder fitur:

| Alat | Tugas | Output utama |
| --- | --- | --- |
| **Tool A — Analisa & Desain** | Intake, analisa PRD/TRD, test case, strategi eksekusi | `00-scope.md`, `01-analysis.md`, `01-questions.md`, `02-testcases.md/.xlsx`, `03-execution-plan.md/.xlsx` |
| **Tool B — Automation & Laporan** | Plan per run, persetujuan, eksekusi web/mobile/DB, review, laporan | `plans/*.plan.json`, `runs/<run>/`, `reports/` |

**Agnostik.** Skill, skrip, dan standar tidak menyebut aplikasi tertentu. Semua yang khas aplikasi disimpan di
`projects/<slug>/` (lokal, tidak di-commit): URL variabel, selector login, kuota sumber daya, kata kunci, knowledge
selector. Pindah aplikasi = buat project baru dari template; tidak ada skill yang perlu diubah. Guard pre-commit
menolak commit yang memuat identitas project (dari `project.yaml`) atau rahasia.

## 2. Persiapan (sekali per aplikasi)

1. **Buat project**: salin `projects/_template/` menjadi `projects/<slug>/`, isi `project.yaml`:
   - `alias` (`APP_<HURUF>`), `display_name`, `detect_keywords` (istilah di PRD untuk deteksi project);
   - `surfaces.<nama>`: `platform: web|android`, `url_var` (nama variabel URL di file rahasia), dan untuk web yang
     form login-nya tidak standar: `login: { username: <selector>, password: <selector>, submit: <selector> }`;
   - `file_prefix` (opsional) untuk penamaan artefak.
2. **Rahasia**: `cp projects/_template/secrets.env.example .secrets/<ALIAS>.env`, isi URL, akun
   (`USER_<ROLE>_<n>` / `PASS_<ROLE>_<n>`), DSN DB. File ini hanya dibaca runner/MCP; jangan ditempel ke chat.
3. **Aktifkan**: `.env` root berisi `QA_ACTIVE_PROFILE=<ALIAS>`. Cek: `npm run qa:where` dan `npm run qa:env`.
4. **Sumber daya terbatas** (OTP, saldo, kuota harian): isi `projects/<slug>/resources.yaml` (`quota_per_day`,
   `cooldown_min`, `reset`, opsional `step_keywords`). Validasi: `npm run qa:resource -- validate <fitur>`.
5. **Mobile**: ikuti `docs/SETUP_MOBILE.md` (Mac, HP, Appium, probe UI).
6. **Database**: hanya lewat MCP `database-qa-N` (read-only). Alias DB di `project.yaml` (`db:main` → target `primary`).

## 3. Alur per fitur

| Tahap | Yang dilakukan | Perintah / skill | Hasil di `projects/<slug>/features/<fitur>/` |
| --- | --- | --- | --- |
| M0 Intake | Buat folder fitur & scope | `python3 scripts/qa_feature.py init <fitur>` | `00-scope.md` |
| M1 Analisa | Analisa dokumen; 14 dimensi; pertanyaan terbuka | skill `prd-analyzer-business`, lalu `npm run qa:analysis-check -- <folder fitur>` | `01-analysis.md`, `01-questions.md` |
| M2 Test case | Turunkan TC dari analisa | skill `generate-testcase`, lalu `npm run qa:tc-selfcheck -- <02-testcases.md>` dan `npm run qa:tc-template -- export <02-testcases.md>` | `02-testcases.md` (kanonik), `02-testcases.xlsx` |
| M3 Strategi | Wave, urutan, jadwal, kuota, rantai | `npm run qa:exec-plan -- build <fitur>` | `03-execution-plan.md/.xlsx` |
| M3b Plan run | Plan per run + persetujuan | `npm run qa:plan -- init <02-testcases.md> --platform web --role <role> --wave <W>`, `npm run qa:approve-plan -- <plan>`, `npm run qa:ready -- <plan>` | `plans/*.plan.json` |
| M4 Eksekusi | Web / mobile / DB | `npm run qa:run:web -- <plan>` atau `npm run qa:run:mobile -- <plan>`; DB via MCP | `runs/<run>/` |
| M5 Review | Koreksi status & kategori gagal | `npm run qa:review -- <run> --init`, isi `review.json`, `npm run qa:review -- <run>` | laporan `_REVIEWED`, status TC & ringkasan fitur diperbarui otomatis |
| M6 Laporan | Ringkasan fitur & verdict | `npm run qa:summary -- <fitur>` | `reports/` |
| M7 Dokumen formal | DOCX/PDF | skill `convert-with-calculation` (`--no-calc` = konversi saja) | `.docx` / `.pdf` |
| M8 Learning | Catat pelajaran dari review/defect | skill `qa-review-learning` | `runner-skill/testcase-support/qa-learnings.md` |

Contoh prompt ke AI:

```text
Analisa PRD terlampir untuk fitur <fitur> di project <ALIAS>.
Buat test case dari analisa fitur <fitur>, layer UI dan DB.
Siapkan plan web wave W0+W1 role owner untuk fitur <fitur>.
Review hasil run <folder run>.
```

## 4. Menulis test case (ringkas)

Aturan lengkap: `agents/shared/standards/testcase.md`. Hal yang paling sering dipakai:

- **Data sebagai variabel**: `{{data.x}}`, `{{role:x}}`. Tidak ada email/nomor/ID asli.
- **Penanda langkah**:
  - `[MUTATION:<jenis>]` untuk langkah yang mengubah data (`create`, `update`, `delete`, `state_change`, `external`, `financial`, `session_end`);
  - `[USES:<kind>]` / `[USES:<kind>x2]` untuk langkah yang memakai sumber daya terbatas dari `resources.yaml`.
- **Mode**: `auto` (default) atau `manual`. TC `manual` (mis. manipulasi request/payload) tidak dijalankan runner;
  dikerjakan QA lewat lembar eksekusi dan diimpor dengan `npm run qa:manual-import -- <03-execution-plan.xlsx>`.
- **Resources**: pemakaian per TC, format `<jenis>:<n>@<akun|role>` dipisah `;` (mis. `otp:1@owner; saldo:1@owner`).
  Self-check memperingatkan bila kurang dari yang dihitung dari langkah.
- **Chain** (`<NAMA> · <urutan>`): TC yang berbagi state berurutan. Dijadwalkan sebagai satu blok di hari yang sama;
  bila anggota sebelumnya tidak PASSED, anggota berikutnya BLOCKED ("rantai state terputus").
- **Status `Deprecated`**: TC usang tidak masuk plan; tulis alasannya di `Blocked by`.

## 5. Menjalankan run

- **Persetujuan** hanya lewat dialog di komputer (`qa:approve-plan`): Full, Dibatasi, atau Tolak, plus centang finansial.
  Persetujuan di chat tidak berlaku.
- **Run Dibatasi** (mutasi diblokir) menghasilkan verdict `INSUFFICIENT DATA` dan tidak masuk ringkasan fitur.
- **Langkah manual** di tengah TC: runner berhenti dan bertanya. `Enter` = OK, teks = catatan QA, `gagal <alasan>` = FAILED (produk).
  Langkah manual tanpa catatan yang diikuti assertion otomatis yang lolos → PASSED.
- **Run sebagian**: saat membuat plan pakai `--wave W0,W1`, `--day <n>`, `--layers ui,db`; saat menjalankan pakai `--only <TC-ID,...>`.
- **Lease akun**: runner mengunci akun selama run (`projects/<slug>/.locks`). Lease yatim: `npm run qa:resource -- release <fitur> --account <AKUN>`.
- **Pemakaian kuota** dicatat di `runs/resource_usage.jsonl` dan dibaca lintas fitur di project yang sama. Pemakaian manual:
  `npm run qa:resource -- use <fitur> otp:1@<akun>`.

## 6. Status & verdict

Aturan lengkap: `agents/shared/standards/status-verdict-evidence.md`.

| Status | Arti |
| --- | --- |
| PASSED | Dijalankan dan sesuai expected |
| FAILED | Dijalankan dan tidak sesuai (`failure_category`: product / script / environment / data) |
| BLOCKED | Tidak dijalankan karena prasyarat/data/rantai |
| PARTIAL TEST WITH REASON | Sebagian layer tidak tervalidasi |
| NOT IN SCOPE | Di luar layer/mode run ini |

Tanpa review, laporan berlabel `DRAFT`. Daftar run yang belum direview: `npm run qa:review -- --pending`.

## 7. Aturan keamanan

- Rahasia hanya di `.secrets/<ALIAS>.env`; artefak memakai alias.
- Jangan commit `.secrets/`, `.env`, isi `projects/<slug>/`, run, atau evidence (guard pre-commit menolak).
- Jangan mengubah kode engine (`mcp/*/src/**`) di sesi yang sama dengan run pengujian.
- Sebelum commit: `npm run qa:selftest` harus lulus dan tidak mengubah repo.

## 8. Rujukan

| Kebutuhan | File |
| --- | --- |
| Prinsip & modul | `agents/shared/FOUNDATION.md` |
| Aturan inti agen | `agents/shared/CORE_RULES.md` |
| Kontrak artefak & penamaan | `agents/shared/standards/artifacts.md` |
| Strategi eksekusi | `agents/shared/standards/execution-plan.md` |
| Kontrak eksekutor | `agents/shared/standards/executor-contract.md` |
| Log keputusan | `agents/shared/DECISIONS.md` |
| Setup mobile | `docs/SETUP_MOBILE.md` |
