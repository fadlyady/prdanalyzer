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

---

## 7. Protokol Anti-Regresi & Pencegahan Konflik Aturan (Universal Guardrail)

> [!CAUTION]
> **PRINSIP KEKEBALAN DAN KONSISTENSI SKILL (ANTI-REGRESSION POLICY):**
> 1. **Dilarang Mengubah/Menghapus Rule Tanpa Persetujuan**: Seluruh aturan fundamental yang sudah stabil pada skill ini **TIDAK BOLEH diubah, diganti, atau dihapus sepihak oleh AI**, kecuali penambahan aturan baru tersebut terbukti objektif lebih baik dan telah disetujui oleh User.
> 2. **Pre-Calibration Sanity & Conflict Check**: Penambahan live browser UI inspection bersifat memperkaya (*enriching*) dan memperkuat grounding *Zero-Wild-Guess Policy*, tanpa membatalkan aturan dasar lainnya (*Living PM Questions Management*, *Hard Interactive Clarification Pause*, *Business Risk Chains*).

