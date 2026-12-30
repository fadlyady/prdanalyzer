---
name: generate-testcase
description: >-
  Menyusun test case suite dari analisa PRD yang sudah disetujui (01-analysis.md) menjadi file test case kanonik
  02-testcases.md, Excel yang mengikuti template di repo, dan rencana eksekusi (wave, urutan, estimasi, jadwal) yang bisa
  dipakai tester manual maupun automation. Mencakup coverage 3 tingkat, BVA berbasis risiko, review adversarial,
  grounding navigasi UI, kebutuhan data uji, dan strategi eksekusi per TC (smoke/core/integrasi). Pakai saat user meminta
  generate/buat/susun/ekspor test case, skenario uji, atau test suite dari analisa PRD/TRD (generate test case, test cases,
  test suite, skenario pengujian).
metadata:
  authoring: v1
---

# Generate Test Case

Mengubah `01-analysis.md` menjadi suite test case yang siap dieksekusi manual maupun otomatis, lengkap dengan strategi
eksekusinya. Markdown `02-testcases.md` adalah sumber kebenaran; Excel dan rencana eksekusi dibuat skrip dari file itu.

Acuan tertinggi: `agents/shared/FOUNDATION.md` dan `agents/shared/CORE_RULES.md`. Kontrak field TC:
`agents/shared/standards/testcase.md`. Strategi eksekusi: `agents/shared/standards/execution-plan.md`.

## Masukan & keluaran

| | Artefak (folder `projects/<slug>/features/<fitur>/`, nama `<prefix>_<fitur>_<nama>`) |
| --- | --- |
| Masukan | `00-scope.md` (kedalaman, target eksekusi, **Konteks eksekusi**), `01-source-inventory.md`, `01-analysis.md` (AC, risiko, prioritas), `01-questions.md`, dokumen sumber di `00-source/` |
| Knowledge | `projects/<slug>/knowledge/{web,mobile,api,db}/`, `projects/<slug>/context/` (glossary, RBAC), `projects/<slug>/resources.yaml`, `runner-skill/testcase-support/qa-learnings.md` |
| Keluaran | `02-testcases.md` (kanonik), `02-testcases.xlsx` (template repo), `01-data-requirements.md`, `03-execution-plan.md/.xlsx` |

Profil aktif & folder fitur: `python3 scripts/qa_feature.py where` (buat folder dengan `qa_feature.py init <fitur>` bila belum ada).
Nilai rahasia tidak pernah dibaca atau ditulis: pakai alias `{{role:x}}`, `{{secret:KEY}}`, `{{data.x}}`, `db:<fungsi>`.

## Langkah

1. **Baca sumber.** `00-scope.md`, `01-source-inventory.md`, seluruh `01-analysis.md` (AC, matriks risiko, pilar, asumsi, Q-xx
   terbuka) dan dokumen sumber. Setiap butir inventaris berjenis `contoh`/`skenario-uji` (skenario/sampel uji resmi PRD/TRD) mendapat
   TC sendiri dan ID-nya ditulis di kolom TC inventaris; bagian sumbernya dibaca ulang dari file, bukan dari ringkasan. Catat AC
   yang masih `[PENDING Q-xx]` beserta expected sementaranya.
2. **Baca template & strategi.** Jalankan `python3 scripts/tc_template.py check` (harus OK) dan
   `python3 scripts/tc_template.py describe`. Field yang wajib diisi dan domain nilainya diambil dari keluaran `describe`,
   bukan dari daftar kolom tetap. Kolom template bertanda `from: ai` ditulis sebagai `- **X <kolom>**:` sesuai instruksinya.
3. **Baca standar & sumber daya.** `standards/testcase.md`, `standards/execution-plan.md` §1–§2, dan
   `projects/<slug>/resources.yaml` (kuota, jeda, akun sekali jalan) bila ada. Grounding navigasi: `references/navigation-grounding.md`.
4. **Satu jeda konfirmasi ke user** (gabungkan, jangan bertanya berkali-kali):
   - ≥5 kandidat adversarial (`references/adversarial.md`);
   - usulan TC smoke (alur dasar, ±5–10% suite, tanpa integrasi eksternal);
   - kebijakan eksekusi: TC yang menyentuh sistem luar/manipulasi data dijalankan di W4, pengecualian `core (alasan: …)` bila
     integrasi adalah inti fitur; layer yang realistis diuji (UI saja, atau + DB/API);
   - konflik grounding UI yang belum terjawab;
   - **Konteks eksekusi** bila `00-scope.md` belum mengisinya: mode default (manual/auto/campuran), pelaku per aksi (role UI, tester
     API/DB, tim lain), sumber akun, kebijakan data default, acuan bila dokumen berbeda, pihak yang perlu mendukung run.
     Jawaban ditulis ke `00-scope.md › Konteks eksekusi` (dipakai untuk `Mode`, role, dan tag `butuh-<pihak>` per TC).
   Bila user tidak ada: pakai usulan sendiri, tulis keputusannya di header file, lanjut.
