/** Pencatat evidence run (standar status-verdict-evidence §4): run_meta.json, actions.jsonl, run_results.json, artefak penutup. */
import fs from 'node:fs';
import path from 'node:path';

export const STATUSES = ['PASSED', 'PASSED (LOW CONFIDENCE)', 'PARTIAL TEST WITH REASON', 'FAILED', 'BLOCKED', 'NOT IN SCOPE', 'SKIP WITH REASON'];
export const FAILURE_CATEGORIES = ['product', 'script', 'environment', 'data'];

export class RunRecorder {
  constructor() { this.dir = null; this.results = []; }
  setDir(dir) { if (dir && dir !== this.dir) { this.dir = dir; this.results = this.load(); } return this.dir; }
  file(n) { return this.dir ? path.join(this.dir, n) : null; }
  load() { try { return JSON.parse(fs.readFileSync(this.file('run_results.json'), 'utf8')).testcases || []; } catch { return []; } }
  meta(extra) {
    if (!this.dir) return;
    const f = this.file('run_meta.json'); let m = {}; try { m = JSON.parse(fs.readFileSync(f, 'utf8')); } catch { /* */ }
    fs.writeFileSync(f, JSON.stringify({ ...m, ...extra, updated_at: new Date().toISOString() }, null, 2));
  }
  action(entry) { if (!this.dir) return; try { fs.appendFileSync(this.file('actions.jsonl'), JSON.stringify({ t: new Date().toISOString(), ...entry }) + '\n'); } catch { /* */ } }
  record(r) {
    const i = this.results.findIndex(x => x.id === r.id);
    const rec = { ...r, recorded_at: new Date().toISOString() };
    if (i >= 0) this.results[i] = { ...this.results[i], ...rec }; else this.results.push(rec);
    if (this.dir) fs.writeFileSync(this.file('run_results.json'), JSON.stringify({ executor: 'browser-qa-guard', testcases: this.results }, null, 2));
    return rec;
  }
  write(name, obj) { if (this.dir) fs.writeFileSync(this.file(name), JSON.stringify(obj, null, 2)); }
  reset() { this.dir = null; this.results = []; }
}
