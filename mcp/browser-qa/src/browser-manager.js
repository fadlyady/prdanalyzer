/**
 * Browser Lifecycle & Automation Manager
 * Interfaces with Google Chrome via Chrome DevTools Protocol (CDP port 9222)
 * using Playwright, handling cross-platform discovery, tab protection, and evidence capture.
 */

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import os from 'os';
import { spawn } from 'child_process';
import { createRequire } from 'module';

export class BrowserManager {
  constructor(options = {}) {
    this.cdpPort = options.cdpPort || 9222;
    this.cdpUrl = `http://localhost:${this.cdpPort}`;
    this.browser = null;
    this.context = null;
    this.activePage = null;
    this.evidenceDir = null;
    this.chromeProcess = null;
    // Sesi terisolasi milik server ini: key -> { ctx, page, account, loggedIn }. Tab/sesi lain di Chrome tidak dipakai.
    this.sessions = new Map();
    this.currentSessionKey = null;
    this.onNewContext = null; // hook (mis. pasang network guard) untuk setiap context baru
  }

  /** Sesi browser terisolasi (cookie/storage/cache terpisah, selalu kosong saat dibuat). Dipakai ulang bila key sama. */
  async openSession(key, { fresh = false } = {}) {
    if (!this.browser) this.browser = await chromium.connectOverCDP(this.cdpUrl);
    let s = this.sessions.get(key);
    if (s && (fresh || s.page.isClosed())) { await s.ctx.close().catch(() => {}); this.sessions.delete(key); s = null; }
    if (!s) {
      const ctx = await this.browser.newContext({ viewport: null });
      const page = await ctx.newPage();
      s = { ctx, page, account: null, loggedIn: false, created: Date.now() };
      this.sessions.set(key, s);
      if (this.onNewContext) await this.onNewContext(ctx);
    }
    this.currentSessionKey = key; this.context = s.ctx; this.activePage = s.page;
    return { key, reused: Boolean(s.loggedIn), session: s };
  }

  get currentSession() { return this.currentSessionKey ? this.sessions.get(this.currentSessionKey) : null; }

  async isCdpAlive() {
    try {
      const res = await fetch(`${this.cdpUrl}/json/version`, { signal: AbortSignal.timeout(1500) });
      return res.ok;
    } catch {
      return false;
    }
  }

  async getOpenTabs() {
    try {
      const res = await fetch(`${this.cdpUrl}/json/list`, { signal: AbortSignal.timeout(2000) });
      if (!res.ok) return [];
      const tabs = await res.json();
      return tabs
        .filter(t => t.type === 'page' && !t.url.startsWith('chrome-extension://'))
        .map(t => ({
          id: t.id,
          title: t.title || 'Untitled',
          url: t.url,
          webSocketDebuggerUrl: t.webSocketDebuggerUrl
        }));
    } catch {
      return [];
    }
  }

