# Contoh TC baik dan buruk

## Baik

```markdown
### ALL-ORD-CHKO-POS-001: Checkout dengan saldo cukup menghasilkan order lunas
- **Covers**: AC-03, RSK-002
- **Priority**: P1 | **Type**: Functional | **Status**: Ready
- **Description**: Pembeli dengan saldo cukup menyelesaikan checkout dan order tercatat lunas.
- **Tags**: smoke, checkout
- **Platforms**: web
- **Layers**: UI, DB
- **Role**: {{role:buyer}}
- **Blocked by**: —
- **Test data**: {{data.buyer_balance_ok}}, {{data.product_a}}
- **Exec class**: smoke | **Integrasi**: — | **Mode**: auto
- **Setup group**: SG-01 saldo cukup
- **Resources**: saldo:1@buyer
- **Precondition**:
  1. Saldo akun lebih besar dari harga {{data.product_a.name}}.
- **Steps**:
  1. Buka menu Produk > {{data.product_a.name}}.
  2. Klik tombol "Beli".
  3. Klik tombol "Bayar". [MUTATION:financial]
- **Expected**:
  - [UI] Tampil "Pembayaran berhasil" beserta nomor order baru; tidak ada error state. [PRD §4.2]
  - [DB] Order {{capture.order_id}} berstatus lunas; saldo berkurang sebesar harga. [DB orders]
- **Capture**: order_id ← nomor order pada [UI]
```

Alasan: satu niat uji; prioritas dari risiko; navigasi dari knowledge; data lewat variabel; mutasi diberi label; setiap expected
punya layer dan sumber; strategi eksekusi diisi sehingga skrip bisa menempatkannya di W0 tanpa menebak.

## Buruk

```markdown
### TC-01: Test checkout
- **Priority**: High
- **Steps**:
  1. Buka https://app.contoh.test/checkout lalu login dengan email dan kata sandi asli milik pengguna.
  2. Beli produk dan cek semuanya berjalan normal, lalu cek juga refund dan notifikasi email.
- **Expected**:
  - Berhasil.
  - API POST /api/v2/checkout/confirm return 200.
```

Masalah: ID tidak mengikuti format; prioritas bukan P1–P4 dan tanpa `Covers`; URL & akun asli tertulis; satu TC menguji
tiga niat (checkout, refund, email); expected tidak teramati ("berhasil") dan tanpa label sumber; endpoint dikarang;
refund/email (integrasi) tidak dipisah sehingga tidak bisa dijadwalkan di W4; tidak ada `[MUTATION:…]`.

## Pertanyaan terbuka & bahasa (D-054, D-055)

Buruk:

```markdown
- **Status**: Draft
- **Blocked by**: Q-02
- **Steps**:
  1. Jalankan langkah-langkah contoh 1 TRD §6.2.4.
- **Expected**:
  - [UI] Banner tampil/tidak sesuai jawaban Q-02. [PENDING Q-02]
  - [DB] `used_amount` 0, `prior_cycle_refund_amount` 1.000. [TRD §6.2.4]
```

Masalah: TC tidak bisa dijalankan padahal hanya expected-nya yang belum pasti; langkah hanya merujuk dokumen; istilah kolom tanpa
penjelasan sehingga tester harus membuka TRD.

Baik:

```markdown
- **Status**: Ready | **Blocked by**: — | **Konfirmasi**: Q-02
- **Steps**:
  1. Atur pemakaian akun uji menjadi 27.000 dari plafon 30.000 (90%).
  2. Buka menu WhatsApp Credit.
- **Expected**:
  - [UI] Banner kuning "Plafon credit hampir habis" tampil di 90% tepat. [ASUMSI QA: batas inklusif, mockup] [PENDING Q-02]
  - [DB] Pemakaian siklus berjalan (kolom `used_amount`, lihat Istilah) = 27.000. [TRD §6.2.4]
```

Alasan: dijalankan sekarang; bila hasil berbeda dari asumsi → PARTIAL menunggu Q-02, bukan FAILED; nilai konkret per langkah;
istilah teknis dijelaskan di bagian Istilah dan ditulis dalam kurung setelah nama bisnisnya.
