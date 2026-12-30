# Standar Strategi Eksekusi (M3) — kelas, wave, urutan, estimasi

Strategi eksekusi diputuskan saat desain test case (Tool A) dan dipakai apa adanya saat eksekusi manual maupun otomatis
(Tool B). Skrip: `python3 scripts/qa_exec_plan.py build|check|calibrate <fitur>`. Keputusan: D-031–D-034, D-038.

## 1. Field per TC (di `02-testcases.md`)

| Field | Nilai | Pengisi |
| --- | --- | --- |
| `Exec class` | `smoke` · `core` · `happy` · `negative` · `edge` · `integration` · `extended` · `exploratory` | AI (aturan §2); boleh `core (alasan: …)` untuk pengecualian |
| `Integrasi` | `meta`, `whatsapp`, `payment-gateway`, `email`, `sms`, `webhook`, `data-existing`, `scheduled`, … atau `—` | AI |
| `Mode` | `auto` · `semi` (ada langkah manual, mis. membaca OTP) · `manual` (dikerjakan QA lewat lembar manual, tidak masuk plan runner — termasuk langkah yang mengubah/mengirim ulang request). Ditentukan **per TC** dari kriteria §1a dan default di `00-scope.md › Konteks eksekusi` | AI |
| `Setup group` | `SG-xx <ringkas>`: TC dengan precondition/data/halaman yang sama | AI |
| `Resources` | `<jenis>:<n>@<akun atau role>` dipisah `;`, mis. `otp:1@owner_vip; wd:1@owner_vip`. Hitung **setiap** submit yang memakai kuota, termasuk persiapan state; langkahnya diberi penanda `[USES:<jenis>]` (dicek `qa_tc_selfcheck.py`) | AI, mengacu `projects/<slug>/resources.yaml` |
| `Chain` | rantai state opsional `<nama> · <n>`: TC ke-n membutuhkan state yang dibentuk TC ke-(n−1) (mis. saldo/akumulasi tertentu). Dijadwalkan berurutan tanpa disela, satu wave & satu hari; di runner anggota berikutnya BLOCKED bila anggota sebelumnya tidak PASSED (D-049). Bukan pengganti `Depends on` (lintas role/run) | AI |
| `Window` | jendela waktu opsional, mis. `00:00–00:15 WIB` | AI |
| `Eksekusi` | `W1 · #012 · 6 mnt · hari 2` (wave · urutan · estimasi · hari jadwal) | **skrip**, jangan diisi manual |

## 1a. Mode per TC & proyek campuran auto/manual (D-058)

Satu fitur boleh berisi TC `auto`, `semi`, dan `manual` sekaligus. Default fitur dan kriterianya ditetapkan sekali di
`00-scope.md › Konteks eksekusi` (ditanyakan di awal M2 bila belum terisi); setiap TC lalu dinilai:

| Kondisi TC | Mode |
| --- | --- |
| Semua langkah UI ter-grounding (selector/knowledge ada), tanpa pihak lain, tanpa jendela waktu nyata/perangkat fisik, data tersedia | `auto` (kecuali default fitur `manual`) |
| Ada satu–dua langkah di luar sistem (baca OTP, nyalakan/matikan perangkat) dengan asersi otomatis sesudahnya | `semi` |
| Butuh pihak lain (DEV/tim bisnis memicu event, menjalankan script), manipulasi request, jendela waktu nyata (cut-off), penilaian visual mendalam, atau API tanpa eksekutor | `manual` (+ tag `butuh-<pihak>` bila ada pihak lain) |

Pelaksanaan campuran tidak butuh alur lain: `qa_exec_plan.py build` menjadwalkan semuanya dalam satu urutan; TC `auto`/`semi` masuk
plan runner, TC `manual` dikerjakan di lembar "Urutan Eksekusi" lalu diimpor (`qa_manual_results.py import`). Ringkasan fitur, review,
dan verdict menggabungkan keduanya karena format run-nya sama.

## 2. Kelas eksekusi (aturan default)