  findChromeExecutable() {
    // Override untuk CI/E2E (mis. Chromium Playwright): QA_CHROME_PATH (variabel proses, bukan .secrets)
    if (process.env.QA_CHROME_PATH && fs.existsSync(process.env.QA_CHROME_PATH)) return process.env.QA_CHROME_PATH;
    if (process.platform === 'darwin') {
      const macPaths = [
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        '/Applications/Chromium.app/Contents/MacOS/Chromium',
        path.join(process.env.HOME || '', 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
      ];
      for (const p of macPaths) {
        if (fs.existsSync(p)) return p;
      }
      return 'google-chrome';
    } else if (process.platform === 'win32') {
      const winPaths = [
        path.join(process.env['PROGRAMFILES'] || 'C:\\Program Files', 'Google\\Chrome\\Application\\chrome.exe'),
        path.join(process.env['PROGRAMFILES(X86)'] || 'C:\\Program Files (x86)', 'Google\\Chrome\\Application\\chrome.exe'),
        path.join(process.env['LOCALAPPDATA'] || '', 'Google\\Chrome\\Application\\chrome.exe'),
        path.join(process.env['PROGRAMW6432'] || 'C:\\Program Files', 'Google\\Chrome\\Application\\chrome.exe')
      ];
      for (const p of winPaths) {
        if (fs.existsSync(p)) return p;
      }
      return 'chrome.exe';
    } else {
      const linuxPaths = [
        '/usr/bin/google-chrome-stable',
        '/usr/bin/google-chrome',
        '/usr/bin/chromium-browser',
        '/usr/bin/chromium',
        '/snap/bin/chromium'
      ];
      for (const p of linuxPaths) {
        if (fs.existsSync(p)) return p;
      }
      return 'google-chrome';
    }
  }

  async launchChrome(targetUrl = 'about:blank') {
    const isAlive = await this.isCdpAlive();
    if (isAlive) {
      return { launched: false, message: `Chrome CDP sudah aktif pada port ${this.cdpPort}` };
    }

    const chromePath = this.findChromeExecutable();
    const tempProfileDir = path.join(os.homedir() || os.tmpdir(), '.chrome-qa-mcp-profile');
    if (!fs.existsSync(tempProfileDir)) {
      fs.mkdirSync(tempProfileDir, { recursive: true });
    }

    const args = [
      `--remote-debugging-port=${this.cdpPort}`,
      '--start-maximized',
      `--user-data-dir=${tempProfileDir}`,
      '--no-first-run',
      '--no-default-browser-check',
      ...String(process.env.QA_CHROME_EXTRA_ARGS || '').split(' ').filter(Boolean), // mis. "--headless=new --no-sandbox" untuk CI
      'about:blank' // target dibuka di sesi terisolasi, bukan di profil persisten
    ];

    this.chromeProcess = spawn(chromePath, args, {
      detached: true,
      stdio: 'ignore'
    });
    this.chromeProcess.unref();
    this.launchedByUs = true;

    // Poll until CDP is available (up to 10 seconds)
    for (let i = 0; i < 20; i++) {
      await new Promise(r => setTimeout(r, 500));
      if (await this.isCdpAlive()) {
        return { launched: true, message: `Chrome berhasil diluncurkan pada port ${this.cdpPort}` };
      }
    }

    throw new Error(`Gagal mendeteksi Chrome CDP pada port ${this.cdpPort} setelah 10 detik peluncuran.`);
  }

  async connect(targetUrl = null, tabId = null) {
    // Tab yang sudah ada (bisa milik aplikasi/run lain, dengan sesi login lain) TIDAK dipakai: selalu sesi terisolasi baru.
    if (!this.browser) this.browser = await chromium.connectOverCDP(this.cdpUrl);
    await this.openSession('_init', { fresh: true });
    if (targetUrl) await this.activePage.goto(targetUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
    return {
      connected: true,
      currentUrl: this.activePage.url(),
      title: await this.activePage.title().catch(() => ''),
      tabIdIgnored: Boolean(tabId),
    };
  }

  async cleanExtraTabs() {
    // Hanya tab di sesi milik server ini (tab user/run lain tidak disentuh)
    for (const s of this.sessions.values()) {
      for (const p of s.ctx.pages()) if (p !== s.page && !p.isClosed()) await p.close().catch(() => {});
    }
  }

  async resetSession() {
    // Buang sesi aktif sepenuhnya (context ditutup) lalu buka sesi kosong baru dengan key yang sama.
    if (!this.currentSessionKey) return { success: false, error: 'Belum ada sesi aktif.' };
    const key = this.currentSessionKey; const url = this.activePage && !this.activePage.isClosed() ? this.activePage.url() : null;
    await this.openSession(key, { fresh: true });
    if (url && /^https?:/.test(url)) await this.activePage.goto(new URL(url).origin, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(() => {});
    return { success: true, message: 'Sesi lama ditutup; sesi terisolasi baru (kosong) dibuka.', sessionKey: key };
  }

  setEvidenceDirectory(runFeatureName, projectRoot) {
    // Satu folder run per fitur selama sesi (sebelumnya setiap capture membuat folder baru per detik).
    // Folder awal 'browser' (dibuat ledger sebelum featureName diketahui) diadopsi oleh fitur pertama.
    if (this.evidenceDir && fs.existsSync(this.evidenceDir) && (this.evidenceFeature === runFeatureName || this.evidenceFeature === 'browser' || runFeatureName === 'browser')) {
      if (this.evidenceFeature === 'browser' && runFeatureName && runFeatureName !== 'browser') this.evidenceFeature = runFeatureName;
      return this.evidenceDir;
    }
    this.evidenceFeature = runFeatureName || 'test';
    const timestamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '_').split('.')[0];
    const QA = createRequire(import.meta.url)(path.join(projectRoot, 'scripts', 'lib', 'qa-env.cjs'));
    const loc = QA.resolveRunLocation(projectRoot, runFeatureName, QA.unassignedRunsDir(projectRoot, 'web'));
    this.featureDir = loc.featureDir || null;
    const folderName = `run_${runFeatureName || 'test'}_${timestamp}`;
    this.evidenceDir = path.join(loc.runsDir, folderName);
    if (!fs.existsSync(this.evidenceDir)) {
      fs.mkdirSync(this.evidenceDir, { recursive: true });
      QA.registerRun(projectRoot, loc, { run_id: folderName, path: this.evidenceDir, executor: 'browser-qa-guard', started_at: new Date().toISOString(), status: 'started' });
    }
    return this.evidenceDir;
  }

  async captureScreenshot(name = 'step', opts = {}) {
    if (!this.activePage || this.activePage.isClosed()) return null;
    const safeName = name.replace(/[^a-zA-Z0-9_-]/g, '_');
    const filename = `${safeName}.png`;
    const fullPath = this.evidenceDir
      ? path.join(this.evidenceDir, filename)
      : path.join(os.tmpdir(), filename);

    await this.activePage.screenshot({ path: fullPath, fullPage: Boolean(opts.fullPage) });
    return fullPath;
  }

  async closeBrowser() {
    let closedChrome = false; let otherTabs = 0;
    if (this.browser) {
      for (const sess of this.sessions.values()) await sess.ctx.close().catch(() => {});
      this.sessions.clear();
      try {
        const res = await fetch(`${this.cdpUrl}/json`, { signal: AbortSignal.timeout(2000) });
        const t = res.ok ? await res.json() : [];
        otherTabs = t.filter(x => x.type === 'page' && !/^(about:blank|chrome:\/\/newtab|chrome:\/\/new-tab-page)/.test(x.url || '')).length;
      } catch { otherTabs = 0; }
      // Tutup Chrome bila diluncurkan server ini atau sudah idle; tab lain yang berisi halaman = pekerjaan/run lain.
      if (this.launchedByUs || otherTabs === 0) {
        try { const s = await this.browser.newBrowserCDPSession(); await s.send('Browser.close'); closedChrome = true; } catch { /* sudah tertutup */ }
      }
      try { await this.browser.close(); } catch {}
      this.launchedByUs = false;
      this.browser = null;
      this.context = null;
      this.activePage = null;
      this.currentSessionKey = null;
    }
    return { closed: true, sessionsClosed: true, chromeClosed: closedChrome, otherTabsLeft: closedChrome ? 0 : otherTabs };
  }
}
