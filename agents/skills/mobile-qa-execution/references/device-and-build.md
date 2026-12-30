# Perangkat, build, dan tool MCP `mobile-qa-guard`

Fase 1 Android (HP fisik USB), fase 2 iOS (TC khusus iOS → `SKIP WITH REASON` di fase 1). Aplikasi mobile bukan web: tidak ada
URL/tab; navigasi = tap elemen, back, home anchor. Deep link hanya bila route sudah dikonfirmasi dev dan tertulis di TC.

## Pre-flight (dijalankan user di Mac)

1. `npm run qa:env -- --need android` → device & Appium. Belum ada adb/Appium → `bash mcp/mobile-probe/install_mac.sh` lalu
   `bash mcp/mobile-probe/setup_check.sh`.
2. Device `unauthorized` → buka kunci HP, setujui *Allow USB debugging*. Samsung: Auto Blocker OFF. Xiaomi: *USB debugging
   (Security settings)* ON.
3. HP tidak terkunci & layar menyala. MCP mematikan notifikasi melayang + DND selama sesi (dipulihkan saat `qa_close_app`;
   `MOBILE_QUIET_NOTIFICATIONS=false` untuk mematikan). `READY_WITH_WARNING` (UI tree kosong) → minta user membuka kunci/menutup
   overlay; jangan menjalankan TC (hasilnya FAILED palsu).
4. Knowledge `projects/<slug>/knowledge/mobile/live-analyzer/<package>/` belum ada atau build berubah besar → sarankan probe
   `node mcp/mobile-probe/probe.mjs --udid <serial> [--login]`.

## Gerbang device & build (otomatis di `qa_init_app`)

- 0 device → berhenti + panduan USB debugging; >1 device → `NEEDS_DECISION` (tanya user, panggil ulang dengan `udid`).
- Build Guard: hanya package di allowlist dan berakhiran `.stag/.staging/.dev/.qa`; varian production boleh terpasang tetapi tidak
  pernah diuji. Belum terpasang → tanya install; APK lebih baru → tanya upgrade/pakai terpasang; HP lebih baru → tidak pernah
  downgrade. >1 APK di `projects/<slug>/builds/` → tanya APK mana. `requireNewerThan` di plan menolak build yang belum berisi fix.
- Data app dibersihkan **sekali di awal run** (seperti baru install; APK & data server tetap), izin di-grant, Appium, launch.
- App keluar ke launcher/app lain → dicatat sebagai guard event dan kembali; bila terjadi pada langkah yang diuji → investigasi defect.
- Picker sistem (Photo Picker, Files/DocumentsUI, Kamera, chooser) adalah bagian sah alur; package tambahan lewat
  `MOBILE_EXTERNAL_ALLOWLIST` di `.secrets`.

## Tool MCP

| Tool | Fungsi |
| --- | --- |
| `qa_check_device_state` | adb, Appium, APK, versi terpasang, varian production |
| `qa_init_app` | Build Guard + install + bersihkan data sekali + izin + launch + folder run; bisa `NEEDS_DECISION` |
| `qa_list_available_roles` / `qa_login_role` | role tersamar; onboarding/izin pelacakan dilewati; password diketik server |
| `qa_set_mutation_permission` | baca policy; mode non-safe hanya dari plan yang disetujui (`PLAN_REQUIRED`) |
| `qa_load_plan` / `qa_plan_status` | kunci plan; aksi/aksi device di luar plan = `PLAN_VIOLATION` |
| `qa_inspect_screen` | elemen (`ref`, `id`, `label`, `position`), teks, toast, Testability Score |
| `qa_execute_action` | tap, long_press, double_tap, type, clear, scroll, swipe, back, hide_keyboard, wait → `tier` & `confidence` |
| `qa_assert_element` | visible, not_visible, contains_text, screen_title, enabled, disabled, count_at_least, toast_contains, seen_text, not_seen_text |
| `qa_capture_evidence` / `qa_screen_recording` | screenshot `<TC>_<step>_<status>.png` (logcat otomatis saat FAILED), rekaman mp4 |
| `qa_device_control` | rotate, background, kill_relaunch, network_off/on, font_scale, dark_mode, revoke/grant_permission, permission_dialog, camera_video, save_latest_video, activate_app, restore |
| `qa_navigate_home` | kembali ke home anchor (back → relaunch) |
| `qa_reset_session` | `pm clear` + izin + relaunch — hanya sebelum login (setelahnya `ONE_ROLE_PER_RUN`) |
| `qa_push_support_file` | kirim file uji (`test-data/files/` fitur, lalu `runner-skill/testcase-support/fixtures/`) ke `/sdcard/Download/` |
| `qa_get_mutation_ledger` | mutasi dijalankan/diblokir, data dibuat, petunjuk teardown |
| `qa_close_app` | stop rekaman, pulihkan setting device, tutup app & sesi (wajib, juga saat run dihentikan) |

MCP belum aktif di klien → minta user mendaftarkannya (`mcp/mobile-qa/README.md`) dan `npm install` di folder itu. Jangan
mengotomasi device dengan cara lain.
