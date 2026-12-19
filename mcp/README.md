# mcp/ — Server MCP & tool device

| Folder | Isi |
| --- | --- |
| `browser-qa/` | MCP `browser-qa-guard` (Chrome CDP + Playwright) + `runner/run_plan.mjs` (runner batch fase 2 web, memakai server ini sebagai backend guard). Juga rumah engine guard bersama: `policy.js`, `guards.js`, `plan-lock.js`, `approval.js`, `audit.js`, `network-guard.js` — dipakai runner CLI skill, `scripts/qa_plan_approve.mjs`, dan MCP mobile |
| `mobile-qa/` | MCP `mobile-qa-guard` (Appium UiAutomator2) + `runner/run_plan.mjs` (runner batch fase 2 mobile) |
| `database-qa/` | MCP PostgreSQL read-only (Go) |
| `mobile-probe/` | Probe device/app read-only + skrip instalasi Android SDK/Appium (`install_mac.sh`, `setup_check.sh`) |

Registrasi klien: `.mcp.json` (Claude Code), `.cursor/mcp.json`, `agents/mcp_config.json`, `agents/plugins/*/mcp_config.json`.
Konfigurasi MCP di luar repo (mis. Claude Desktop) yang menunjuk path lama `mcp-server-*` harus diperbarui ke `mcp/<nama>/`.
Setelah memindah folder: `npm install` di `mcp/browser-qa`, `mcp/mobile-qa`, `mcp/mobile-probe` bila `node_modules` belum ada.
