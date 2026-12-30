---
name: prd-analyzer-business
description: >-
  Analisa PRD/TRD mendalam berbasis bisnis dan agnostik domain menjadi 01-analysis.md: pemodelan heuristik SFDIPOT, AC
  terukur, matriks keadaan & keputusan, NFR dan keamanan, rantai konsekuensi risiko bisnis di 6 pilar (Financial,
  Operational, Customer, Compliance, Reputational, Support) dengan skor berbobot, daftar pertanyaan PM/Dev yang hidup
  (01-questions.md), adaptasi multi-platform, serta grounding UI 3 sumber (staging live, tangkapan manual, teks PRD)
  dengan gerbang klarifikasi konflik. Opsional: inspeksi UI live read-only (crawler menu & CTA dengan gerbang anti-mutasi,
  log per run di knowledge/web/live-analyzer, diff drift UI). Pakai saat user meminta analisa PRD, review requirement
  dengan dampak bisnis, inspeksi menu web live, atau menyiapkan analisa sebagai acuan test case (analyze PRD, requirement
  review).
metadata:
  authoring: v1
---

# Analisa PRD (M1)

Mengubah dokumen kebutuhan (PRD, TRD, product brief, catatan informal) menjadi analisa bersumber yang menjadi acuan utama
semua langkah berikutnya: test case, rencana eksekusi, dan pengujian. Analisa yang lemah membuat semua turunan lemah, jadi
setiap klaim harus bisa ditelusuri ke sumbernya.

Acuan tertinggi: `agents/shared/FOUNDATION.md` dan `agents/shared/CORE_RULES.md`. Definition of Done:
`agents/shared/standards/analysis.md` (label sumber, 14 dimensi, risiko & prioritas, gate per kedalaman, format pertanyaan).

## Masukan & keluaran

| | Isi (folder `projects/<slug>/features/<fitur>/`, nama `<prefix>_<fitur>_<nama>`) |
| --- | --- |
| Masukan | dokumen dari user atau `runner-skill/doc-analyzer/inbox/` → dipindah ke `00-source/` setelah intake |
| Pendukung (opsional, tidak memblokir) | `projects/<slug>/context/` (glossary, RBAC, PRD induk), `knowledge/{web,mobile,api,db}/`, `runner-skill/doc-analyzer/master-context/`, `runner-skill/testcase-support/qa-learnings.md` |
| Keluaran | `00-scope.md`, `01-analysis.md`, `01-questions.md` |

Profil masukan menentukan fokus:
- **PRD bisnis saja** → user story, aturan bisnis, AC, alur pengguna.
- **TRD/perbaikan teknis saja** → aktor sistem (scheduler, consumer, service hulu, database); tanpa alur menu karangan.
- **PRD + TRD + spesifikasi** → triangulasi: apakah kontrak teknis menutup semua aturan bisnis (selisih = risiko atau Q).
- **Catatan informal** → rekonstruksi baseline terstruktur, lalu divalidasi di jeda klarifikasi.

## Langkah

0. **Project & intake (M0).**
   - Cocokkan istilah dokumen dengan `projects/_registry.yaml` dan `projects/*/project.yaml` (`detect_keywords`, `surfaces`).
     Konfirmasi ke user dalam satu pertanyaan: project `<slug>` (alias `<ALIAS>`), surface `<surface>`, nama fitur, kedalaman, dan —
     bila dokumen sumber lebih dari satu (mis. PRD + TRD + mockup) — acuan bila isinya berbeda (mis. backend ikut TRD, tampilan ikut
     PRD/mockup). Jawaban dicatat di `00-scope.md › Konteks eksekusi`.
   - Project belum ada → buat dari `projects/_template/` (isi `project.yaml`, daftarkan di registry, user mengisi `.secrets/<ALIAS>.env`).
   - `python3 scripts/qa_feature.py where`, lalu `python3 scripts/qa_feature.py init <fitur> --depth lite|standard|full`.
     Lite = hotfix/bugfix kecil, Standard = umum, Full = finansial/keamanan/fitur besar.
   - Pindahkan dokumen sumber ke `00-source/`; isi jenis perubahan & modul dipilih di `00-scope.md`.
