# Coverage, BVA & anti-redundansi

Dibaca sebelum langkah 5 (menulis `02-testcases.md`).

## 1. Coverage 3 tingkat

| Tingkat | Isi | Tipe ID |
| --- | --- | --- |
| 1 Alur bisnis utama | perjalanan nominal dari awal sampai selesai: input valid, konfigurasi default, siklus status standar, akses role yang berhak | `POS` |
| 2 Batas, sistemik, keamanan | batas data (min-1, min, maks, maks+1, UTF-8/emoji, presisi), konkurensi (klik ganda, edit bersamaan), ketahanan jaringan (timeout, offline-reconnect), RBAC & keamanan (akses URL langsung, IDOR/BOLA, token kedaluwarsa) | `BVA`, `NEG`, `SEC`, `CON` |
| 3 Charter eksploratif | tur heuristik ber-time-box: lacak data lintas antrean/pihak ketiga/DB; injeksi payload rusak & batal di tengah; pengguna tergesa (multi-tab, klik cepat, tombol kembali); eskalasi hak & ubah parameter | `EXP` |

Setiap AC minimal punya satu TC tingkat 1 atau 2. Risiko Critical/High minimal punya satu TC `core` atau `smoke` yang menutupnya
(`qa_exec_plan.py check` memperingatkan bila tidak).

## 2. Kedalaman BVA berbasis risiko

| Risiko AC/modul | Kedalaman | Titik nilai |
| --- | --- | --- |
| Critical, High | 3 nilai | min-1, min, min+1, maks-1, maks, maks+1 |
| Medium | 2 nilai | min-1, min, maks, maks+1 |
| Low | EP | 1 partisi valid, 1 partisi tidak valid |

## 3. Anti-redundansi

1. Nilai valid BVA (min, maks) sudah mewakili partisi valid: jangan buat TC alur utama terpisah untuk nilai yang sama.
2. Validasi beberapa field kosong pada form yang sama digabung dalam satu TC terstruktur bila langkahnya sama.
3. Skenario sama untuk beberapa role = satu TC dengan beberapa `{{role:x}}`, bukan TC kembar.
4. Kombinasi kondisi diturunkan dari tabel keputusan analisa; tidak menambah kombinasi yang hasil teramatinya identik.
5. Cek kecil di layar/state yang sama boleh digabung satu TC sesuai syarat `standards/testcase.md` §8 (role, platform, setup,
   prioritas & kelas sama; tanpa mutasi pengubah state di tengah; maks. ±10 baris expected).
6. Anti-redundansi tidak pernah menghapus skenario resmi dari inventaris sumber: setiap butir `contoh`/`skenario-uji` punya TC sendiri.

## 4. Format ID (immutable)

`<PLATFORM>-<MODUL>-<SUB>-<TIPE>-<SEQ>`

- PLATFORM: `WEB`, `MOB`/`AND`, `API`, `DB`, `JOB`, `CLI`, atau `ALL` (lintas platform; eksekutor dari field `Platforms`).
- MODUL/SUB: kode modul fungsional dari analisa (bukan nama produk).
- TIPE: `POS`, `NEG`, `BVA`, `SEC`, `CON`, `EXP`. SEQ: 3 digit. Bagian alur lintas role: akhiran `A`/`B`.
- ID tidak diubah saat revisi; TC yang tidak dipakai diberi `Status: Deprecated`, bukan dihapus.
