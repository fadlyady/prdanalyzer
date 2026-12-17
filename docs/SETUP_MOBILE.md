# Setup Eksekusi Mobile (Android)

Langkah sekali-jalan untuk menyiapkan Mac, HP, dan project sebelum memakai skill `mobile-qa-execution`.
Alur pengujian per fitur (plan, persetujuan, run, review) ada di `docs/PANDUAN_PENGGUNAAN_QA_SKILLS.md`.

## TAHAP 1 — Setup Mac (sekali per laptop, ±10–15 menit)

**Langkah 1.1 — Ambil versi terbaru repositori**

```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer
git pull
```

**Langkah 1.2 — Jalankan installer otomatis**

```bash
cd mcp/mobile-probe
bash install_mac.sh
```
Installer akan memasang Android command-line tools, `adb`, build-tools, Appium + driver `uiautomator2`, serta dependency MCP mobile. Aman dijalankan berulang. Homebrew mungkin meminta password Mac.

> Jika muncul `npm error code EACCES` saat memasang Appium: jalankan ulang `bash install_mac.sh`. Script otomatis memindahkan lokasi instalasi global npm ke `~/.npm-global` (tanpa `sudo`). **Jangan** memakai `sudo npm install -g appium`.

**Langkah 1.3 — Buka terminal BARU**

Tutup terminal lalu buka lagi (atau jalankan `source ~/.zshrc`) agar `ANDROID_HOME`, `JAVA_HOME`, dan PATH aktif.

**Langkah 1.4 — Cek kesiapan**

```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer/mcp/mobile-probe
bash setup_check.sh
```
Hasil yang diharapkan: tidak ada baris `[FAIL]`. Baris `[WARN]` boleh. Di bagian bawah muncul `Ringkasan: ... 0 FAIL`. Setiap baris `[FAIL]` selalu disertai perintah perbaikannya.

---

## TAHAP 2 — Setup HP Android (sekali per HP, ±5 menit)

> Gunakan **HP khusus QA**. Data aplikasi staging di HP bisa di-reset saat pengujian berganti role.

**Langkah 2.1 — Aktifkan Developer options**

Settings → About phone → Software information → ketuk **Build number** 7 kali sampai muncul "Developer mode has been enabled".

**Langkah 2.2 — Atur Developer options**

- **USB debugging**: ON
- **Stay awake**: ON (layar tidak mati saat dicas)

**Langkah 2.3 — Pengaturan khusus merek**

| Merek | Pengaturan tambahan |
| :--- | :--- |
| Samsung | Settings → Security and privacy → **Auto Blocker: OFF** (jika ON, install & perintah lewat kabel diblokir) |
| Xiaomi / Redmi / POCO | Developer options → **USB debugging (Security settings): ON** dan **Install via USB: ON** |
| Oppo / Realme / Vivo | Developer options → **Disable permission monitoring** (jika ada) dan **Install via USB: ON** |

**Langkah 2.4 — Colok HP ke Mac**

Gunakan kabel data (bukan kabel charge saja). Di HP akan muncul dialog **Allow USB debugging?** → centang **Always allow from this computer** → tap **Allow**.

**Langkah 2.5 — Pastikan HP terdeteksi**

```bash
adb devices -l
```

| Output | Arti | Tindakan |
| :--- | :--- | :--- |
| `R58X...  device  model:SM_A266B ...` | ✅ Siap | Catat serial (kolom pertama) untuk dipakai sebagai `--udid` |
| `... unauthorized` | Mac belum diizinkan | Buka kunci HP, tap Allow. Jika dialog tidak muncul: `adb kill-server && adb devices` |
| `... offline` | Koneksi macet | `adb kill-server && adb start-server`, cabut-colok kabel |
| Daftar kosong | HP tidak terdeteksi | Cek kabel data, port lain, mode USB "File transfer", USB debugging ON |
| `127.0.0.1:xxxx offline` | Emulator/perangkat virtual lama | Abaikan atau lepas: `adb disconnect 127.0.0.1:xxxx` |

---
## TAHAP 3 — Konfigurasi Project (sekali per project/aplikasi)

**Langkah 3.1 — Taruh APK staging**

Salin file APK staging ke `projects/<slug>/builds/` (contoh: `app-staging_<build>.apk`). Sebaiknya hanya 1 APK di folder ini; jika lebih dari 1, AI akan bertanya APK mana yang dipakai.

**Langkah 3.2 — Siapkan profil & rahasia aplikasi** (tidak ikut ter-commit)

1. `cp -R projects/_template projects/<slug>` lalu lengkapi `projects/<slug>/project.yaml`.
2. `cp projects/_template/secrets.env.example .secrets/<ALIAS>.env` lalu isi nilai asli (contoh di bawah).
3. Set `QA_ACTIVE_PROFILE=<ALIAS>` di `.env` root, lalu cek dengan `python3 scripts/qa_feature.py where`.
4. Tambahkan istilah identitas aplikasi ke `.secrets/denylist.txt` agar penjaga commit menolaknya.

Isi `.secrets/<ALIAS>.env`:

