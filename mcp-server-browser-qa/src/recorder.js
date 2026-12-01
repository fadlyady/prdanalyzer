/** Pencatat evidence run (standar status-verdict-evidence §4): run_meta.json, actions.jsonl (berantai hash), run_results.json,
 *  data_inventory.json, approval.json, artefak penutup. */
import fs from 'node:fs';
import path from 'node:path';
import { ChainLog } from './audit.js';

export const STATUSES = ['PASSED', 'PASSED (LOW CONFIDENCE)', 'PARTIAL TEST WITH REASON', 'FAILED', 'BLOCKED', 'NOT IN SCOPE', 'SKIP WITH REASON'];
export const FAILURE_CATEGORIES = ['product', 'script', 'environment', 'data'];

export class RunRecorder {
  constructor() { this.dir = null; this.results = []; this.actions = new ChainLog(null); this.inventory = []; }
  setDir(dir) {
    if (dir && dir !== this.dir) {
      this.dir = dir; this.results = this.load(); this.actions.setFile(this.file('actions.jsonl'));
      try { this.inventory = JSON.parse(fs.readFileSync(this.file('data_inventory.json'), 'utf8')).items || []; } catch { this.inventory = []; }
    }
    return this.dir;
  }
  file(n) { return this.dir ? path.join(this.dir, n) : null; }
  load() { try { return JSON.parse(fs.readFileSync(this.file('run_results.json'), 'utf8')).testcases || []; } catch { return []; } }
  meta(extra) {
    if (!this.dir) return;
    const f = this.file('run_meta.json'); let m = {}; try { m = JSON.parse(fs.readFileSync(f, 'utf8')); } catch { /* */ }
    fs.writeFileSync(f, JSON.stringify({ ...m, ...extra, updated_at: new Date().toISOString() }, null, 2));
  }
  readMeta() { try { return JSON.parse(fs.readFileSync(this.file('run_meta.json'), 'utf8')); } catch { return {}; } }
  action(entry) { if (!this.dir) return; this.actions.append({ t: new Date().toISOString(), ...entry }); }
  record(r) {
    const i = this.results.findIndex(x => x.id === r.id);
    const rec = { ...r, recorded_at: new Date().toISOString() };
    if (i >= 0) this.results[i] = { ...this.results[i], ...rec }; else this.results.push(rec);
    if (this.dir) fs.writeFileSync(this.file('run_results.json'), JSON.stringify({ executor: 'browser-qa-guard', testcases: this.results }, null, 2));
    return rec;
  }
  /** Inventaris data: satu item per data yang dibuat/diubah/dihapus/terkirim (kunci = record atau tc/step). */
  inventoryUpsert(key, patch) {
    const i = this.inventory.findIndex(x => x.key === key);
    if (i >= 0) this.inventory[i] = { ...this.inventory[i], ...patch, history: [...(this.inventory[i].history || []), ...(patch.history || [])] };
    else this.inventory.push({ key, ...patch });
    this.writeInventory();
  }
  writeInventory(extra = {}) {
    if (!this.dir) return;
    const items = this.inventory;
    const pending = items.filter(x => x.lifecycle === 'scheduled' && !['nonaktif', 'dihapus', 'keep'].includes(x.teardown));
    fs.writeFileSync(this.file('data_inventory.json'), JSON.stringify({ generated_at: new Date().toISOString(), ...extra,
      summary: { items: items.length, scheduled_pending_teardown: pending.length }, items }, null, 2));
  }
  write(name, obj) { if (this.dir) fs.writeFileSync(this.file(name), JSON.stringify(obj, null, 2)); }
  reset() { this.dir = null; this.results = []; this.actions.setFile(null); this.inventory = []; }
}
