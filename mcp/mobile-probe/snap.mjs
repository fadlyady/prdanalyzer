#!/usr/bin/env node
/**
 * snap.mjs — tangkap layar yang SEDANG terbuka di HP (page source XML + screenshot), tanpa aksi apa pun.
 * Read-only murni: tidak klik, tidak mengetik, tidak me-launch ulang app (autoLaunch=false, noReset=true).
 * Dipakai untuk grounding layar yang tidak dijangkau eksplorasi otomatis probe.mjs.
 *
 *   export QA_ACTIVE_PROFILE=<ALIAS>
 *   node snap.mjs                 # interaktif: navigasi manual di HP, ketik nama layar, Enter = tangkap
 *   node snap.mjs --name my_balance   # sekali tangkap lalu selesai
 *
 * Hasil: projects/<slug>/knowledge/mobile/probe-results/snap_<YYYYMMDD_HHMMSS>/NN_<nama>.xml|.png + index.md
 * Masking: teks field password, serta nilai USER_/PASS_/PIN_ dari .secrets, diganti *** sebelum disimpan.
 */
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { remote } from 'webdriverio';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : d; };
const ROOT = path.resolve(__dirname, '..', '..');
const QA_ENV = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const ENV = QA_ENV.readQaEnv(ROOT);
const PKG = opt('package', ENV.MOBILE_APP_PACKAGE_STAGING || '');
const APPIUM = new URL(opt('appium', ENV.APPIUM_URL || 'http://127.0.0.1:4723'));
const UDID = opt('udid', ENV.ANDROID_DEVICE_SERIAL || null);
const ONE = opt('name', null);
if (!PKG) { console.error('MOBILE_APP_PACKAGE_STAGING belum diisi di .secrets/<QA_ACTIVE_PROFILE>.env'); process.exit(1); }
if (!/\.stag(ing)?$/.test(PKG)) { console.error(`Package ${PKG} bukan build staging — ditolak.`); process.exit(1); }

const ts = new Date().toLocaleString('sv-SE', { timeZone: 'Asia/Jakarta' }).replace(/[-:]/g, '').replace(' ', '_').slice(0, 15);
const OUT = path.join(QA_ENV.projectPath(ROOT, 'knowledge') || path.join(ROOT, 'knowledge'), 'mobile', 'probe-results', `snap_${ts}`);
const secrets = Object.entries(ENV).filter(([k, v]) => /^(USER|PASS|PIN)_/.test(k) && v && v.length >= 4).map(([, v]) => v);
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

function maskXml(xml) {
  xml = xml.replace(/(<[^>]*password="true"[^>]*?\btext=")([^"]*)(")/g, '$1***$3');
  for (const s of secrets) xml = xml.split(s).join('***');
  return xml;
}
function labels(xml) {
  const out = [];
  for (const m of xml.matchAll(/<[\w.]+\s([^>]*?)\/?>/g)) {
    const a = Object.fromEntries([...m[1].matchAll(/([\w-]+)="([^"]*)"/g)].map(x => [x[1], x[2]]));
    const l = (a['content-desc'] || a.text || a.hint || '').trim();
    if (l && !out.includes(l)) out.push(l.length > 80 ? l.slice(0, 77) + '...' : l);
  }
  return out;
}
async function appiumUp() { try { return (await fetch(new URL('/status', APPIUM))).ok; } catch { return false; } }
async function ensureAppium() {
  if (await appiumUp()) return null;
  const p = spawn('appium', ['--address', APPIUM.hostname, '--port', APPIUM.port || '4723', '--log-level', 'error'], { stdio: 'ignore' });
  for (let i = 0; i < 30; i++) { await sleep(1000); if (await appiumUp()) return p; }
  p.kill(); console.error('Appium gagal start dalam 30 detik.'); process.exit(1);
}

let driver, appiumProc, n = 0; const index = [];
async function capture(name) {
  const safe = String(name).trim().replace(/[^\w-]+/g, '_').slice(0, 60) || 'layar';
  const fg = await driver.getCurrentPackage().catch(() => '?');
  const act = await driver.getCurrentActivity().catch(() => '?');
  const xml = maskXml(await driver.getPageSource());
  n += 1; const base = `${String(n).padStart(2, '0')}_${safe}`;
  fs.mkdirSync(OUT, { recursive: true });
  fs.writeFileSync(path.join(OUT, `${base}.xml`), xml);
  fs.writeFileSync(path.join(OUT, `${base}.png`), Buffer.from(await driver.takeScreenshot(), 'base64'));
  const lab = labels(xml);
  index.push({ file: base, foreground: fg, activity: act, labels: lab.slice(0, 40) });
  console.log(`  ✓ ${base}  (foreground: ${fg}${fg !== PKG ? '  ⚠ bukan app staging' : ''}, ${lab.length} label)`);
}
function writeIndex() {
  if (!index.length) return;
  const md = [`# Snap layar manual — ${PKG} — ${ts}`, '', '_Read-only: tidak ada klik/ketik. Field password & nilai .secrets di-mask._', ''];
  for (const s of index) md.push(`## ${s.file}`, `- foreground: \`${s.foreground}\`, activity: \`${s.activity}\``, `- label: ${s.labels.join(' · ')}`, '');
  fs.writeFileSync(path.join(OUT, 'index.md'), md.join('\n'));
  fs.writeFileSync(path.join(OUT, 'index.json'), JSON.stringify({ package: PKG, ts, screens: index }, null, 2));
}

try {
  appiumProc = await ensureAppium();
  driver = await remote({
    hostname: APPIUM.hostname, port: Number(APPIUM.port || 4723), path: '/', logLevel: 'error',
    capabilities: {
      platformName: 'Android', 'appium:automationName': 'UiAutomator2', 'appium:udid': UDID,
      'appium:appPackage': PKG, 'appium:autoLaunch': false, 'appium:noReset': true, 'appium:dontStopAppOnReset': true,
      'appium:newCommandTimeout': 600, 'appium:uiautomator2ServerInstallTimeout': 120000, 'appium:adbExecTimeout': 60000,
    },
  });
  if (ONE) await capture(ONE);
  else {
    console.log('\nSesi siap. Buka layar yang ingin ditangkap di HP, lalu ketik nama layar + Enter. Enter kosong = selesai.\n');
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    const ask = (q) => new Promise(r => rl.question(q, r));
    for (;;) { const name = await ask('Nama layar: '); if (!name.trim()) break; await capture(name); }
    rl.close();
  }
} catch (e) { console.error(`[snap] ERROR: ${String(e.message || e).split('\n')[0]}`); process.exitCode = 1; }
finally {
  try { if (driver) await driver.deleteSession(); } catch { /* ignore */ }
  if (appiumProc) appiumProc.kill();
  writeIndex(); if (index.length) console.log(`\nHasil: ${path.relative(ROOT, OUT)}`);
}
