#!/usr/bin/env node
/** Cek saluran persetujuan di komputer ini: menampilkan dialog uji (tidak mengubah apa pun). */
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { ApprovalBroker } from '../mcp-server-browser-qa/src/approval.js';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const env = createRequire(import.meta.url)('./lib/qa-env.cjs').readQaEnv(ROOT);
const b = new ApprovalBroker(env);
console.log('Saluran:', JSON.stringify(b.status()));
const r = await b.request({ kind: 'test', title: 'Uji dialog persetujuan QA', lines: ['Ini hanya uji saluran persetujuan. Tidak ada aksi yang dijalankan.', 'Pilih "Setujui sekali" untuk memastikan dialog berfungsi.'], options: ['approve', 'reject'] });
console.log(`Hasil: ${r.decision} via ${r.channel}${r.reason ? ` (${r.reason})` : ''}`);
process.exit(r.approved ? 0 : 2);
