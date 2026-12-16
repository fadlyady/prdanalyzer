# Review adversarial (langkah 4)

Tujuan: mencari celah yang merusak integritas sistem atau luput dari PRD, sebelum suite ditulis. Ajukan **minimal 5 kandidat**
dalam satu jeda bersama usulan smoke dan kebijakan eksekusi.

## Format

| # | AC / modul | Skenario | Dampak bila gagal | Usulan kelas |
| --- | --- | --- | --- | --- |
| 1 | Checkout | Klik Bayar bersamaan di 2 tab, saldo hanya cukup untuk 1 transaksi | saldo minus | core (CON) |
| 2 | Kalkulasi harga | Nominal desimal panjang (mis. 99,99999) | selisih pembulatan di mutasi | edge (BVA) |
| 3 | Siklus order | Timeout tepat saat gateway mengirim webhook sukses | order menggantung | integration |
| 4 | RBAC | Role baca-saja mengirim permintaan ubah data langsung dengan sesi valid | eskalasi hak | core (SEC) |
| 5 | Siklus data | Batal saat status sudah berpindah ke proses | status tidak konsisten di DB | negative |

Sumber kandidat: risiko Critical/High analisa, pilar Financial/Security/Compliance, invarian data, efek samping eksekusi
(kuota, pesan terkirim, data terjadwal), dan `runner-skill/testcase-support/qa-learnings.md`.

## Jawaban user

- `Semua`, nomor tertentu (`1, 2, 4`), atau `Lewati`. Kandidat terpilih masuk suite dengan `Covers` ke AC/risiko terkait.
- Kandidat yang ditolak tidak ditulis; alasan singkat dicatat di header file bila user memberikannya.
- Bila user tidak ada: masukkan kandidat yang menutup risiko Critical/High, tulis keputusan itu di header file.