5. **Tulis `02-testcases.md`.** Ikuti `standards/testcase.md` (terutama §6 expected sementara, §7 bahasa & bagian `## Istilah`,
   §8 penggabungan) dan `references/coverage-and-bva.md`. Mulai file dengan bagian `## Istilah`. Setiap TC memuat:
   `Covers`, `Priority` (dari matriks risiko), `Description`, `Tags`, `Platforms`, `Layers`, `Role`, `Blocked by`,
   `Depends on` (bila alur lintas role), `Test data`, strategi eksekusi (`Exec class`, `Integrasi`, `Mode`, `Setup group`,
   `Resources`, `Window` — §Aturan inti), `Precondition`, `Steps` (mutasi diberi `[MUTATION:<jenis>]`), `Expected` per layer
   dengan label sumber, `Konfirmasi` bila ada pertanyaan terbuka. Expected berisi nilai konkret per klausa AC — tanpa "sesuai
   dokumen/jawaban". Baris `Eksekusi` **tidak** diisi; skrip yang menulisnya.
6. **Kebutuhan data & kelayakan eksekusi.** `python3 scripts/qa_readiness.py tc <02-testcases.md>` → `01-data-requirements.md`.
   Skrip ini juga menjalankan `tc_template.py check`, `qa_exec_plan.py check`, `qa_tc_quality.py` (AC & inventaris tanpa TC = error;
   expected sementara, istilah, rujukan kosong, klausa AC, `Layers`, ukuran TC, tag pihak lain = peringatan), dan `qa_tc_selfcheck.py` (kontrak eksekutor:
   role dikenal, label `[MUTATION]` tidak lebih ringan dari klasifikasi engine, update/delete menyebut data/TAG, penerima external
   dari `.secrets`, format `Blocked by`). Perbaiki error; peringatan yang relevan diperbaiki di TC sebelum diserahkan.
   Item "Kurang" ditunjukkan ke user; yang sengaja di-skip → ulang dengan `--mark-blocked`.
7. **Rencana eksekusi.** `python3 scripts/qa_exec_plan.py build <folder fitur> [--layers ui,db] [--platform web]`.
   Error `check` (siklus, Depends on hilang, smoke bergantung non-smoke, integrasi tanpa alasan) diperbaiki di file TC lalu
   build ulang. Peringatan dilaporkan apa adanya.
8. **Ekspor Excel.** `python3 scripts/tc_template.py export <02-testcases.md>` lalu `python3 scripts/tc_template.py verify <02-testcases.md>`
   → harus `VERIFY OK`. Uji parser eksekutor terkait:
   `python3 agents/skills/browser-qa-execution/scripts/parse_testcase.py <file>` dan/atau
   `python3 agents/skills/mobile-qa-execution/scripts/parse_mobile_testcase.py <file> --platform android`.
9. **Checkpoint review flow.** `python3 scripts/qa_flow_review.py <folder fitur> --stage M2`; bersama user isi "Berjalan baik" dan
   "Kurang pas" di `04-flow-review.md` (`standards/artifacts.md` §3). TC yang ditambahkan setelah suite diserahkan diberi tag
   `tambahan-YYYYMMDD`.
10. **Ringkasan ke user** (angka dari keluaran skrip, bukan hitungan sendiri): jumlah TC per wave & prioritas, Est total dan jumlah
   hari, TC belum siap (Blocked by / data Kurang), peringatan `check`, dan path ketiga artefak. ID TC yang disebut harus
   dicari dulu di file.

## Aturan inti

- **Satu TC = satu niat uji.** Alur yang butuh beberapa role berurutan dipecah `…-001A` / `…-001B` dengan `Depends on`.
  Skenario sama untuk beberapa role boleh satu TC dengan beberapa `{{role:x}}`.
- **Prioritas** dari matriks risiko analisa: Critical → P1, High → P2, Medium → P3, Low → P4. Jangan dinaikkan karena
  "penting"; jangan semua P2 (`check` memperingatkan bila satu prioritas >50% suite).
- **Layer hanya yang bisa diamati.** `[API]`/`[DB]`/`[LOG]` hanya bila ada di knowledge atau dokumen sumber; bila tidak,
  narasi fungsional `[Service/Contract] …`. Expected tanpa label sumber tidak boleh.
