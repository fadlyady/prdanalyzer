# Contoh analisa: baik dan buruk

## AC

Baik:

| AC-ID | Aktor/Role | Precondition | Pemicu | Expected per layer | Sumber | Risiko | Prioritas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AC-03 | {{role:buyer}} | saldo ≥ harga | klik "Bayar" | [UI] status "Pembayaran berhasil" + nomor order; [DB] order berstatus lunas, saldo berkurang sebesar harga | `[PRD §4.2]` | ORD-RSK-002 | P1 |
| AC-07 | {{role:buyer}} | — | nominal di luar batas | `[PENDING Q-04]` (batas maksimum belum ditentukan) | — | ORD-RSK-005 | P2 |

Buruk:

| AC-ID | Expected | Prioritas |
| --- | --- | --- |
| AC-03 | Pembayaran berjalan normal dan API `POST /api/v1/pay` return 200 | High |

Masalah: expected tidak teramati, endpoint dikarang, tanpa sumber, prioritas bukan P1–P4, tanpa role & precondition.

## Risiko

Baik:

| Risk ID | Failure → Chain → Impact | Impact | Likelihood | Risk Level | Weight | Pillar | Mitigation | Covered by (AC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ORD-RSK-002 | Klik Bayar ganda → dua debit → saldo minus → refund manual & komplain `[PRD §4.2]` | High | Medium | High | 3 | Financial | CON klik ganda + [DB] satu order | AC-03, AC-09 |
| ORD-RSK-008 | Tes pembayaran memotong saldo akun uji bersama → kuota akun habis di tengah siklus uji | Medium | High | High | 3 | Efek samping eksekusi | `Resources: saldo:1@buyer`, jadwal di W4 | AC-03 |

Buruk: "Tombol bayar error — High". Tanpa rantai, tanpa Impact/Likelihood terpisah, tanpa AC.

## Pertanyaan

| Q-ID | Pemilik | Dimensi | AC/Section | Pertanyaan & konteks | Dampak bila tidak dijawab | AC terblokir | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q-04 | PM/BE | Data | AC-07 | Berapa nominal maksimum per transaksi? PRD hanya menyebut minimum Rp10.000. | BVA batas atas tidak bisa disusun | AC-07 | Open |
| Q-05 | DEV | Error & fallback | §6 | Kode/pesan error apa yang dikirim saat gateway timeout? | Expected negatif tidak spesifik | AC-11 | Open |

Buruk: "Akun owner untuk tes yang mana?" — pertanyaan data/akun tidak masuk `01-questions.md`; dicatat di kebutuhan data.
