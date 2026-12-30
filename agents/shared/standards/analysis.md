# Standar Analisa (M1) — Definition of Done (v3, 2026-12-30)

Analisa selesai bila setiap klaim bersumber, 14 dimensi tersentuh sesuai kedalaman, dan setiap AC bisa langsung diturunkan
ke test case jenis apa pun (UI, API, DB, mobile). Diperiksa oleh `python3 scripts/qa_analysis_check.py <folder fitur>`.

## 1. Label sumber (wajib pada setiap aturan, angka, alur, nama menu/field)

| Label | Arti | Boleh jadi dasar expected? |
| --- | --- | --- |
| `[PRD §x]` / `[TRD §x]` / `[<KODE> §x]` | Kutipan/turunan langsung dokumen awal (kode dokumen lain, mis. `PB`, `TKT`, didefinisikan di header) | Ya |
| `[UI-LIVE <run>]` | Hasil crawl/probe build tertentu (`projects/<slug>/knowledge/...`) | Ya, untuk build itu |
| `[UI-SHOT <file>]` | Screenshot/mockup manual bertanggal | Ya, bila tidak bertentangan dengan UI-LIVE |
| `[API <spec#op>]` / `[DB <schema>]` | Kontrak/skema resmi di `knowledge/api|db` | Ya |
| `[PM Q-xx]` / `[BE Q-xx]` / `[DEV Q-xx]` | Jawaban pemilik tercatat (DEV = dari kode/implementasi) | Ya |
| `[ASUMSI]` / `[ASUMSI QA: <alasan>]` | Disimpulkan analis, belum dikonfirmasi | Ya, sebagai **expected sementara** — TC turunan Ready + `Konfirmasi` (D-054) |
| `[PENDING Q-xx]` | Pertanyaan terbuka | Ya, bila ditemani nilai terbaik (dari sumber lain/asumsi) — TC turunan Ready + `Konfirmasi: Q-xx`; Draft hanya bila skenario tidak bisa dijalankan (`standards/testcase.md` §6) |

Yang tidak jelas ditulis `[PENDING Q-xx]` **bersama** nilai terbaik yang bisa diturunkan, mis. `[UI] banner tampil di ≥90% [ASUMSI QA: batas inklusif] [PENDING Q-02]`.
Nilai sementara selalu berlabel, jadi tidak menyerupai fakta; yang dilarang adalah nilai tanpa label.

## 2. Dimensi wajib (isi, atau `N/A — <alasan>`)

1. Scope: in-scope, out-of-scope, perubahan dari versi sebelumnya.
2. Aktor & otorisasi: role, hak per aksi, akses langsung URL/API.
3. Aturan bisnis & alur: decision table untuk logika multi-kondisi, rumus & pembulatan.
4. State & invariant: transisi valid dan yang dilarang.
5. Data: tipe, batas (BVA/EP), format, siklus hidup, PII.
6. Integrasi & kontrak: API, event/queue, pihak ketiga, async & waktu tunggu.
7. Error & fallback: kegagalan dependensi, timeout, offline.
8. Concurrency & idempotency.
9. Platform & environment: web/mobile/OS/browser, feature flag, konfigurasi.
10. Non-fungsional: keamanan, performa yang terlihat user, aksesibilitas.
11. Risiko bisnis: rantai konsekuensi, 7 pilar, level dari matriks (§4).
12. Dampak regresi: fitur, modul, data terdampak.
13. Observability per layer: di mana hasil teramati — UI (layar/elemen), API (operasi/event), DB (tabel/kolom), LOG.
14. Kebutuhan data & lingkungan uji: akun per role (alias), data awal, data negatif, kuota/batas akun, efek yang tidak bisa
    dibatalkan. **Dicatat, tidak ditanyakan** — `qa_readiness.py tc` menyusunnya menjadi `01-data-requirements.md` setelah TC jadi.

## 3. Format AC yang dapat diturunkan

```markdown
| AC-ID | Aktor/Role | Precondition | Pemicu | Expected per layer | Sumber | Risiko | Prioritas |
| AC-03 | role:buyer | saldo cukup | konfirmasi bayar | [UI] status sukses + nomor order; [DB] order lunas | [PRD §4.2] | RSK-002 | P1 |
```
Hanya tulis layer yang relevan; layer tanpa observability ditulis `N/A` dengan alasan.

## 4. Risiko & prioritas — satu sumber

### 4.1 Matriks level (D5)

| Impact \ Likelihood | Low | Medium | High |
| --- | --- | --- | --- |
| High | Medium | High | Critical |
| Medium | Low | Medium | High |
| Low | Low | Low | Medium |

- Pilar Financial, Compliance, atau keamanan/otorisasi dengan Impact High → minimal **High**.
- Bobot: Critical 4, High 3, Medium 2, Low 1.
- Panduan Impact: High = kerugian finansial/kepatuhan/keamanan atau alur inti gagal; Medium = disrupsi dengan workaround; Low = kosmetik.

### 4.2 Prioritas AC/TC

| Aturan (diterapkan berurutan) | Prioritas |
| --- | --- |
| Alur utama (happy path) yang memindahkan uang, mengubah hak akses, atau menegakkan keamanan/otorisasi inti | **P1** |
| Risiko Critical | P1 |
| Risiko High | P2 |
| Risiko Medium | P3 |
| Risiko Low / kosmetik | P4 |

