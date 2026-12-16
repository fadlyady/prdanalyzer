# Format entri learning & contoh

Lokasi: generik (tanpa nama aplikasi, host, akun, data) → `runner-skill/testcase-support/qa-learnings.md` (di-commit);
spesifik aplikasi → `projects/<slug>/learnings.md` (lokal). Satu entri = satu pelajaran. Entri yang tidak berlaku lagi diberi
baris `> **Usang (YYYY-MM-DD):** diganti <D-xxx / entri lain>` — tidak dihapus, tidak dibiarkan bertentangan.

```markdown
### [YYYY-MM-DD] <Modul/area>: <judul temuan>
- **Sumber & severity**: <PM / Tech Lead / QA Lead / Eksekusi / Bug escape / review.json> · <CRITICAL 4 / HIGH 3 / MEDIUM 2 / LOW 1>
- **Fase miss-path**: <Phase 0–8> · **Kategori**: <Business Logic / Boundary & Data / Security & RBAC / Assertion / UI Grounding / Eksekusi>
- **Before**: <apa yang terjadi; kutip TC/plan/aturan lama seperlunya>
- **After**: <perilaku/hasil yang benar>
- **Perbaikan di**: <script/lint · standar · skill · knowledge project · data TC> — `<path>` (commit `<hash>`, D-xxx bila ada)
- **Bukti tertangkap**: <perintah validator yang kini menangkap kasus ini, atau "belum otomatis" + alasan>
```

## Contoh (pilot F4, 2026-12-16)

```markdown
### [2026-12-16] Strategi eksekusi: Resources TC lebih kecil dari langkah sebenarnya
- **Sumber & severity**: Eksekusi (persiapan pilot) · HIGH 3
- **Fase miss-path**: Phase 4 · **Kategori**: Boundary & Data
- **Before**: TC dengan 3 WD (1.000.000 ber-OTP, 500.000, 499.999) menulis `Resources: wd:1@owner`; jadwal hari 1 butuh ±9 WD
  dari kuota 5 — pola yang sama dengan run yang gagal pasca-OTP.
- **After**: `Resources` menghitung setiap submit WD/OTP termasuk langkah persiapan; jadwal hari 1 pas kuota.
- **Perbaikan di**: data TC retrofit (6 TC); usulan self-check `Resources` vs langkah di `qa_tc_selfcheck.py` (F5).
- **Bukti tertangkap**: belum otomatis — tercatat sebagai item F5.
```

Contoh buruk (jangan): entri tanpa lokasi perbaikan, "tambahkan aturan WAJIB … ke skill X" tanpa menghapus aturan lama yang
bertentangan, atau entri yang menyalin isi standar.
