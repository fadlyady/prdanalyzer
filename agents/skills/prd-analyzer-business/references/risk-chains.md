# Risiko bisnis, heuristik & adaptor

Dibaca saat langkah 3 (bedah kebutuhan). Level & prioritas tetap dari `agents/shared/standards/analysis.md` §4.

## 1. Rantai konsekuensi

Risiko ditulis sebagai rantai, bukan temuan teknis dangkal:

`[Skenario gagal] → [rantai akibat] → [dampak bisnis]`

Contoh: "Klik Bayar ganda membuat dua debit → saldo minus → refund manual & komplain → kerugian + beban CS".

## 2. Tujuh pilar dampak

| Pilar | Pertanyaan |
| --- | --- |
| Financial | Ada kerugian uang, salah tarif/diskon, refund, denda, kebocoran saldo? |
| Operational | Alur internal/CS/gudang terganggu, butuh penanganan manual? |
| Customer | Komplain, churn, SLA dilanggar, kepercayaan turun? |
| Compliance | Regulasi, audit, kebocoran data pribadi? |
| Reputational | Citra merek, ulasan publik, rating aplikasi? |
| Support | Lonjakan tiket, eskalasi? |
| Efek samping eksekusi | Menjalankan tes mengirim pesan/OTP ke orang nyata, memotong saldo/kuota, membuat data yang tidak bisa dihapus, memicu efek terjadwal, mengubah konfigurasi bersama? |

Pilar terakhir tidak menaikkan prioritas produk, tetapi wajib dicatat: menentukan `Integrasi`, `Resources`, dan `Window` di TC
serta wave W4.

## 3. Panduan Impact & Likelihood

- Impact High: kerugian finansial/kepatuhan/keamanan, atau alur inti gagal. Medium: disrupsi dengan workaround. Low: kosmetik.
- Likelihood dinilai dari kompleksitas logika, jumlah kondisi, perubahan kode, riwayat defect, dan ketergantungan pihak luar —
  bukan disamaratakan "Medium". Sebaran prioritas >50% di satu tingkat biasanya tanda Likelihood terlalu seragam.

## 4. SFDIPOT

| Huruf | Fokus |
| --- | --- |
| Structure | dependensi, konfigurasi, feature flag |
| Function | input → proses → output setiap fungsi |
| Data | batas, tipe, enkripsi, mutasi DB, siklus hidup |
| Interfaces | layar, endpoint, webhook, impor/ekspor file |
| Platform | OS, browser, perangkat, jaringan |
| Operations | pola pemakaian nyata, persona, volume |
| Time | async, timeout, kedaluwarsa token/OTP, zona waktu, reset harian |

## 5. Adaptor platform & domain

- **Web SPA/SSR:** riwayat browser, multi-tab, sesi/cookie, reload, responsif, keyboard.
- **Mobile:** lifecycle (background/kill/resume), izin, push, biometrik, penyimpanan offline & sinkronisasi, versi app lama.
- **API/microservice:** status code, kontrak skema, header (Authorization, Idempotency-Key), rate limit, validasi payload, BOLA/IDOR.
- **Event-driven:** jaminan pengiriman, retry & backoff, DLQ, deduplikasi, urutan event, clock drift.
- **Fintech/pembayaran:** waktu potong biaya, SLA settlement, rekonsiliasi callback multi-status, limit harian/nominal.
- **AI/agentic:** sandbox preview vs eksekusi mutasi, fallback non-deterministik (timeout, token habis, intent berulang).
- **Migrasi/cutover:** data in-flight saat rilis, kompatibilitas versi lama-baru.

## 6. Metode uji yang diturunkan

Decision table (logika multi-kondisi), state transition (siklus status & transisi terlarang), BVA/EP (batas data), akses &
RBAC/BOLA, negatif & ketahanan (payload rusak, jaringan putus, rollback), konkurensi (klik ganda, update bersamaan), dan
eksploratif (tur heuristik). Metode dicantumkan di RTM per AC.

## 7. NFR yang selalu ditanyakan

Idempotensi mutasi kritis, invariant status (tidak boleh melompat status), validasi & sanitasi input (ukuran file, XSS/SQLi),
integritas data saat gagal di tengah, observability (di mana hasil bisa dibuktikan per layer).
