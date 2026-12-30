# Charter eksploratif web

Charter dijalankan **nyata** (klik, ketik, reload, Escape) dan hanya bila dipilih di plan (`charters`, `allowed_actions`) dan
disetujui. Charter yang tidak dijalankan ditulis "TIDAK DIJALANKAN" di laporan, tidak pernah diisi PASS tanpa observasi. Charter
tidak memengaruhi verdict TC, tetapi FAIL charter disebut di catatan verdict dengan screenshot.

Format hasil (`runs/<run>/charters.json` atau `exploratory_scenarios` di data laporan):
`[{"charter": "...", "action": "yang dilakukan", "observed": "yang terlihat", "verdict": "PASS|FAIL|OBSERVATION", "evidence": "<file>"}]`

| # | Charter | Yang dilakukan | Yang diamati |
| --- | --- | --- | --- |
| 1 | Pengguna tidak sabar | klik cepat 2–3 kali tombol submit/aksi utama | tombol disabled, tidak ada kiriman ganda |
| 2 | Input batas & ekstrem | 256 karakter, `<script>`, `' OR 1=1`, emoji multi-byte | layout tidak rusak, validasi/sanitasi bekerja |
| 3 | Refresh & retensi state | reload saat drawer/modal terbuka atau form terisi sebagian | kembali ke state aman, tanpa layar putih/error |
| 4 | Backdrop & Escape | buka modal/drawer/popover, tekan Escape dan klik backdrop | tertutup bersih tanpa submit tak sengaja |
| 5 | Reset filter & paginasi | hapus semua filter/pencarian | tabel kembali ke daftar default yang utuh |