- `smoke`: jalur bahagia minimal per alur inti (login → fitur terbuka → transaksi inti sukses), ±5–10% suite.
  Tanpa integrasi eksternal, tanpa mutasi data yang sudah ada, tanpa `Depends on` ke TC non-smoke. Dipilih AI/user, tidak pernah ditebak skrip.
- `core`: TC positif/negatif kritis yang menutup AC berisiko Critical/High atau pilar Financial/Compliance/Security,
  dan dapat dibuktikan di dalam sistem sendiri.
- `integration`: bergantung pada sistem luar (Meta/WABA, pesan terkirim ke orang, payment gateway, email/SMS, webhook pihak ketiga)
  atau memanipulasi data berdampak (ubah/hapus data yang sudah ada, data terjadwal, saldo/kuota). **Prioritas risiko tetap**,
  tetapi dijalankan setelah skenario utama (W4). Pengecualian: bila tujuan fitur itu sendiri adalah integrasinya, alur intinya boleh
  `core (alasan: …)`.
- `happy`: TC positif lain. `negative`/`edge`: NEG/BVA/SEC/CON di luar core. `extended`: P3–P4, kompatibilitas, kosmetik.
  `exploratory`: charter time-box; hasilnya observasi, tidak pernah PASSED default.

Default skrip bila `Exec class` kosong: tag `smoke` → `smoke`; ID tipe `EXP` → `exploratory`; `Integrasi` ≠ `—` atau langkah
`[MUTATION:external]` → `integration` (mutasi `financial` di sistem sendiri tidak otomatis integrasi); NEG/BVA/SEC/CON → `negative` (BVA → `edge`); POS yang menutup AC/risiko Critical/High atau berprioritas P1 → `core`;
POS lain → `happy`; non-POS P3/P4 → `extended`.

## 3. Wave & aturan lanjut

| Wave | Isi | Aturan |
| --- | --- | --- |
| W0 Smoke | `smoke` | Ada TC smoke **FAILED** product/environment → run berhenti, laporkan blocker. TC smoke BLOCKED karena data/akun tidak menghentikan run; hanya TC yang bergantung padanya ikut BLOCKED. `--continue-on-gate-fail` untuk keputusan sadar. |
| W1 Core | `core` | FAILED P1/P2 → laporkan segera (defect dini) |
| W2 Happy | `happy` | — |
| W3 Negatif/Edge/Extended | `negative`, `edge`, `extended` | Boleh dipotong bila waktu habis (urut prioritas) |
| W4 Integrasi | `integration` | Setelah W0–W3; dijadwalkan dengan pihak terkait; teardown wajib |
| W5 Eksploratif | `exploratory` | Time-box |

Ukuran smoke ±10% hanya **peringatan** (`check`), bukan ambang gagal. Satu TC smoke FAILED (product/environment) cukup untuk berhenti
karena kegagalan alur dasar membuat TC lain gagal/BLOCKED dengan sebab yang sama.

Pelaksanaan (Tool B): `qa_plan.py init … [--wave W0,W1] [--day N] [--layers ui,db]` membawa `wave`/`order` dari baris Eksekusi ke plan;
runner web & mobile (`scripts/lib/wave_gate.cjs`) menjalankan sesuai urutan, menerapkan gate W0, dan menulis ringkasan per wave
(`runner_results.json › waves`, `report_data.json › waves`). `--wave` menjalankan wave tertentu saja; `--continue-on-gate-fail`
melanjutkan setelah gate gagal (tercatat).

## 4. Urutan di dalam wave

Dependency (topological `Depends on`) → sesi `platform × role × akun` (1 run = 1 role) → `Setup group` → `Window` & budget
sumber daya harian → prioritas → ID. Siklus dependensi = error.

## 5. Estimasi (`Est`, menit)

| Komponen | Default manual | Sumber |
| --- | --- | --- |
| Persiapan TC | 2 | tetap |
| Persiapan setup group (hanya TC pertama di grup) | 5 | `Setup group` |
| Per langkah | 0,75 | `Steps` |
| Per expected yang dicek (layer dalam scope run) | 0,5 | `Expected` |
| Per langkah manual/semi | 2 | `Mode` + kata "manual"/"OTP" di langkah |
| Per mutasi | 1 | `[MUTATION:*]` |
| Ganti akun di alur (bagian A/B) | 3 | `Depends on` lintas role |

