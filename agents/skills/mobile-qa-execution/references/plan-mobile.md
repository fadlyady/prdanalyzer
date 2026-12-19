# Plan mobile (qa-plan/v1, platform android): isi langkah & pola

Kontrak umum: `agents/shared/standards/executor-contract.md`. Setiap langkah plan menunjuk langkah TC (`tcStep`) atau baris
Expected (`tcExpected`). Mutasi dideklarasikan `mutation: {category, allowUntagged?, data?}` (bukan `isMutation`/`mutationType`).
Plan format lama: `python3 scripts/qa_plan.py migrate <plan-lama.json> --testcases <02-testcases.md> --role <role>`.

## Menerjemahkan langkah TC

| Pola langkah TC | Aksi |
|---|---|
| "Buka aplikasi … dan login sebagai X" | Sudah ditangani batch login. Verifikasi role cocok. |
| "Buka menu A > B" / "akses menu A" | `qa_inspect_screen` → menu ☰ (`position: app-bar-kiri` / id `*_drawer_*` di locator_map) → tap item A → tap B |
| "Pilih tab X" / "pilih chip X" | `tap {label:"X"}`; jika ambigu (tab vs chip sama nama) gunakan `ref` hasil inspect sesuai konteks |
| "Pilih percakapan/pelanggan Y" | `tap {contains:"Y"}` pada list (`id: …item_*`); tidak tampil → `scroll` lalu ulangi (otomatis scroll-until-visible) |
| "Pada field X, masukkan Y" | `type {label:"X"} value:"Y"` (label/hint field) |
| "Klik tombol X" | `tap {label:"X"}`; bila mutasi, langkah plan memuat `mutation.category` |
| Tombol mutasi tanpa ID/label (mis. Kirim, tambah media) | `tap {relativeTo:{id:"<anchor ber-ID>"}, side:"right"}` + `mutation.category` wajib (mis. `external` untuk kirim pesan ke orang) → tier `anchored` (LOW), screenshot `_anchored_before/after.png` otomatis. Jangan pakai `xy`. |
| "Scroll / geser ke …" | `scroll {direction}` atau target dengan scroll otomatis |
| "Tekan back / kembali" | `back` |
| Airplane mode / offline | `qa_device_control network_off` … `network_on` |
| Dark mode / font besar / rotasi / background / kill app | `qa_device_control` sesuai aksi |
| Langkah di luar app (sistem/API/pelanggan via kanal eksternal/web dashboard) | **Tidak dieksekusi**: precondition manual atau langkah `{"manual": ...}`; catat di notes |


Prinsip:
- Inspect sebelum bertindak bila layar belum dikenal; urutan target: `id` → `label` exact → `contains`. `xy` hanya untuk navigasi
  non-mutasi tanpa alternatif; **koordinat mentah tidak pernah untuk mutasi**.
- Target ambigu (`candidates`) → pilih `ref` hanya bila konteks TC jelas; selain itu langkah `PARTIAL TEST WITH REASON: locator ambigu`.
- Respons `PARTIAL TEST WITH REASON` dari server (safe, kategori di luar mode, data tanpa TAG, finansial, penerima di luar allowlist,
  koordinat, logout) → hentikan langkah mutasi itu, salin `reason`, lanjutkan assertion yang masih bisa.
- Assertion visual murni (warna, posisi, ikon) yang tidak terbaca dari accessibility tree → screenshot + `visualReview` → maksimal
  `PASSED (LOW CONFIDENCE)` sampai ditinjau.

## Confidence & status khusus mobile

- Ada `confidence: LOW` pada langkah/assertion yang **diuji** (fuzzy, text-node, koordinat, visual) → maksimal `PASSED (LOW CONFIDENCE)`.
- Langkah persiapan/navigasi bertanda `setup: true` yang LOW tidak menurunkan status bila hasilnya dibuktikan assertion HIGH
  sesudahnya (tetap dicatat di notes).
- Langkah `expectNoGuard: true` gagal bila memicu guard event (app keluar ke launcher).
- Langkah di luar app (`{"manual": "instruksi"}`) → runner berhenti, QA mengerjakan lalu Enter (atau ketik catatan / `gagal <alasan>`).
  Tanpa catatan + ada asersi sesudahnya → PASSED; selain itu maks. LOW (`agents/shared/standards/executor-contract.md` §5, D-048).

## Field plan tambahan

**Data uji dibuat saat run (`setup`)** — mis. video yang direkam langsung di device lalu dikirim ke room uji:
- `plan.setup[]`: kasus persiapan (tidak dihitung di ringkasan). `provides` di setup + `requires` di TC → TC otomatis `SKIP WITH REASON` bila datanya gagal dibuat.
- `qa_device_control camera_video` (buka kamera sistem mode video), `save_latest_video` (value = nama; salin rekaman terbaru DCIM ke `/sdcard/Download/qa_<nama>.mp4` + salinan di folder run untuk cek metadata `ffprobe`), `activate_app`.
- Orientasi file rekaman mengikuti posisi **fisik** HP (sensor), bukan rotasi layar Appium → pakai step `{"manual": "instruksi"}`: runner berhenti, QA memiringkan HP, lalu tekan Enter.
- `manualFallback` (+ `manualCompletes`) pada step `targets`: bila elemen tidak berlabel/ID (mis. tombol kirim) atau mutasi via koordinat diblokir, QA diminta melakukan aksi itu secara manual. **Aturan keras tetap berlaku**: runner tidak pernah mengirim lewat koordinat.
- Caption ber-`${TAG}` menandai bubble milik run ini; target `{"near": "<caption>", "pick": "above"}` menekan media tepat di atas caption (scroll bila perlu). Jalankan ulang TC tanpa membuat data lagi: `--skip-setup --tag <TAG>`.
- TC orientasi/visual memakai `visualReview` → status maksimal `PASSED (LOW CONFIDENCE)` sampai agent meninjau screenshot/rekaman.

## Picker sistem, toast & izin

- **Picker sistem** (Photo Picker/Galeri, Files/DocumentsUI, Kamera, chooser) dianggap bagian sah alur: tidak memicu Build Guard dan elemennya bisa di-tap. Tambah package lain via `.secrets/<ALIAS>.env` `MOBILE_EXTERNAL_ALLOWLIST`. Batal picker = aksi `back`.
- **Toast** tampil ±2–3 detik: server mencatat semua teks/toast yang terlihat sejak aksi terakhir. Gunakan `toast_contains` segera setelah aksi, `seen_text` / `not_seen_text` (mis. memastikan pesan "hubungi CS" tidak pernah muncul).
- **Izin**: `qa_device_control revoke_permission|grant_permission` (value mis. `CAMERA`; mencabut izin akan me-restart proses app — lakukan sebelum membuka layar uji) dan `permission_dialog allow|deny|leave` untuk menguji dialog izin. Semua dikembalikan saat `restore`/`qa_close_app`.
