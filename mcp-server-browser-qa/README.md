# Browser QA Guard MCP Server (`browser-qa-guard`)

> **Model Context Protocol (MCP) Server untuk Pengujian QA Browser yang Aman, Terisolasi, dan Deterministik.**
> Dibangun untuk menegakkan 6 Gerbang Validasi Kualitas (*6 Mandatory QA Gates*) dari skill `browser-qa-execution` langsung pada level eksekusi kode (bukan sekadar instruksi teks AI).

---

## 1. Ikhtisar & Tujuan

Saat menjalankan pengujian UI staging dengan AI, pendekatan berbasis prompt biasa memiliki risiko:
1. **Risiko Mutasi Destruktif**: AI bisa tidak sengaja mengklik tombol *Delete/Drop/Bayar* di database staging jika salah paham instruksi.
2. **Kebocoran Kredensial**: AI membaca file `.env` dan password plaintext masuk ke dalam prompt/log context chat.
3. **Tab & Domain Hijacking**: AI bisa saja beralih ke tab produksi atau tautan phishing eksternal.

`browser-qa-guard` hadir sebagai **middleware pengaman (Hard Guardrail)** antara AI Agent dan Google Chrome (via Playwright / Chrome DevTools Protocol port 9222).

---

## 2. Pemetaan 6 Mandatory QA Gates ke MCP Tools

| QA Gate | Tantangan di Prompt-Only | Solusi Deterministik MCP Tool |
| :--- | :--- | :--- |
| **Gate 2: Target URL & Tab Protection** | AI bisa salah navigasi ke tab produksi/aplikasi lain atau memakai sesi login lain. | `qa_check_browser_state` & `qa_init_browser`: `DomainGuard` allowlist; tab yang ada **tidak dipakai** — server bekerja di sesi terisolasi sendiri (browser context baru, kosong). |
| **Gate 3: Credential Verification & Zero Leak** | Password staging terbaca di prompt chat. | `qa_list_available_roles` & `qa_login_role`: Password diinjeksi langsung ke DOM form browser dari server lokal; **password tidak pernah dikirim ke LLM**. |
| **Gate 4: Pre-flight Action Permission** | AI bisa lupa konfirmasi izin mutasi sebelum create/edit/delete. | `qa_set_mutation_permission` & `qa_execute_action`: Jika `allow_mutation = false`, selector bertema destruktif otomatis diblokir di runtime dan menghasilkan status `PARTIAL TEST WITH REASON`. |
| **Gate 5: Transparent Status Flagging** | Penamaan status dan screenshot tidak konsisten. | `qa_assert_element` & `qa_capture_evidence`: Otomatis menyimpan screenshot ke `browser-execution/automate-result/run_<Feature>_<timestamp>/` dengan format standar. |
| **Gate 6: RBAC Session Isolation** | Login akun sebelumnya terbawa ke pengujian role berikutnya. | `qa_login_role` membuka **sesi terisolasi per akun** (cookie/storage terpisah); ganti role = ganti sesi. `qa_reset_session` membuang sesi aktif → sesi kosong baru. |

---

## 3. Daftar Tools yang Disediakan

1. `qa_check_browser_state`: Memeriksa port CDP 9222 dan mendaftar tab terbuka (informasi saja — tab yang ada tidak dipakai).
2. `qa_init_browser`: Membuka/menyambungkan Chrome dengan `--start-maximized` dan validasi URL domain.
3. `qa_list_available_roles`: Mendeteksi role dari `.env` dengan password 100% ter-masking.
4. `qa_set_mutation_permission`: Mengaktifkan/menonaktifkan Safe Mode mutasi data.
5. `qa_login_role`: Login otomatis tanpa kebocoran plaintext password.
6. `qa_execute_action`: Eksekusi aksi klik/ketik/pilih dengan interceptor mutasi otomatis.
7. `qa_assert_element`: Evaluasi status UI (visible, hidden, contains_text, url_contains).
8. `qa_capture_evidence`: Pengambilan screenshot evidence terstruktur per langkah.
9. `qa_reset_session`: Buang sesi aktif dan buka sesi terisolasi kosong (ganti role cukup `qa_login_role`).
10. `qa_close_browser`: Penutupan browser yang bersih setelah pengujian selesai.

---

## 4. Cara Konfigurasi (Jika Nanti Ingin Diterapkan)

Server MCP ini **belum diaktifkan secara default** agar tidak mengganggu alur kerja saat ini.

Jika nanti Anda ingin mengaktifkannya, cukup daftarkan server ini ke konfigurasi MCP AI Anda (misalnya di file `mcp_config.json`):

```json
{
  "mcpServers": {
    "browser-qa-guard": {
      "command": "node",
      "args": [
        "${workspaceFolder}/mcp-server-browser-qa/src/index.js"
      ],
      "env": {
        "NODE_ENV": "development"
      }
    }
  }
}
```

---

## 5. Menjalankan Uji Coba Mandiri (Standalone Test)

