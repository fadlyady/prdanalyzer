# Charter eksploratif mobile (opsional — hanya bila dipilih di plan & disetujui)

Charter yang tidak dijalankan ditulis "TIDAK DIJALANKAN" di laporan. Format hasil sama dengan web
(`agents/skills/browser-qa-execution/references/charters-web.md`).

| # | Charter | Eksekusi | Verifikasi |
|---|---|---|---|
| 1 | ⚡ Impatient User | `double_tap` pada CTA utama layar fitur (non-mutasi di Safe Mode; mutasi hanya bila diizinkan) | Tidak ada aksi ganda / layar ganda / crash |
| 2 | 🔄 Background & Kill-Relaunch | `qa_device_control background 5` lalu `kill_relaunch` | State aman, sesi tetap, tidak ada crash / layar putih |
| 3 | 📱 Rotasi, Font & Dark Mode | `rotate_landscape` → `rotate_portrait`; `font_scale 1.3`; `dark_mode_on` | Tidak ada teks terpotong/overflow, kontras terbaca; lalu `restore` |
| 4 | 📴 Offline Resilience | `network_off` saat di layar fitur → aksi baca/refresh → `network_on` | Pesan offline jelas, data cache tampil, pulih setelah online |
| 5 | 🔙 Interruption & Back | `back` berulang dari sub-layar; buka/tutup drawer/bottom sheet | Kembali ke layar sebelumnya (bukan keluar app), sheet tertutup tanpa submit |

Setiap charter: `qa_capture_evidence` + verdict (PASS / FAIL / OBSERVATION). Selalu akhiri dengan `qa_device_control restore`.