```bash
# Aplikasi staging yang boleh diuji (Build Guard)
MOBILE_APP_PACKAGE_STAGING=com.example.app.staging

# Kredensial per role: USER_<ROLE>_<n> & PASS_<ROLE>_<n>
USER_OWNER_1=email-owner@contoh.com
PASS_OWNER_1=********
USER_CS_1=email-agent@contoh.com
PASS_CS_1=********

# Opsional
# ANDROID_DEVICE_SERIAL=R58X...          (serial HP default)
# MOBILE_QUIET_NOTIFICATIONS=false       (jangan matikan pop-up notifikasi selama tes)
# APPIUM_URL=http://127.0.0.1:4723       (HANYA jika memakai Appium eksternal; kosongkan = dikelola otomatis)
```

**Langkah 3.3 — Pasang dependency MCP mobile** (sudah dilakukan installer; ulangi bila ada update)

```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer/mcp/mobile-qa
npm install
```

**Langkah 3.4 — Aktifkan MCP di IDE**

MCP `mobile-qa-guard` sudah terdaftar di `agents/mcp_config.json` (Antigravity) dan `.cursor/mcp.json` (Cursor). Cukup **restart IDE** agar tool `qa_*` mobile muncul.

---

## TAHAP 4 — Validasi Instalasi (sekali, dan setiap ada update skill)

**Langkah 4.1 — Self-test tanpa HP** (±30 detik)

```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer/mcp/mobile-qa
npm run qa:selftest
```
Harus berakhir dengan `19 PASS, 0 FAIL`.

**Langkah 4.2 — Smoke test di HP** (±2 menit, read-only, tidak mengubah data)

Pastikan HP **tidak terkunci** dan layar menyala, lalu:
```bash
node test/device_smoke.mjs --udid <SERIAL_HP>
```
Harus berakhir dengan **`SMOKE PASSED`**. Jika `SMOKE FAILED`, daftar langkah yang gagal tercetak di bawahnya — lihat tabel Troubleshooting (bagian E di akhir Skill 8).

> Smoke test memakai sesi login yang sedang aktif di app. Jika app belum login, smoke akan login otomatis memakai `OWNER_1` (ubah dengan `--role owner --suffix <n>`).

---

## TAHAP 5 — Probe Peta UI Aplikasi (setiap build dengan perubahan UI besar)

Probe membuka app, melewati layar izin, login, lalu menjelajahi menu secara **read-only** untuk mencatat ID elemen dan struktur menu. Hasilnya dipakai AI sebagai "peta" saat menerjemahkan test case.

```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer/mcp/mobile-probe
node probe.mjs --udid <SERIAL_HP> --login
```

| Opsi | Kapan dipakai |
| :--- | :--- |
| `--install` | App staging belum terpasang / APK di folder lebih baru |
| `--use-installed` | Versi di HP lebih baru dari APK di folder (probe tidak pernah downgrade) |
| `--fresh` | Mulai dari kondisi bersih (data app staging di-reset) |
| `--open-item 0` | Ikut memetakan layar item teratas di daftar home (efek tergantung app, mis. item jadi terbaca) |

Hasil: `projects/<slug>/knowledge/mobile/probe-results/probe_<waktu>/probe_report.md` dan salinan peta di `projects/<slug>/knowledge/mobile/live-analyzer/<package>/<waktu>/` (`app_structure.md`, `locator_map.json`).

---

## TAHAP 5b — UI Knowledge per Aplikasi (otomatis bertambah)

Setiap aplikasi punya folder knowledge sendiri berdasarkan **package name**, sehingga selector satu app tidak pernah terpakai untuk app lain:

```
`projects/<slug>/knowledge/mobile/
├── <package-staging>/            ← app profil aktif (staging)
│   ├── ui-knowledge.md            ← dibaca QA & AI (layar, ID elemen, cara mencapai, jebakan, known issue)
│   ├── ui-knowledge.json          ← data mesin (jangan diedit manual)
│   └── seed.json                  ← kurasi manual (judul layar, jebakan baru, known issue)
├── <package app lain>/            ← dibuat otomatis saat app lain diuji
(komponen OS yang dipanggil app — picker Files, Kamera — ada di runner-skill/mobile-execution/system-knowledge/)
    └── com.google.android.documentsui/
```

**Langkah 5b.1 — Tidak perlu dijalankan manual.** Plan runner dan probe otomatis memperbarui knowledge setelah selesai. Hanya data dari package yang sedang diuji yang masuk; layar picker/kamera OS masuk ke `runner-skill/mobile-execution/system-knowledge/`.

**Langkah 5b.2 — Membaca knowledge.** Buka `ui-knowledge.md` app terkait sebelum menulis test case atau meminta AI menjalankan pengujian. Perhatikan bagian **Jebakan yang Diketahui** dan **Known Issues**.

**Langkah 5b.3 — Menambah pengetahuan manual (opsional).** Tambahkan jebakan/known issue/judul layar di `seed.json`, lalu jalankan:
```bash
cd ~/Documents/PRD-ANALYZER/prdanalyzer
python3 agents/skills/mobile-qa-execution/scripts/update_ui_knowledge.py \
  --seed `projects/<slug>/knowledge/mobile/<package>/seed.json
```

**Langkah 5b.4 — Membangun ulang knowledge dari semua run & probe** (bila file rusak/terhapus):
```bash
python3 agents/skills/mobile-qa-execution/scripts/update_ui_knowledge.py --rebuild
```

> Elemen tidak pernah dihapus otomatis. Elemen yang tidak terlihat 2 run berturut-turut ditandai `stale` → artinya UI kemungkinan berubah dan perlu dicek ulang.

---
