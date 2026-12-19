---
name: convert-with-calculation
description: >-
  Mengonversi artefak QA Markdown (analisa PRD, test matrix, walkthrough, laporan) menjadi dokumen Word (.docx) atau PDF
  berformat TIW korporat, dengan atau tanpa scorecard perhitungan. Mode hitung (default) menambahkan Test Design Readiness:
  cakupan risiko dasar & berbobot (4/3/2/1), cakupan requirement, dan status READY / READY WITH GAPS / NOT READY /
  INSUFFICIENT DATA dari risk register dan 02-testcases.md. Mode --no-calc hanya mengonversi. Pakai saat user meminta
  konversi, ekspor, atau membuat docx/doc/pdf dari dokumen analisa atau hasil uji (convert to Word, export PDF, dokumen formal).
metadata:
  authoring: v1
---

# Konversi Dokumen Formal (M7)

Mengubah artefak Markdown menjadi dokumen yang bisa dibagikan ke PM, engineering lead, atau auditor. Satu skill untuk dua
kebutuhan: konversi saja (`--no-calc`) dan konversi dengan scorecard kesiapan desain uji (default).

Acuan: `agents/shared/FOUNDATION.md`, `agents/shared/standards/status-verdict-evidence.md` (verdict), `standards/analysis.md`
(matriks risiko D5).

## Langkah

1. **Tentukan sumber & format.** File `.md` di `projects/<slug>/features/<fitur>/` (biasanya `01-analysis.md`); format
   `docx`, `pdf`, atau keduanya. Hanya artefak berlabel `shareable` yang dibagikan keluar; isi tetap memakai alias.
2. **Pilih mode.**
   - Analisa/test matrix yang butuh angka kesiapan → mode hitung (default).
   - Dokumen lain (walkthrough, catatan, laporan yang sudah punya verdict) → `--no-calc`.
3. **Periksa angka dulu (mode hitung).**
   `python3 agents/skills/convert-with-calculation/scripts/calc_engine.py <01-analysis.md> [--tc <02-testcases.md>] [--results <report_data.json>]`
   Peringatan engine (level tidak sesuai D5, risiko tanpa AC, TC tidak ditemukan) disampaikan ke user sebelum dokumen dibuat.
4. **Konversi.**
   - Word: `python3 agents/skills/convert-with-calculation/scripts/md_to_docx.py <in.md> <out.docx> [--no-calc] [--contributor …] [--approver …] [--informed …]`
   - PDF: `python3 agents/skills/convert-with-calculation/scripts/md_to_pdf.py <in.md> <out.pdf> [--no-calc] [opsi sama]`
   Keluaran di folder fitur dengan nama berprefiks (`<prefix>_<fitur>_01-analysis.docx`) untuk fitur baru; fitur lama
   mengikuti nama yang ada (D-040).
5. **Verifikasi & serahkan.** Buka hasilnya (jumlah tabel, scorecard ada/tidak sesuai mode), lalu berikan path file ke user.

## Aturan inti

- **Readiness bukan verdict rilis.** READY / READY WITH GAPS / NOT READY / INSUFFICIENT DATA menilai analisa & TC.
  Verdict rilis (GO / CONDITIONAL GO / NO-GO / INSUFFICIENT DATA) hanya dari hasil eksekusi yang direview (D-005);
  `--results` menambahkan baris verdict eksekusi dari `report_data.json`.
- **Tanpa nilai default.** Data tidak ada → `N/A` / `INSUFFICIENT DATA`; tidak ada persentase karangan. Gerbang lama
  "≥95% pass, 0 blocker" tidak dipakai (D-037).
- **Laporan berlabel DRAFT** (belum direview) ditolak konverter (exit 3). Review dulu (`qa_review.py`); untuk bahan internal saja
  pakai `--allow-draft` (nama output diberi `_DRAFT`).

## Rumus (mode hitung)

| Metrik | Rumus |
| --- | --- |
| Basic risk coverage | risiko tercakup TC ÷ total risiko × 100% |
| Weighted risk coverage | Σ bobot risiko tercakup ÷ Σ bobot × 100% (Critical 4, High 3, Medium 2, Low 1) |
| Requirement coverage | AC yang dirujuk TC ÷ total AC × 100% |

| Readiness | Kriteria |
| --- | --- |
| READY | Critical & High 100%, requirement 100%, weighted ≥ 90% |
| READY WITH GAPS | Critical & High 100%, requirement ≥ 80%, weighted ≥ 85%, masih ada celah |
| NOT READY | ada risiko Critical/High tanpa TC, atau requirement < 80%, atau weighted < 85% |
| INSUFFICIENT DATA | risk register tidak terbaca atau `02-testcases.md` belum ada |

Format dokumen: metadata box TIW, changelog, tabel persetujuan, scorecard (mode hitung), isi berheading, tabel decision/TC
ber-header cyan dan tabel RBAC/BVA/NFR ber-header abu-abu, log feedback & review.
