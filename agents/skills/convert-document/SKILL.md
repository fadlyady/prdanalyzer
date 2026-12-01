---
name: convert-document
description: >-
  Standard operating procedure for converting QA PRD analysis, test matrices, and test walkthrough documentation
  from markdown (.md) format into professional Word (.docx / .doc) or PDF (.pdf) documents
  matching executive corporate TIW (Test Idea & Walkthrough) and Evidence-Grade audit standards.
  Activate when the user asks to convert, export, or generate docx/doc/pdf files from analysis documents.
---

# Universal Document Conversion Skill (`convert-document`)

> [!IMPORTANT]
> **Kepatuhan Pondasi (wajib dibaca sebelum menjalankan skill ini):** `agents/shared/FOUNDATION.md` adalah acuan tertinggi; bila ada aturan di bawah yang bertentangan, Pondasi yang berlaku.
> - **Profil aktif:** jalankan `python3 scripts/qa_feature.py where` untuk mengetahui alias `<ALIAS>`; artefak fitur ada di `projects/<slug>/features/<fitur>/` (buat dengan `python3 scripts/qa_feature.py init <fitur>` bila belum ada). Bila fitur sudah punya `00-scope.md`, alias di file itu yang dipakai.
> - **Kerahasiaan:** nilai asli (URL, package, akun, DSN) hanya dibaca server/runner dari `.secrets/<ALIAS>.env`; AI tidak membuka file itu dan tidak menulis nama aplikasi, host, package, atau akun asli di artefak — pakai alias (`<ALIAS>`, `{{role:owner}}`, `db:main`).
> - **Klasifikasi:** hanya artefak berlabel `shareable` yang boleh dikonversi untuk dibagikan; isi tetap memakai alias.
> - **Verdict:** bila dokumen memuat keputusan rilis, ikuti `agents/shared/standards/status-verdict-evidence.md` (verdict per scope).


Skill ini digunakan untuk mengonversi dokumen hasil analisa PRD, Test Matrix, dan Test Execution Walkthrough (`.md`) menjadi format dokumen korporat profesional (**Word `.docx` / `.doc`** dan **PDF `.pdf`**) yang siap disajikan untuk Product Managers, Engineering Leads, dan Audit Reviewers berstandar **TIW (Test Idea & Walkthrough)**.

---

## 1. Lokasi Berkas & Skrip Pendukung Dinamis

- **Dokumen Sumber (Markdown)**: 
  - `projects/<slug>/features/<fitur>/01-analysis.md` (atau path berkas `.md` kustom).
- **Skrip Konverter**:
  - Word Converter: `agents/skills/convert-document/scripts/md_to_docx.py`
  - PDF Converter: `agents/skills/convert-document/scripts/md_to_pdf.py`
- **Target Output**:
  - `projects/<slug>/features/<fitur>/01-analysis.docx`
  - `projects/<slug>/features/<fitur>/01-analysis.pdf`

---

## 2. Standar Struktur & Formatting TIW Universal

Dokumen Word dan PDF yang dihasilkan secara otomatis menyertakan:

1. **Executive Metadata Box**:
   - Judul Dokumen TIW (`[TIW] <Judul Analisis>`).
   - Tabel Atribut dengan shading abu-abu profesional (`#CCCCCC`):
     - `Product/Feature Name`: Nama fitur yang dianalisis.
     - `Target Platform`: Web Dashboard / Mobile iOS & Android / Backend API / Microservices.
     - `Supporting Docs`: PRD, Figma Link, OpenAPI/Swagger Spec, RBAC SSOT, DB DDL.
     - `Author / Contributor`: QA Lead / QA Engineer.
     - `Reviewers / Approvers`: Product Manager, Engineering Lead, QA Lead.
2. **Changelog Table**:
   - Format versi (`1.0.0`), tanggal analisa, deskripsi rilis, author, dan color mark.
3. **Approval Status Table**:
   - Status reviewer (`Pending`, `Approved`, `Changes Requested`), tanggal review, dan catatan approval.
4. **Isi Analisis Terstruktur**:
   - Heading hierarkis dengan typography bersih (Arial / Helvetica).
   - Bullet points & penomoran bernomor terstruktur.
   - Tabel Decision Matrix & Test Cases dengan aksen header **Cyan** (`#00FFFF`).
   - Tabel RBAC, BVA & NFR dengan aksen header **Gray** (`#CCCCCC`).
5. **Quality Gate & Release Go/No-Go Decision Matrix**:
   - Kriteria kelulusan rilis (0 Blocker bugs, $\ge 95\%$ pass rate, 100% RBAC security passed).
6. **Testing Evidence Guidelines & Review Log**:
   - Checklist bukti pengujian yang wajib dilampirkan (Screenshot visual, Network Har log/API payload 2xx/4xx, DB query snapshot).
   - Tabel pencatatan log review meeting dan tindak lanjut perbaikan.

---

## 3. Cara Menjalankan Konversi

### A. Konversi ke DOCX / DOC
Jalankan skrip Python:
```bash
python3 agents/skills/convert-document/scripts/md_to_docx.py \
  `projects/<slug>/features/<fitur>/01-analysis.md` \
  `projects/<slug>/features/<fitur>/01-analysis.docx`
```

### B. Konversi ke PDF
Jalankan skrip Python:
```bash
python3 agents/skills/convert-document/scripts/md_to_pdf.py \
  `projects/<slug>/features/<fitur>/01-analysis.md` \
  `projects/<slug>/features/<fitur>/01-analysis.pdf`
```

---

## 4. Alur Kerja Eksekusi (Execution Workflow)

```mermaid
graph TD
    A["1. Terima permintaan format ekspor dari User (docx / pdf / all)"] --> B["2. Identifikasi file input .md di `projects/<slug>/features/<fitur>/`"]
    B --> C{"3. Format Tujuan?"}
    C -- "docx / doc" --> D["Eksekusi md_to_docx.py"]
    C -- "pdf" --> E["Eksekusi md_to_pdf.py"]
    C -- "Keduanya" --> F["Eksekusi md_to_docx.py & md_to_pdf.py"]
    D --> G["4. Verifikasi file hasil di `projects/<slug>/features/<fitur>/`"]
    E --> G
    F --> G
    G --> H["5. Berikan tautan berkas yang dapat diakses langsung ke User"]
```

---

## 5. Protokol Anti-Regresi & Pencegahan Konflik Aturan (Universal Guardrail)

> [!CAUTION]
> **PRINSIP KEKEBALAN DAN KONSISTENSI SKILL (ANTI-REGRESSION POLICY):**
> 1. **Dilarang Mengubah/Menghapus Rule Tanpa Persetujuan**: Seluruh aturan fundamental yang sudah stabil pada skill ini **TIDAK BOLEH diubah, diganti, atau dihapus sepihak oleh AI**, kecuali penambahan aturan baru tersebut terbukti objektif lebih baik dan telah disetujui oleh User.
> 2. **Pre-Calibration Sanity & Conflict Check**: Setiap pembaruan atau penambahan aturan baru harus dipastikan **TIDAK BERTENTANGAN** dengan standar formatting TIW, tabel Decision Matrix Cyan `#00FFFF`, dan Quality Gate rilis. Aturan baru harus bersifat memperketat / melengkapi (*additive/enriching*), bukan membatalkan aturan dasar.