- **Tidak mengarang** menu, tombol, endpoint, tabel, atau data asli. Data orang/nomor/akun lewat `{{secret:KEY}}`;
  data non-sensitif lewat `{{data.x}}` (overlay fitur `test-data/sets.yaml`); data buatan run `{{TAG}}`; tanggal relatif `{{date:+35d|id-long}}`.
- **Status desain** (`standards/testcase.md` §6): pertanyaan yang hanya memengaruhi expected atau cara menjalankan → `Ready` +
  `Konfirmasi: Q-xx` + expected sementara berlabel. `Draft` + `Blocked by` hanya bila skenario tidak bisa dijalankan (fitur belum
  rilis, akses/akun belum ada); langkah & expected tetap lengkap. Data default + keterangan TC pemakai lebih baik daripada kosong.
- **Bisa dipahami tanpa PRD/TRD** (§7): bagian Istilah, bahasa sederhana dengan nama teknis dalam kurung, satu nama untuk satu hal,
  variabel selalu disertai deskripsi, tanpa "jalankan sesuai contoh X".
- **Gabung skenario** hanya bila role, platform, setup, layar, prioritas, dan kelas sama serta tanpa mutasi yang mengubah state di
  tengah (§8).
- **Strategi eksekusi per TC** (definisi lengkap `execution-plan.md`):
  - `Exec class`: `smoke` (dipilih di langkah 4), `core` (menutup AC/risiko Critical/High, terbukti di sistem sendiri),
    `happy`, `negative`, `edge`, `integration`, `extended` (P3–P4, kosmetik, kompatibilitas), `exploratory` (charter).
    Kosong = skrip memakai aturan default; isi bila kelasnya keputusan desain.
  - `Integrasi`: sistem luar/efek samping (`meta`, `whatsapp`, `payment-gateway`, `email`, `sms`, `webhook`,
    `data-existing`, `scheduled`) atau `—`. Integrasi ≠ `—` → `integration` (W4) kecuali `core (alasan: …)`.
  - `Mode`: `auto`, `semi` (ada langkah manual, mis. membaca OTP; beri asersi sesudahnya), `manual` (termasuk langkah yang
    mengubah/mengirim ulang request — runner UI tidak bisa; atau pindahkan ke `Platforms: api`).
  - `Setup group`: `SG-xx <ringkas>` untuk TC dengan precondition/data/halaman sama (Est persiapan dihitung sekali).
  - `Resources`: `<jenis>:<n>@<role|akun>` sesuai `kinds` di `resources.yaml`, mis. `otp:1@owner; wd:1@owner`. Hitung setiap
    submit yang memakai kuota (termasuk persiapan state) dan tandai langkahnya `[USES:<jenis>]`.
  - `Chain`: `<nama> · <n>` bila TC butuh state yang dibentuk TC sebelumnya dalam sesi yang sama (urutan dijaga skrip).
  - `Window`: jendela waktu bila TC bergantung jam (mis. reset harian).
- **Estimasi tidak ditulis AI.** Est, urutan, wave, dan jadwal dihitung `qa_exec_plan.py` (rumus + kalibrasi).
- **Excel tidak ditulis tangan.** Selalu lewat `tc_template.py export` mengikuti template repo; perubahan template tidak
  memerlukan perubahan skill ini.

## Ringkasan akhir (format)

```text
Suite <fitur>: <n> TC (P1 a · P2 b · P3 c · P4 d) | Ready <r> · Draft <d>
Rencana: W0 <x> · W1 <x> · W2 <x> · W3 <x> · W4 <x> · W5 <x> | Est <jam> (<hari> hari)
Inventaris sumber: <n> butir, skenario/contoh resmi ber-TC <x>/<y>
Konfirmasi saat run: <Q-xx (n TC)>
Belum siap: <daftar singkat Blocked by / data Kurang>
Peringatan check & mutu: <daftar>
File: 02-testcases.md · 02-testcases.xlsx (VERIFY OK) · 03-execution-plan.md/.xlsx · 01-data-requirements.md
```

## Referensi

- `references/coverage-and-bva.md` — coverage 3 tingkat, kedalaman BVA berbasis risiko, anti-redundansi, format ID.
- `references/adversarial.md` — format & contoh kandidat adversarial untuk langkah 4.
- `references/navigation-grounding.md` — grounding UI 3 sumber, penanganan konflik, modul tanpa dokumentasi.
- `references/examples.md` — satu TC baik dan satu buruk beserta alasannya.
- `agents/shared/standards/testcase.md`, `execution-plan.md`, `executor-contract.md`, `artifacts.md`, `status-verdict-evidence.md`.
