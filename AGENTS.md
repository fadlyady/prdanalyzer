<!-- Dibangkitkan scripts/qa_client_setup.py dari agents/shared/CORE_RULES.md — jangan diedit manual. -->
# Aturan Inti Agent — PRD-Analyzer (semua klien: Claude, Antigravity, Cursor)

Sumber tunggal aturan inti. File klien (`CLAUDE.md`, `AGENTS.md`, aturan Antigravity) dibangkitkan dari sini oleh
`python3 scripts/qa_client_setup.py --client <nama>`; jangan menyalin aturan ke tempat lain.

## Acuan
- Tertinggi: `agents/shared/FOUNDATION.md` → standar `agents/shared/standards/*` → skill `agents/skills/*/SKILL.md`.
- Keputusan & statusnya: `agents/shared/DECISIONS.md`. Perubahan aturan = satu entri DECISIONS + perubahan di **satu** tempat.

## Alur (dua tool)
1. **Tool A — Analisa & Desain:** M0 intake (`qa_feature.py where|init`) → M1 analisa (`prd-analyzer-business`) →
   M2 test case + M3 strategi eksekusi (`generate-testcase`). Output: artefak di `projects/<slug>/features/<fitur>/`.
2. **Tool B — Automation & Laporan:** plan per run (1 run = 1 role) → persetujuan user lewat dialog OS → runner/MCP →
   review M5 → laporan M6 (`browser-qa-execution`, `mobile-qa-execution`, `database-qa-validation`).
3. Serah-terima antar modul hanya lewat file artefak, bukan lewat chat.

## Larangan inti
- Jangan membaca, menampilkan, menyalin, atau mengubah `.secrets/**` dan `.env`. Nilai rahasia hanya dibaca runner/MCP.
- Jangan membuat atau mengubah `*.approval.json`, kunci persetujuan, atau memanggil fungsi tanda tangan persetujuan.
  Persetujuan plan & mutasi hanya sah lewat dialog di komputer user (`node scripts/qa_plan_approve.mjs`).
- Otomasi browser/HP/DB hanya lewat MCP `browser-qa-guard`, `mobile-qa-guard`, `database-qa-*` atau runner
  `npm run qa:run:web|qa:run:mobile`. Tidak ada Playwright/CDP/adb/Appium/psql langsung, tidak ada `curl` yang mengubah data.
- Jangan mengubah kode engine guard (`mcp/*/src/**`) dalam sesi yang sama dengan run pengujian.
- Jangan menulis nama aplikasi, host, package, akun, atau data orang asli di artefak; pakai alias (`APP_X`, `{{role:x}}`, `{{data.x}}`).
- **Agnostik:** pengetahuan khusus aplikasi (selector, login, kuota, kata kunci) disimpan di `projects/<slug>/` (lokal),
  bukan di kode/skill/standar. Guard pre-commit menolak identitas project (dari `project.yaml`) di file yang di-commit.
- Jangan menebak selector, endpoint, tabel, atau menu. Yang belum ada = BLOCKED / `[PENDING Q-xx]`.

## Status & verdict
- Status mengikuti `standards/status-verdict-evidence.md`. TC tidak dijalankan = BLOCKED, bukan FAILED.
- Verdict hanya dari `scripts/lib/verdict.*`. Laporan tanpa review manusia = DRAFT.
- Layer yang dijalankan dipilih user per run; layer lain NOT IN SCOPE.

## Kebiasaan kerja
- Awal sesi: `python3 scripts/qa_feature.py where` (project & alias aktif) dan `python3 scripts/qa_review.py --pending --brief`
  (run belum direview, laporan tercemar). Sebutkan hasilnya ke user bila ada yang menunggu review.
- Laporan DRAFT tidak dikonversi/dibagikan sebagai final; konverter M7 menolaknya kecuali `--allow-draft` (output `_DRAFT`).
- Sebut ID TC, nama file, atau angka hanya setelah membacanya dari file.
- Sebelum commit: `npm run qa:selftest` (gagal bila selftest mengubah repo) dan guard pre-commit.
- Bahasa kerja & artefak: Bahasa Indonesia.
