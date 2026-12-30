#!/usr/bin/env node

/**
 * Database QA Guard MCP Runner
 * Spawns the self-contained Go binary with automated .env resolution for DEV_primary and DEV_db-external-dev.
 */

import { spawn } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { createRequire } from 'module';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const binaryPath = path.resolve(__dirname, 'bin/postgres-mcp-go');
let args = process.argv.slice(2);

// Pondasi P8: kredensial DB diambil dari .secrets/<QA_ACTIVE_PROFILE>.env lewat qa-env (nilai proses tetap menang).
const ROOT = path.resolve(__dirname, '../..'); // mcp/database-qa -> root repo
let qaEnv = {};
try { qaEnv = createRequire(import.meta.url)('../../scripts/lib/qa-env.cjs').readQaEnv(ROOT); }
catch (e) { console.error(`[MCP Database QA Guard] ${e.message}`); }

// Server MCP terdaftar per SLOT (database-qa-1/2/3) agar .mcp.json tetap agnostik. Slot N = entri ke-N di
// project.yaml › databases profil aktif. Nama lama -target-db=primary/external tetap dipetakan (mcp_target, lalu slot 1/2).
function projectDatabases() {
  try {
    const qa = createRequire(import.meta.url)('../../scripts/lib/qa-env.cjs');
    const prof = qa.activeProfile(ROOT);
    if (!prof.alias) return [];
    const fs = createRequire(import.meta.url)('fs');
    const y = fs.readFileSync(path.join(prof.projectDir, 'project.yaml'), 'utf-8');
    const m = y.match(/^databases:[^\n]*\n((?:[ \t]+[^\n]*\n?)*)/m);
    if (!m) return [];
    const out = [];
    for (const line of m[1].split('\n')) {
      const e = line.match(/^\s{2}([\w-]+):\s*\{([^}]*)\}/);
      if (!e) continue;
      const kv = Object.fromEntries(e[2].split(',').map(s => s.split(':').map(x => x.trim())).filter(x => x.length === 2));
      out.push({ name: e[1], prefix: kv.prefix || '', mcp_target: kv.mcp_target || '' });
    }
    return out;
  } catch (e) { console.error(`[database-qa] project.yaml tidak terbaca: ${e.message}`); return []; }
}
const targetArg = args.find(a => a.startsWith('-target-db=') || a.startsWith('--target-db='));
const slotArg = args.find(a => a.startsWith('--slot='));
if (targetArg || slotArg) {
  const dbs = projectDatabases();
  const target = targetArg ? targetArg.split('=')[1] : '';
  const slot = slotArg ? Number(slotArg.split('=')[1]) : ({ primary: 1, external: 2 }[target] || 0);
  const pick = dbs.find(d => target && (d.mcp_target === target || d.name === target)) || (slot ? dbs[slot - 1] : null);
  args = args.filter(a => a !== targetArg && a !== slotArg);
  if (pick && pick.prefix) {
    args.push(`-target-db=${pick.prefix.replace(/^DB_/, '')}`);
    console.error(`[database-qa] ${slot ? 'slot ' + slot : target} -> db:${pick.name} (${pick.prefix}_*)`);
  } else if (dbs.length) {
    console.error(`[database-qa] ${slot ? 'slot ' + slot : target} tidak ada di project.yaml › databases (${dbs.length} database) — server ini tidak dipakai untuk profil aktif.`);
    process.exit(0);
  } else if (target) {
    args.push(`-target-db=${target}`); // tanpa project.yaml: perilaku lama
  }
}

const child = spawn(binaryPath, args, {
  stdio: 'inherit',
  env: { ...qaEnv, ...process.env }
});

child.on('error', (err) => {
  console.error(`[MCP Database QA Guard Error]: ${err.message}`);
  process.exit(1);
});

child.on('exit', (code) => {
  process.exit(code || 0);
});