- Waktu tunggu (cooldown, async, jendela) dihitung di jadwal sesi, bukan di TC.
- Koefisien ditimpa per project di `project.yaml › estimation` (`prep`, `group_prep`, `step`, `expected`, `manual_step`, `mutation`, `role_switch`, `day_minutes`).
- Est otomatis: median durasi TC itu dari run sebelumnya; tanpa riwayat = Est manual.
- **Kalibrasi:** `qa_exec_plan.py calibrate <fitur> [--apply]` dari kolom `Durasi aktual` lembar manual dan durasi run.

## 6. Layer per run

Layer yang dijalankan dipilih user per run (`--layers ui[,db,api]`). Layer lain = NOT IN SCOPE, tidak menurunkan status TC, disebut
di pernyataan scope. Est, jadwal, dan readiness hanya menghitung layer yang dipilih (D-032).

## 7. Keluaran

- `<slug>_<fitur>_03-execution-plan.md`: ringkasan per wave & hari, alasan pergeseran jadwal, peringatan `check`.
- `<slug>_<fitur>_03-execution-plan.xlsx`: sheet **Ringkasan** (progres per wave, verdict sementara, perlu tindakan, jadwal),
  **Urutan Eksekusi** (lembar kerja; kolom Hasil berupa dropdown status standar), **Riwayat Hasil** (semua run per TC).
- Baris `- **Eksekusi**: …` ditulis balik ke `02-testcases.md` (`--no-writeback` untuk tidak menulis).
- Hasil uji per TC juga ditulis ke file test case (kolom "Status Hasil Uji" + bagian otomatis MD, D-038).
- Lembar manual yang sudah diisi: `python3 scripts/qa_manual_results.py import <xlsx> [--refresh]` → satu run standar per sesi
  `runs/run_<fitur>_manual_<ts>_<platform>-<role>/` sehingga ringkasan, review, verdict, dan Riwayat Hasil sama dengan run otomatis.
  Baris yang sudah diimpor dilewati; isian manual di lembar dipertahankan saat `build` ulang.
- Opsi `--layers`/`--platform` terakhir disimpan di `reports/exec_plan_options.json`; `qa_tc_status.py` membangun ulang rencana
  (tanpa writeback) setiap kali status hasil uji diperbarui.

## 8. Sumber daya terbatas (`projects/<slug>/resources.yaml`)

- `kinds`: kuota per akun per hari (`quota_per_day`), jeda antar-pemakaian (`cooldown_min`), jam reset (`reset`). TC menulis
  `Resources: <jenis>:<n>@<role|akun>`; role diterjemahkan ke akun lewat `project.yaml › platform_accounts`/`roles`.
- `one_shot`: status akun sekali jalan; TC `changed_by` otomatis dijadwalkan setelah semua `needed_by` (dependensi implisit).
- `shared_accounts`: akun lintas platform/eksekutor (jangan paralel). `windows`: jendela waktu bernama.
- Pemakaian nyata dicatat di `runs/resource_usage.jsonl` (`qa_resource.py use <fitur> otp:1@OWNER_1 --tc <ID>`); `build` mengurangi
  kuota hari 1 dengan pemakaian sejak reset terakhir. `qa_resource.py validate|budget [--plan]` untuk cek skema & sisa kuota.
  Log naratif (mis. `runs/akun-harian.md`) boleh tetap dipakai; ledger inilah yang dibaca skrip (D-039).

## 9. Validasi `check`

Error (exit 1): siklus `Depends on`; TC `Depends on` ke ID yang tidak ada; smoke bergantung pada TC non-smoke; TC dengan
`Integrasi` ≠ `—` dinyatakan di W0–W3 tanpa alasan pengecualian.
Peringatan: tidak ada smoke; smoke >10% suite; AC P1 tanpa TC `core`; satu tingkat prioritas >50% suite; konsumsi sumber daya per
hari melebihi kuota (TC digeser); `Window` tanpa slot.
