# Grounding navigasi UI (langkah 3 & 5)

Langkah dan precondition harus bisa diikuti tester manual maupun eksekutor otomatis. Nama menu, tombol, layar, endpoint, dan
tabel hanya boleh berasal dari sumber di bawah.

## 1. Tiga sumber dibaca bersamaan

| Sumber | Lokasi | Kegunaan |
| --- | --- | --- |
| Staging terbaru | `projects/<slug>/knowledge/web/live-analyzer/<app>/<ts terbaru>/` (atau `latest.*`) | menu, CTA, form, route yang aktif sekarang |
| Tangkapan manual / offline | `projects/<slug>/knowledge/web/<surface>/` | fitur di PRD yang belum dideploy |
| Dokumen | PRD/TRD di `00-source/` | alur, mockup, nama resmi modul |
| Mobile (TC `Platforms: android`) | `projects/<slug>/knowledge/mobile/<package>/ui-knowledge.md`, `knowledge/mobile/live-analyzer/<package>/<ts>/` | nama layar & elemen mobile (bukan menu web) |
| API / DB | `projects/<slug>/knowledge/api/`, `knowledge/db/` | nama operasi & tabel untuk `[API]`/`[DB]` |

Knowledge mobile belum ada → minta probe read-only (`mcp/mobile-probe/`) atau tandai `Blocked by: binding mobile`.

## 2. Konflik antar-sumber

Bila nama/hierarki menu, CTA, atau alur berbeda antar-sumber, jangan memilih sendiri. Masukkan ke jeda langkah 4:

```text
Konflik navigasi <modul>:
- Staging (<ts>): Pengaturan > Tagihan
- Tangkapan manual: Akun > Tagihan
- PRD §3.2: "menu Billing"
Mana yang dipakai sebagai acuan?
```

- Dijawab → pakai jawaban sebagai acuan.
- Ditunda → catat di `01-questions.md` (Q-DEV/Q-PM) dan TC terkait `Blocked by: Q-xx`.
- Diminta netral → `[Nama Modul - Role]` tanpa hierarki menu.

## 3. Penulisan langkah

- Format: `Buka menu <Menu> > <Submenu>.`, `Klik tombol "<CTA>".`, `Pada modal "<Judul>", isi <field> dengan {{data.x}} lalu klik "<Simpan>".`
- Navigasi lewat menu/layar, bukan URL, kecuali route terdokumentasi di knowledge.
- Modul tanpa data di ketiga sumber (mis. back-office internal): `Login sebagai {{role:internal_admin}}. Akses modul [Manajemen Kredit - Admin].`
- Endpoint/tabel tanpa dokumentasi → narasi `[Service/Contract] Layanan X memproses …`, bukan path karangan.
