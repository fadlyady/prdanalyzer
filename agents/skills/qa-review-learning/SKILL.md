---
name: qa-review-learning
description: >-
  Mengubah masukan review menjadi perbaikan yang menetap di tempat yang tepat: koreksi reviewer (review.json, laporan
  _REVIEWED), catatan walkthrough PM/Tech Lead/QA Lead di runner-skill/doc-analyzer/review-templates/, jawaban PM yang
  mengubah aturan setelah TC dibuat, kegagalan script/environment yang berulang, dan bug escape. Melakukan triangulasi
  (masukan vs analisa vs test case vs dokumen sumber), klasifikasi otoritas, severity, dan fase miss-path, memilih lokasi
  perbaikan (cek otomatis di skrip lebih dulu, lalu standar, skill, knowledge project, atau data TC), mengganti aturan lama
  alih-alih menumpuk, mencatat learning Before/After, dan membuktikan kasusnya kini tertangkap. Pakai saat user meminta review
  hasil, retro, evaluasi feedback, atau perbaikan skill dari temuan (review feedback, retrospective, lessons learned).
metadata:
  authoring: v1
---

# QA Review & Learning

Menutup siklus: setiap kesalahan yang ditemukan reviewer, PM, atau produksi harus berakhir sebagai perbaikan yang bisa diuji di
satu tempat, bukan sebagai paragraf baru yang menumpuk di skill. Dipakai jarang, tetapi setiap pemakaian membuat alur berikutnya
lebih ketat.

Acuan: `agents/shared/CORE_RULES.md`, `agents/shared/DECISIONS.md`, `agents/shared/standards/skill-authoring.md`.

## Masukan & keluaran

| | Artefak |
| --- | --- |
| Masukan | `04-flow-review.md` per fitur (review flow: berjalan baik / kurang pas, D-060), `runner-skill/doc-analyzer/review-templates/*` (xlsx/md/docx), `runs/<run>/review.json` + laporan `_REVIEWED`, `runs/<run>/triage.md`, `01-questions.md` (jawaban baru), laporan bug escape dari user |
| Artefak ditinjau | `projects/<slug>/features/<fitur>/` — `00-scope.md`, `01-analysis.md`, `02-testcases.md`, `03-execution-plan.md`, plan & run; dokumen sumber `00-source/`; `projects/<slug>/knowledge/` |
| Keluaran | entri learning (`runner-skill/testcase-support/qa-learnings.md` generik / `projects/<slug>/learnings.md` spesifik), perubahan yang disetujui di skrip/standar/skill/knowledge/TC, entri `agents/shared/DECISIONS.md`, ringkasan ke user |

## Langkah

1. **Kumpulkan masukan.** `python3 scripts/qa_flow_review.py <folder fitur>` (sinyal flow + catatan "Kurang pas" di `04-flow-review.md`),
   `python3 scripts/qa_review.py --pending` (run yang dikoreksi/belum direview), cari file baru di
   `review-templates/`, baca `review.json` yang mengubah status, `triage.md` dengan kategori `script`/`environment` berulang
   ≥2 run, dan jawaban PM baru. **Satu jeda konfirmasi** ke user: daftar masukan + artefak yang akan ditinjau.
2. **Triangulasi.** Untuk setiap temuan, bandingkan masukan dengan analisa, test case, rencana/plan, dan dokumen sumber:
   aturan bisnis yang terlewat, BVA/skenario yang hilang, expected yang tidak teramati, grounding UI yang salah, langkah plan
   atau data uji yang keliru. Jalankan validator terkait agar temuan berbasis keluaran skrip:
   `python3 scripts/qa_analysis_check.py <folder fitur>`, `python3 scripts/qa_tc_selfcheck.py <02-testcases.md>`, `python3 scripts/qa_tc_quality.py <02-testcases.md>`,
   `python3 scripts/qa_exec_plan.py check <folder fitur>`, `python3 scripts/qa_plan.py validate <plan>`.
3. **Klasifikasi.** Sumber & bobot otoritas, severity 4/3/2/1, fase miss-path, kategori gap (`references/authority-and-phases.md`).
   Bug escape (CRITICAL) wajib 5-Whys sampai fase asal.
