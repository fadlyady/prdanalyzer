# fixtures/ — File uji GENERIK lintas project

File sintetis yang bisa dipakai project mana pun (PDF/gambar contoh, CSV edge case umum). Tidak boleh berisi data aplikasi.

## Urutan pencarian file upload/push (runner & guard)

1. `projects/<slug>/features/<fitur>/test-data/files/` — file khusus fitur (mis. CSV validasi broadcast)
2. `runner-skill/testcase-support/fixtures/` — file generik ini

Diatur di `scripts/lib/qa-paths.json` (`feature.test_files`, `fixtures`) dan dipakai `findSupportFile()` (Node) /
`find_support_file()` (Python). TC/plan cukup menyebut **nama file** (basename), bukan path.

## Aturan

1. TC yang memakai file eksternal wajib menyebut nama file persis; `qa_readiness.py tc` menandai file yang tidak ditemukan sebagai **Kurang**.
2. Bila lebih dari satu file cocok dan TC tidak menyebut nama, agent **wajib bertanya** — dilarang menebak.
3. Hanya `qa_sample_*` dan README yang di-commit; sisanya lokal.
