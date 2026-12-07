# projects/ — Satu folder per produk (lokal, tidak di-commit kecuali `_template/`)

Semua yang spesifik aplikasi ada di **satu root** `projects/<slug>/`. Menambah, mengarsipkan, atau menyerahkan
produk = satu folder. Workflow inti (`agents/`, `runner-skill/`, `mcp/`, `scripts/`) tetap agnostik.
Peta lokasi tunggal: `scripts/lib/qa-paths.json` (dibaca `scripts/lib/qa-env.cjs` & `scripts/lib/qa_paths.py`).

```text
projects/
  _template/                 scaffold project baru (di-commit)
  _registry.yaml             indeks slug ↔ alias ↔ kata kunci deteksi (lokal; contoh: _registry.example.yaml)
  <slug>/                    nama folder boleh nama produk (lokal & di-gitignore); output tetap memakai alias
    project.yaml             alias, platform, surfaces, role, DB, kebijakan mutasi, detect_keywords
    context/                 master context per app: glossary.md, rbac/ (SSOT), PRD induk, struktur menu
    knowledge/
      web/<surface>/         screenshot & catatan per surface
      web/live-analyzer/     hasil inspeksi read-only
      web/selectors/         _index.json + pages/<page>.json (+ SELECTORS.md hasil render)
      mobile/<package>/      ui-knowledge.json/.md, seed.json
      mobile/selectors/      struktur sama dengan web
      mobile/probe-results/  hasil probe device
      api/  db/
    data/sets.yaml           data uji non-sensitif lintas fitur ({{data.<set>.<field>}})
    builds/                  APK/IPA per versi
    scripts/                 skrip khusus produk (mis. regresi lapis A)
    learnings.md             pembelajaran khusus produk
    features/<fitur>/
      00-source/ 00-scope.md 01-analysis.md 01-questions.md 01-data-requirements.md
      02-testcases.md (+ .xlsx)  02-readiness.md
      test-data/             sets.yaml overlay fitur + files/ (file upload khusus fitur)
      plans/ runs/ reports/ archive/
    features/_audit/         hasil qa_audit_reports.py (bukan fitur)
```

Rahasia (URL, package, akun, DSN) **tidak** di sini, melainkan di `.secrets/<ALIAS>.env`.

## Project baru

1. `cp -R projects/_template projects/<slug>` lalu isi `project.yaml` (`alias: APP_B`, `slug`, `display_name`, `detect_keywords`, surfaces).
2. `cp projects/_template/secrets.env.example .secrets/APP_B.env` lalu isi nilai asli.
3. Daftarkan di `projects/_registry.yaml`; tambahkan istilah identitas produk ke `.secrets/denylist.txt`.
4. Aktifkan: `QA_ACTIVE_PROFILE=APP_B` di `.env` root (atau per perintah).

## Fitur baru

`python3 scripts/qa_feature.py init <nama-fitur>` → `projects/<slug>/features/<fitur>/` + `00-scope.md` + `runs/index.json`.
Runner browser/mobile otomatis menulis evidence ke `runs/` fitur yang terdaftar; run tanpa fitur terdaftar masuk
`runner-skill/<platform>-execution/_unassigned-runs/` (target: selalu kosong).

## Penjaga commit

`projects/*` di-gitignore kecuali `_template/`, `README.md`, `_registry.example.yaml`, dan `scripts/qa_guard_scan.py`
menolak path `projects/<slug>/...` bila tetap di-stage paksa. Nama folder produk tidak pernah masuk repo.
