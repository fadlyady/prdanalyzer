# Template `qatest-v1`

Template Excel test case dari user (2026-12-16), 15 kolom. Baris 2–5 berisi contoh dan domain nilai, lalu dibuang saat ekspor.

| Kolom | Isi | Sumber |
| --- | --- | --- |
| project_id, suite_id, unique_id | kode project, segmen modul, ID TC | K1 (disesuaikan manual saat upload bila perlu) |
| title, description | judul & tujuan TC | field `Description` (kosong = judul) |
| preconditions, steps_desc, expected_desc | daftar bernomor | Precondition, Steps, Expected |
| priority | Critical · High · Normal · Low | P1–P4 |
| type | Functional · Edge Case · Happy Path · Critical Path | kelas eksekusi (K3) |
| status | ready · draft · deprecated | status desain TC |
| tags | JSON array | Tags + kelas eksekusi + wave |
| steps, automation_spec | dikosongkan | K4, K7 |
| is_automated | TRUE/FALSE | TRUE hanya bila otomasi terverifikasi |
| (kanan, di luar template) Prioritas Eksekusi · Urutan Eksekusi · Hari Eksekusi | wave rencana (`W0 - Smoke` … `W5 - Eksploratif`), nomor urut, hari jadwal | baris `Eksekusi` dari `qa_exec_plan.py build` (D-052); header ber-autofilter |
| (kanan) Status Hasil Uji | hasil uji terbaru | `qa_tc_status.py` (D-038) |

Mengganti template: taruh file baru di folder template baru (mis. `qatest-v2/`) → `python3 scripts/tc_template.py inspect <file>` →
salin usulan ke `template.map.yaml`, lengkapi kolom `from: ai` → ubah `registry.yaml › default` → `tc_template.py check`.
