# UI knowledge per aplikasi mobile (dibaca sebelum menyusun plan)

**Prinsip: satu folder = satu package. Knowledge app lain TIDAK BOLEH dipakai.**

1. **Tentukan package** dari hasil `qa_init_app` (`app.package`, mis. `com.example.app.staging`) — bukan dari nama app atau tebakan. Varian production (`variants.production`) punya knowledge sendiri bila pernah diuji, tidak dicampur.
2. **Baca** `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md`:
   - bagian **Jebakan yang Diketahui** dan **Known Issues** wajib dipertimbangkan saat menulis langkah & ekspektasi;
   - pakai `resource-id` dari tabel layar (confidence HIGH) sebelum label/posisi; ikuti **Cara mencapai** untuk navigasi;
   - untuk picker/komponen OS, baca `runner-skill/mobile-execution/system-knowledge/<package-picker>/ui-knowledge.md` (contoh: `system-knowledge/com.google.android.documentsui`).
3. **Folder knowledge belum ada** (app baru) → jalankan probe untuk app tersebut, lalu lanjutkan dengan `qa_inspect_screen`. Jangan menyalin selector dari app lain.
4. **Selector di knowledge berstatus `stale`** atau tidak ditemukan saat eksekusi → anggap UI berubah: verifikasi dengan `qa_inspect_screen`, jangan memaksa selector lama.
5. **Setelah setiap run/probe** knowledge diperbarui otomatis (runner & probe memanggil `update_ui_knowledge.py --package <package>`; sumber dengan package lain ditolak). Elemen tidak pernah dihapus; yang tidak terlihat 2x → `stale`.
6. **Kurasi** (judul layar, cara mencapai, jebakan baru, known issue baru) ditulis di `knowledge/<package>/seed.json`, lalu `update_ui_knowledge.py --seed <seed.json>`. Layar hasil ingest otomatis berlabel *(auto, perlu kurasi)* → gabungkan dengan `absorb` di seed.

Pola generik lintas app (bukan khusus satu app):
- Flutter: tombol muncul 2 node (wrapper + node aktif) dengan id & bounds sama; label di node anak `*_label` — sudah ditangani resolver.
- Container/sheet berisi banyak item berlabel dibaca sebagai gabungan label; target item dengan ID-nya.
- Kill app saat picker terbuka → Android memulihkan picker di atas app (perilaku OS).
- Mencabut izin (`revoke_permission`) me-restart proses app.
