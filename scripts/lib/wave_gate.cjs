'use strict';
/**
 * Wave & gate eksekusi bersama runner web dan mobile (standards/execution-plan.md §3, D-031).
 *  - Plan dari `qa_plan.py init` membawa tc.wave (W0..W5) dan tc.order dari baris "Eksekusi" test case.
 *  - Gate W0: setelah semua TC smoke (W0) selesai, satu TC smoke FAILED kategori product/environment (atau belum
 *    dikategorikan) menghentikan wave berikutnya. TC smoke BLOCKED karena data/akun tidak menghentikan run.
 *    `--continue-on-gate-fail` = keputusan sadar user untuk tetap lanjut (dicatat).
 *  - Layer: TC dengan layer non-UI yang DIPILIH untuk run (plan.layers) tetapi tidak diverifikasi runner UI ->
 *    status maksimal PARTIAL TEST WITH REASON (tidak pernah PASSED diam-diam).
 * Plan tanpa wave (artefak lama) berjalan persis seperti sebelumnya.
 */
const GATE_CATEGORIES = new Set(['product', 'environment', '', 'undefined', 'null']);

function sortByOrder(testcases) {
  const list = testcases || [];
  if (!list.length || list.some(t => t.setupRef || t.charterSlot) || !list.every(t => Number.isFinite(t.order))) return list;
  return [...list].sort((a, b) => a.order - b.order);
}

class WaveGate {
  constructor(plan, { continueOnFail = false, waves = null } = {}) {
    this.plan = plan; this.continueOnFail = continueOnFail;
    this.waves = waves ? new Set(waves) : null;
    this.smoke = []; this.evaluated = false; this.tripped = null;
    this.hasWaves = (plan.testcases || []).some(t => t.wave);
  }
  /** Filter --wave: TC di luar wave yang diminta dilewati (seperti --only). */
  selected(tc) { return !this.waves || !tc.wave || this.waves.has(tc.wave); }
  _evaluate() {
    this.evaluated = true;
    const bad = this.smoke.filter(r => /^FAILED/.test(r.status || '') && GATE_CATEGORIES.has(String(r.failure_category ?? '')));
    if (bad.length) this.tripped = { failed: bad.map(r => r.id), continued: this.continueOnFail };
  }
  /** null = jalankan; objek hasil BLOCKED = TC tidak dijalankan karena gate W0 gagal. */
  before(tc) {
    if (!this.hasWaves || !tc.wave || tc.wave === 'W0') return null;
    if (!this.evaluated) this._evaluate();
    if (!this.tripped || this.continueOnFail) return null;
    return { id: tc.id, title: tc.title || '-', priority: tc.priority || null, status: 'BLOCKED', failure_category: 'environment',
      notes: [`Tidak dijalankan: gate W0 gagal (smoke FAILED: ${this.tripped.failed.join(', ')}). Laporkan blocker ke dev; `
        + 'jalankan ulang setelah perbaikan atau pakai --continue-on-gate-fail bila sengaja melanjutkan.'],
      evidence: [], steps: [], triage: { category: 'gate', step: '-', reason: `gate W0: ${this.tripped.failed.join(', ')}` }, wave: tc.wave };
  }
  after(tc, res) {
    if (res) res.wave = tc.wave || null;
    if (tc.wave === 'W0' && res) this.smoke.push(res);
  }
  summary(results) {
    if (!this.hasWaves) return null;
    if (!this.evaluated && this.smoke.length) this._evaluate();
    const per = {};
    for (const r of results || []) {
      const w = r.wave || '-'; per[w] = per[w] || { total: 0, passed: 0, failed: 0, blocked: 0, other: 0 };
      const s = r.status || ''; per[w].total++;
      if (/^PASSED/.test(s)) per[w].passed++; else if (/^FAILED/.test(s)) per[w].failed++; else if (/^BLOCKED/.test(s)) per[w].blocked++; else per[w].other++;
    }
    return { gate: { wave: 'W0', smoke: this.smoke.map(r => `${r.id}=${r.status}`), tripped: Boolean(this.tripped),
      failed: this.tripped ? this.tripped.failed : [], continued: Boolean(this.tripped && this.continueOnFail) }, per_wave: per };
  }
}

/** Layer non-UI yang dipilih untuk run tetapi tidak diverifikasi runner UI -> PASSED turun ke PARTIAL. */
function applyLayers(tc, res) {
  const pending = tc.layers_selected_not_run || [];
  if (!pending.length || !res) return res;
  res.notes = res.notes || [];
  res.notes.push(`Layer ${pending.join('/')} dipilih untuk run ini tetapi belum diverifikasi runner UI — jalankan database-qa/API lalu perbarui status.`);
  if (/^PASSED/.test(res.status || '')) res.status = 'PARTIAL TEST WITH REASON';
  return res;
}

module.exports = { WaveGate, sortByOrder, applyLayers, GATE_CATEGORIES };