1. **Baca sumber dari awal sampai akhir & buat inventaris.** Setiap tabel data, matriks status, diagram alur, contoh skenario, dan
   rumus diekstrak utuh. `python3 scripts/qa_source_inventory.py scan <folder fitur> --write` membuat draf
   `01-source-inventory.md` (AC dokumen, contoh, skenario di bagian testing); lengkapi butir yang tidak tertangkap (aturan dalam
   paragraf, rumus, tabel status, keputusan PM). Inventaris adalah daftar kerja: saat menulis AC dan kemudian TC, bagian sumber
   dibaca ulang dari file lewat inventaris, bukan dari ingatan/ringkasan percakapan. Kembangkan skenario eksplisit ke kondisi batas,
   urutan event tak terduga, race, dan kegagalan.
2. **Gate 0 grounding (otomatis).** `python3 scripts/qa_knowledge.py coverage <folder fitur>`.
   - "Knowledge cukup" → lanjut tanpa browser.
   - Ada surface KOSONG/STALE/MANUAL atau rute belum terekam → tawarkan inspeksi **read-only** ke user (satu pertanyaan, sebutkan
     surface & alasannya dari keluaran skrip). Disetujui → ikuti `references/live-inspection.md`; ditolak → klaim UI terkait
     diberi `[ASUMSI]` atau `[PENDING Q-xx]`.
   - Grounding UI dibaca dari 3 sumber sekaligus (staging live, tangkapan manual, teks dokumen); mobile dari
     `knowledge/mobile/<package>/ui-knowledge.md`. Konflik antar-sumber dibawa ke jeda langkah 5.
3. **Bedah kebutuhan.** Isi 14 dimensi `standards/analysis.md` §2 memakai SFDIPOT dan adaptor platform/domain
   (`references/risk-chains.md`):
   - decision table untuk logika multi-kondisi, state transition (termasuk transisi terlarang), BVA/EP untuk data;
   - matriks hak akses per role (termasuk akses URL/API langsung);
   - risk register dengan rantai `Failure → Chain → Impact`, 7 pilar (termasuk **efek samping eksekusi**), level dari matriks D5;
   - AC terstruktur dengan expected per layer yang bisa diamati dan prioritas dari §4.2 standar (satu-satunya aturan prioritas);
   - setiap baris inventaris dipetakan ke AC (atau pengecualian beralasan: `out-of-scope:`, `dev-only:`, `bukan-requirement:`,
     `duplikat SRC-xxx`) — satu AC dokumen yang tidak jadi AC analisa adalah celah, bukan penyederhanaan.
4. **Catat kebutuhan data & lingkungan (tanpa bertanya).** Akun per role (alias `{{role:x}}`), data awal & negatif, kuota/batas
   akun, jendela waktu, efek yang tidak bisa dibatalkan → bagian "Observability & kebutuhan data". Setelah test case jadi,
   `qa_readiness.py tc` menyusunnya menjadi `01-data-requirements.md`; kuota masuk `projects/<slug>/resources.yaml`.
5. **Satu jeda klarifikasi.** Kumpulkan semua yang ambigu (rumus, batas, error code, fallback, hak akses, konkurensi, platform,
   konflik grounding) menjadi pertanyaan yang dikelompokkan per **Pemilik**:
   - `PM/BE` — perilaku produk & aturan bisnis;
   - `DEV` — implementasi, nama elemen, kode error, kontrak teknis.
   Tampilkan sekaligus, beri tahu dampak tiap pertanyaan. Dijawab → kunci di analisa dengan `[PM Q-xx]`/`[BE Q-xx]`/`[DEV Q-xx]`.
   Ditunda → `01-questions.md` (format §6 standar) dan klaimnya `[PENDING Q-xx]` **bersama expected sementara** (nilai terbaik dari
   sumber lain/mockup/asumsi QA, berlabel) agar TC turunan tetap bisa dijalankan sambil konfirmasi (D-054).
   Bila user tidak ada: semua menjadi `PENDING`, lanjut.
