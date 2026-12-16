# Standar Penulisan Skill (v1, 2026-12-16)

Skill di `agents/skills/<nama>/` adalah **router**: menjelaskan kapan dipakai, langkah berurutan, dan skrip/standar yang menjadi
sumber aturan. Aturan rinci tinggal di satu tempat (`agents/shared/standards/*`, `CORE_RULES.md`, skrip), tidak disalin ke skill.
Diperiksa oleh `python3 scripts/qa_skill_lint.py` (pre-commit & `qa:selftest`).

## 1. Frontmatter

```yaml
---
name: <nama-folder>            # huruf kecil, angka, tanda hubung; sama dengan nama folder
description: >-                # ≤1.024 karakter, tanpa tag <...>; kalimat "apa" + "kapan dipakai" + kata kunci pemicu (ID & EN)
  …
metadata:
  authoring: v1                # tanda skill sudah mengikuti standar ini -> lint ketat
---
```

## 2. Struktur isi (≤200 baris; 200–300 peringatan; >300 error untuk skill `authoring: v1`)

1. **Tujuan** — 2–3 kalimat: apa yang dihasilkan dan untuk siapa.
2. **Masukan & keluaran** — path artefak memakai kunci `qa-paths.json › artifacts` / pola `<prefix>_<fitur>_<nama>`.
3. **Langkah** — bernomor, setiap langkah = satu tindakan yang bisa diperiksa (skrip + hasil yang diharapkan).
   Jeda konfirmasi ke user dikumpulkan menjadi **satu** jeda bila memungkinkan.
4. **Aturan inti** — hanya yang khas skill ini; sisanya rujukan ke standar.
5. **Ringkasan akhir** — apa yang dilaporkan ke user (angka dari skrip, bukan hitungan AI).
6. **Referensi** — daftar `references/*.md` dan standar yang dibaca saat perlu.

## 3. Gaya bahasa

- Bahasa Indonesia baku, kalimat aktif, tanpa persona ("Anda adalah …") dan tanpa huruf kapital untuk penekanan.
  Penekanan cukup dengan **tebal** sekali per aturan.
- Satu istilah untuk satu hal (lihat `FOUNDATION.md` glosarium). Status hanya dari `standards/status-verdict-evidence.md`.
- Tidak menyebut nama tool milik klien tertentu (mis. `ask_question`, `grep_search`, `view_file`): tulis niatnya
  ("tanyakan ke user", "cari di file") supaya skill berjalan di Claude dan Antigravity (D-029).
- Tidak merujuk dokumen di luar repo (mis. dokumen Project `claude/*.md`).

## 4. Kapan memakai `references/`

- Materi panjang yang hanya dibutuhkan di langkah tertentu (contoh lengkap, teknik desain uji, format tabel).
- Setiap file referensi dirujuk dari langkah yang memakainya ("baca `references/x.md` sebelum langkah 4").
- Referensi tidak boleh bertentangan dengan standar; bila standar berubah, referensi ikut diperbarui di commit yang sama.

## 5. Contoh

Buruk:
> **WAJIB!!** Anda adalah Senior QA. Gunakan `ask_question` lalu tulis Excel 15 kolom dengan header navy …

Baik:
> 4. Tanyakan ke user dalam satu jeda: kandidat adversarial, usulan smoke, kebijakan eksekusi (lihat `references/adversarial.md`).
> 8. Ekspor Excel mengikuti template repo: `python3 scripts/tc_template.py export <md>` lalu `verify` → harus `VERIFY OK`.

## 6. Istilah lama yang ditolak lint

`PRD_Analysis_`, `questions-for-pm`, `execution_context.json`, `role batching`, `decription`, `universal_executor`,
`tc_export_xlsx.py … 15 kolom`, `--legacy15`. Daftar lengkap ada di `scripts/qa_skill_lint.py`.