Tidak ada tabel prioritas lain di skill. Bila satu prioritas >50% AC/TC, tinjau ulang Likelihood (biasanya terlalu seragam).

### 4.3 Pilar dampak (7)

Financial, Operational, Customer, Compliance, Reputational, Support, dan **Efek samping eksekusi** — akibat menjalankan tes itu
sendiri: pesan/OTP terkirim ke orang nyata, saldo/kuota terpotong, data yang tidak bisa dihapus, efek terjadwal, perubahan
konfigurasi bersama. Risiko pilar ini tidak menaikkan prioritas produk, tetapi wajib tercatat karena menentukan kelas
`integration`, `Resources`, dan `Window` di test case.

Kolom risk register: `Risk ID | Failure → Chain → Impact | Impact | Likelihood | Risk Level | Weight | Pillar | Mitigation | Covered by (AC)`.

## 5. Kedalaman & gate sebelum M2

Kedalaman dipilih di `00-scope.md` (`qa_feature.py init <fitur> --depth lite|standard|full`).

| Gate | Lite (hotfix/bugfix kecil) | Standard | Full (finansial/keamanan/fitur besar) |
| --- | --- | --- | --- |
| Label sumber pada setiap klaim | wajib | wajib | wajib |
| 14 dimensi | tersentuh; `N/A` boleh tanpa uraian | penuh | penuh |
| Risk register | opsional | wajib | wajib + rantai konsekuensi per risiko |
| AC P1/P2 punya expected teramati | wajib | wajib | wajib |
| Risiko Critical/High → AC | — | wajib | wajib |
| Adversarial (di M2) | — | ≥3 | ≥5 |
| Ukuran suite (panduan) | ≤15 TC | sesuai AC | sesuai AC; peringatan bila >80 TC |
| Strategi eksekusi (M3) | W0 + W1 | W0–W4 | W0–W5 + jadwal & resources |
| Pertanyaan terbuka tercatat dengan AC terblokir | wajib | wajib | wajib |
| Konflik antar-sumber diputuskan atau jadi Q | wajib | wajib | wajib |
| Inventaris sumber (`01-source-inventory.md`): setiap AC, aturan, contoh & skenario uji resmi dipetakan ke AC atau dikecualikan beralasan (D-053) | disarankan | wajib | wajib |

## 6. Format `01-questions.md`

| Q-ID | Pemilik | Dimensi | AC/Section | Pertanyaan & konteks | Dampak bila tidak dijawab | AC terblokir | Status | Jawaban | Tanggal jawab |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

- **Pemilik**: `PM/BE` (perilaku produk & aturan bisnis) atau `DEV` (implementasi, nama elemen, kode error, kontrak teknis).
  Pertanyaan data/akun **tidak** masuk sini — dicatat di dimensi 14.
- Status: `Open` / `Answered` / `Waived`. Saat dijawab: perbarui analisa (label `[PM Q-xx]`/`[BE Q-xx]`/`[DEV Q-xx]`) dan tandai TC yang
  `Covers` Q itu `needs-update`.

## 7. Header versi (wajib di awal `01-analysis.md`)

```
> Versi: 1.0 | Sumber: <nama file> (versi/tanggal/hash) | Alias: <ALIAS> | Kedalaman: Lite|Standard|Full | Penulis: <runner> | Tanggal: YYYY-MM-DD
```

## 8. Struktur `01-analysis.md`

1. Ringkasan fitur & scope · 2. Prasyarat & konfigurasi · 3. Matriks hak akses · 4. Risk register · 5. Logika bisnis, state &
decision table · 6. NFR, integrasi & error handling · 7. RTM · 8. Dampak regresi · 9. Log klarifikasi (rujuk `01-questions.md`) ·
10. Acceptance criteria terstruktur (§3) · 11. Observability & kebutuhan data/lingkungan · 12. Checklist 14 dimensi & gate (§5).
Fitur lama dengan struktur berbeda tetap sah (D-040); validator menilai isi, bukan nomor bagian.

## 9. Inventaris sumber (D-053)

Cakupan dicek dari **dokumen sumber**, bukan hanya dari AC. Sebelum menulis AC: `python3 scripts/qa_source_inventory.py scan <folder fitur> --write`
membuat draf daftar kandidat (AC dokumen, contoh, skenario di bagian testing). Analis melengkapi butir yang tidak tertangkap
(aturan dalam paragraf, rumus, tabel status, keputusan PM), lalu mengisi kolom AC setiap baris: `AC-xx`, atau pengecualian
beralasan (`out-of-scope:`, `dev-only:`, `bukan-requirement:`, `duplikat SRC-xxx`). Di M2 kolom TC diisi untuk jenis `contoh` dan
`skenario-uji` — skenario resmi selalu punya TC sendiri. Inventaris tetap utuh walau percakapan/ringkasan kerja hilang, jadi menjadi
acuan saat membaca ulang. Diperiksa `qa_analysis_check.py` (M1) dan `qa_tc_quality.py` (M2).

## 10. Artefak turunan

Bila `01-analysis.md`/`01-questions.md` punya pendamping `.docx` (atau ekspor lain), ekspor ulang di langkah yang sama setiap kali
Markdown berubah; versi di header harus sama (diperiksa `qa_analysis_check.py`, D-057).