4. **Pilih lokasi perbaikan** (satu tempat per aturan, urutan preferensi):
   1. cek otomatis di skrip/lint (`qa_*_check`, `qa_tc_selfcheck`, `qa_plan validate`, `qa_skill_lint`) — kasus yang sama tertangkap tanpa AI;
   2. standar di `agents/shared/standards/` (aturan lintas skill);
   3. langkah skill (`agents/skills/<skill>/SKILL.md` atau `references/`) — hanya bila soal urutan kerja;
   4. knowledge project (`projects/<slug>/knowledge/`, `project.yaml`, `resources.yaml`) — fakta aplikasi;
   5. data TC/plan fitur (koreksi isi, `Status: Deprecated` untuk TC usang);
   6. hanya learning — bila belum bisa diotomasi, sebutkan alasannya.
5. **Ganti, jangan tumpuk.** Bila aturan baru menyentuh aturan yang sudah ada, ubah atau hapus yang lama di commit yang sama.
   Aturan yang tidak berlaku ditandai *Usang* (learning) atau `superseded` (DECISIONS). Skill tetap ≤200 baris (lint).
6. **Usulkan ke user dalam satu jeda.** Tabel: temuan · fase · lokasi perbaikan · perubahan (sebelum → sesudah) · aturan yang
   diganti. Perubahan standar/skill/skrip hanya setelah disetujui; data TC baseline yang terkunci tidak diubah (D-040).
7. **Terapkan & buktikan.** Ubah file, tambah entri `agents/shared/DECISIONS.md` untuk keputusan baru, tambah selftest bila
   mengubah skrip, lalu `bash scripts/selftest_all.sh` dan `python3 scripts/qa_skill_lint.py`. Jalankan ulang validator pada
   fitur asal: kasus yang memicu temuan harus kini tertangkap (atau dicatat "belum otomatis").
8. **Catat learning** (`references/learning-entry.md`) dengan lokasi perbaikan dan bukti tertangkap, lalu ringkasan ke user.

## Aturan inti

- **Perbaikan harus bisa diuji.** Utamakan validator/lint; teks skill bukan tempat pertama untuk aturan baru.
- **Satu aturan, satu tempat.** Skill merujuk standar, tidak menyalin. Konflik dengan aturan lama diselesaikan dengan
  mengganti, bukan menambah pengecualian.
- **Otoritas dihormati, tetapi keputusan di user.** PM menentukan aturan bisnis, Tech Lead kontrak teknis; perubahan alat dan
  standar tetap disetujui user. Jangan mengubah analisa/TC baseline yang terkunci.
- **Yang berjalan baik juga dicatat.** Di review flow, aturan yang terbukti membantu ditulis di "Berjalan baik" agar tidak ikut
  diganti saat memperbaiki yang kurang pas.
- **Koreksi status dari review adalah data.** `review.json` yang mengubah FAILED/LOW/PARTIAL menunjukkan runner, plan, atau
  TC yang perlu diperbaiki — bukan sekadar catatan.
- **Tanpa data aplikasi di learning generik.** Nama aplikasi, host, akun, nomor, dan data uji hanya di learning project (lokal).
- **Tidak ada istilah atau nama file lama** di catatan baru (lihat `standards/skill-authoring.md` §6).

## Ringkasan akhir (format)

```text
Review <fitur/sumber>: <n> temuan (CRITICAL a · HIGH b · MEDIUM c · LOW d)
Perbaikan: skrip <x> · standar <x> · skill <x> · knowledge <x> · data TC <x> · hanya learning <x>
Aturan diganti/usang: <daftar> | DECISIONS: <D-xxx>
Bukti tertangkap: <validator → hasil> | Selftest & lint: OK
Learning: <file> (<n> entri)
```

## Referensi

- `references/authority-and-phases.md` — matriks otoritas sumber, severity, fase miss-path.
- `references/learning-entry.md` — format entri learning + contoh baik/buruk.
- `agents/shared/standards/skill-authoring.md` — cara menulis/merapikan skill saat kalibrasi.