Untuk memverifikasi bahwa server MCP merespons dengan benar tanpa melibatkan AI:

```bash
cd mcp-server-browser-qa
node src/index.js
```
Server akan berjalan di stdio dan siap menerima payload JSON-RPC dari client MCP standar.

---

## Mutation Policy v3 (Gate 4) — safe | ask | full | full_external

Satu modul bersama: `mcp-server-browser-qa/src/policy.js` + persetujuan manusia `approval.js` (dipakai browser-qa-guard, mobile-qa-guard, runner). Konfigurasi di `.env` (lihat `.env.example` bagian MUTATION POLICY).

**Setiap run mulai `safe`.** Menaikkan mode lewat `qa_set_mutation_permission` memunculkan **dialog persetujuan di komputer user** (macOS `osascript`, Windows MessageBox, Linux `zenity`); AI tidak bisa menyetujui sendiri, dan tanpa dialog / timeout / batal = ditolak (`APPROVAL_REJECTED`). `QA_MUTATION_MAX` (legacy `QA_MUTATION_MODE`) hanya batas atas. Uji saluran dialog di Mac: `npm run qa:approval-test`.

| Mode | Yang dijalankan nyata |
|---|---|
| `safe` | Tidak ada mutasi — langkah mutasi → `PARTIAL TEST WITH REASON` |
| `ask` | Mutasi boleh, tetapi setiap aksi mutasi menunggu persetujuan user (setujui sekali / semua mutasi TC ini / termasuk data tanpa TAG / tolak / hentikan run) |
| `full` | create / update / delete / ubah status di staging |
| `full_external` | `full` + kirim / balas / broadcast, hanya bila penerima di layar cocok `QA_TEST_RECIPIENT_ALLOWLIST` |

Aturan keras di semua mode:
- **Finansial** (bayar, top up, checkout, potong kuota) diblokir kecuali `QA_FINANCIAL_SANDBOX=true`.
- **Update/delete hanya data ber-TAG**: `qa_set_mutation_permission` mengembalikan `dataTag` (mis. `QAAUTO-2611201530`); pakai `{{TAG}}` di value saat membuat data. Edit/hapus diizinkan bila elemen/baris/dialog memuat TAG atau ≤ `QA_TAG_CONTEXT_WINDOW` langkah setelah membuka data ber-TAG.
- **Logout** hanya bila `isMutation:true` / `mutationType:"session_end"`.
- **Browser**: domain hanya host dari `QA_STAGING_HOSTS` / `*_BASE_URL_STAGING` (target tidak lagi auto-allow); `QA_PROD_HOSTS_DENY` selalu ditolak; halaman berpindah ke luar staging → mode dipaksa `safe`. Klasifikasi memakai selector + teks elemen (bukan nilai `fill`); link `<a href>` = navigasi.
- **Mobile**: koordinat mentah (`xy`) tidak pernah untuk mutasi; koordinat ber-anchor `{relativeTo:{id|label}, side, offset?}` boleh di mode full dengan screenshot `_anchored_before/after.png` otomatis.
- Mode di-reset ke `safe` saat `qa_close_browser` / `qa_close_app`; ganti role (`qa_reset_session`) mempertahankan mode & TAG.

### Network guard & kunci plan (browser)
- **Network guard** (`network-guard.js`): PUT/PATCH/DELETE & GraphQL `mutation` di luar aksi yang lolos guard/disetujui dibatalkan (`QA_NETWORK_GUARD=enforce|observe|off`); POST umum dicatat (`QA_NETWORK_GUARD_POST=enforce` untuk membatalkan; `QA_READONLY_REQUEST_PATTERNS` untuk POST baca).
- **Kunci plan** (`plan-lock.js`): `scripts/qa_plan.py init|validate|summary` → user menyetujui `node scripts/qa_plan_approve.mjs <plan>` (dialog; sha256 + HMAC kunci lokal `.secrets/.approval_key`) → `qa_load_plan`. Setiap aksi wajib `tcId`+`stepId` sesuai plan; selain itu `PLAN_VIOLATION`. `qa_close_browser` menulis `plan_conformance.json`.
- **Evidence**: `run_meta.json`, `actions.jsonl`, `run_results.json` (`qa_record_result`), `network_signals.json`; laporan: `python3 scripts/qa_mcp_report.py <folder-run>` (run dengan pelanggaran = INVALID).

Audit & teardown: setiap mutasi dijalankan/diblokir dicatat di `mutation_ledger.jsonl` folder run; `qa_get_mutation_ledger` memberi ringkasan + daftar data yang dibuat. Plan runner mobile menjalankan `plan.teardown[]` di akhir (lewati dengan `--skip-teardown`).

Validasi DB setelah mutasi **opsional** (opt-in lewat skill `database-qa-validation`, butuh detail tabel/kondisi dari user) — tidak dipanggil otomatis.

Self-test tanpa device/Chrome: `npm run selftest`.