6. **Tulis artefak.** `01-analysis.md` dengan header versi (termasuk kedalaman) dan struktur §8 standar; `01-questions.md`.
   Saat memperbarui analisa yang sudah ada: naikkan versi, tulis changelog di header, jangan menghapus informasi tanpa
   persetujuan user; TC yang `Covers` AC/Q yang berubah ditandai `needs-update`. Pendamping `.docx`/ekspor lain dibuat ulang di
   langkah yang sama (versi header harus sama, D-057).
7. **Validasi.** `python3 scripts/qa_analysis_check.py <folder fitur>` → harus tanpa error untuk kedalaman fitur (termasuk inventaris
   sumber terpetakan). Perbaiki error; laporkan peringatan apa adanya (mis. satu prioritas >50%, AC tanpa expected sementara).
8. **Ringkasan & checkpoint review flow.** Ringkasan ke user (angka dari keluaran skrip): jumlah AC per prioritas, risiko per
   level, PENDING per pemilik, hasil Gate 0 & validator. Lalu `python3 scripts/qa_flow_review.py <folder fitur> --stage M1` dan
   tanyakan singkat apa yang berjalan/kurang pas di analisa ini (isi `04-flow-review.md`, `standards/artifacts.md` §3). Berikutnya:
   skill `generate-testcase`.

## Aturan inti

- **Setiap aturan, angka, alur, nama menu/field berlabel sumber** (`[PRD §x]`, `[TRD §x]`, `[UI-LIVE <run>]`,
  `[UI-SHOT <file>]`, `[API <spec#op>]`, `[DB <schema>]`, `[PM|BE|DEV Q-xx]`, `[ASUMSI]`, `[PENDING Q-xx]`).
- **Tidak mengarang** path endpoint, skema, hierarki menu, kode error, batas, atau rumus. Tanpa sumber → narasi fungsional
  (`[Service/Contract] …`, `[Nama Modul - Role]`) dengan label `[ASUMSI]`/`[PENDING]`.
- **Prioritas hanya dari `standards/analysis.md` §4.2.** Jangan menyamaratakan Likelihood; pilar Financial/Compliance/keamanan
  dengan Impact High minimal High.
- **Inspeksi live selalu read-only.** Submit (create/edit/delete) hanya dengan izin eksplisit user untuk aksi itu; selain itu
  tutup form dengan aman. Kredensial & URL dibaca mesin dari `.secrets/<ALIAS>.env`; agent hanya menyebut nama key/alias.
- **Pertanyaan data/akun tidak diajukan di analisa**; dicatat (langkah 4).
- **Angka yang dilaporkan berasal dari file**: ID AC/TC, nomor baris, atau nama tabel yang disebut di chat dicari dulu di file.
- **Dokumen panjang & sesi panjang**: setelah percakapan diringkas, detail sumber dibaca ulang dari `00-source/` lewat inventaris;
  ringkasan percakapan bukan sumber.

## Ringkasan akhir (format)

```text
Analisa <fitur> v<versi> [<kedalaman>]: <n> AC (P1 a · P2 b · P3 c · P4 d) | risiko Critical x · High y · Medium z · Low w
Inventaris sumber: <n> butir (AC <a> · dikecualikan <e>)
Pertanyaan terbuka: PM/BE <n> · DEV <m> (AC terblokir: …)
Gate 0: <knowledge cukup / inspeksi dilakukan: surface …> | Validator: <SIAP ke M2 / error …>
Berikutnya: generate-testcase
```

## Referensi

- `references/live-inspection.md` — gerbang browser, resolusi tab/URL/kredensial, aturan crawler, penyimpanan knowledge,
  gerbang submit, drift UI, grounding mobile.
- `references/risk-chains.md` — rantai konsekuensi, 7 pilar, panduan Impact, SFDIPOT, adaptor platform & domain, metode uji.
- `references/examples.md` — contoh AC, risiko, dan pertanyaan yang baik beserta contoh buruk.
- `agents/skills/generate-testcase/references/navigation-grounding.md` — grounding UI 3 sumber & format konflik.
- `agents/shared/standards/analysis.md`, `artifacts.md`, `testcase.md`.
