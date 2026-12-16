/**
 * qa-env — satu-satunya pembaca konfigurasi & rahasia untuk semua runner/MCP (Pondasi P1, P8).
 *
 * Urutan:
 *   1. <root>/.env                      -> hanya penunjuk profil aktif (QA_ACTIVE_PROFILE) + opsi lokal
 *   2. <root>/.secrets/<ALIAS>.env      -> nilai asli aplikasi aktif (URL, package, kredensial, DSN, policy)
 * Nilai di .secrets menimpa .env. Tanpa QA_ACTIVE_PROFILE -> mode lama (hanya .env), agar alur lama tidak putus.
 * Variabel proses QA_ACTIVE_PROFILE menimpa isi .env (mis. untuk menjalankan profil lain sekali jalan).
 */
const fs = require('fs');
const path = require('path');

function parseEnvFile(file) {
  const env = {};
  if (!file || !fs.existsSync(file)) return env;
  for (const line of fs.readFileSync(file, 'utf-8').split('\n')) {
    const t = line.trim();
    if (!t || t.startsWith('#')) continue;
    const i = t.indexOf('=');
    if (i <= 0) continue;
    env[t.slice(0, i).trim()] = t.slice(i + 1).trim().replace(/^["']|["']$/g, '');
  }
  return env;
}

/** Peta lokasi folder (scripts/lib/qa-paths.json) — satu sumber untuk semua runner/MCP/skrip. */
const PATHS = JSON.parse(fs.readFileSync(path.join(__dirname, 'qa-paths.json'), 'utf-8'));

/** Lokasi DATA (projects/, .secrets/, .env, run tanpa fitur): QA_DATA_ROOT bila di-set (selftest), selain itu root repo. */
function dataRoot(root) { return process.env.QA_DATA_ROOT ? path.resolve(process.env.QA_DATA_ROOT) : root; }
const isDataKey = k => (PATHS.data_keys || []).includes(k);

/** Folder project untuk alias: projects/<slug>/ yang project.yaml-nya berisi `alias: <ALIAS>`; fallback projects/<ALIAS>/. */
function projectDirFor(root, alias) {
  const base = path.join(dataRoot(root), PATHS.projects);
  if (fs.existsSync(base)) {
    for (const d of fs.readdirSync(base)) {
      if (d.startsWith('_') || d.startsWith('.')) continue;
      for (const f of PATHS.project_files) {
        const pf = path.join(base, d, f);
        if (!fs.existsSync(pf)) continue;
        const m = /^alias:\s*["']?([A-Za-z0-9_-]+)/m.exec(fs.readFileSync(pf, 'utf-8'));
        if (m && m[1] === alias) return path.join(base, d);
      }
    }
  }
  return path.join(base, alias);
}

function activeProfile(root) {
  const base = parseEnvFile(path.join(dataRoot(root), '.env'));
  const alias = (process.env.QA_ACTIVE_PROFILE || base.QA_ACTIVE_PROFILE || '').trim();
  if (!alias) return { alias: null, base };
  if (!/^[A-Za-z0-9_-]+$/.test(alias)) throw new Error(`QA_ACTIVE_PROFILE tidak valid: ${alias}`);
  const projectDir = projectDirFor(root, alias);
  return {
    alias, base, projectDir, slug: path.basename(projectDir),
    profileDir: projectDir, // nama lama (profil) = folder project
    secretsFile: path.join(dataRoot(root), PATHS.secrets, `${alias}.env`),
    workDir: path.join(projectDir, PATHS.features), // nama lama (projects/<slug>/features) = projects/<slug>/features
  };
}

/** Path absolut dari kunci qa-paths.json, mis. qaPath(root, 'fixtures') atau qaPath(root, 'mcp', 'browser'). */
function qaPath(root, ...keys) {
  let v = PATHS; for (const k of keys) v = v && v[k];
  if (typeof v !== 'string') throw new Error(`qa-paths.json tidak punya kunci ${keys.join('.')}`);
  return path.join(isDataKey(keys[0]) ? dataRoot(root) : root, v);
}

/** Folder run tanpa fitur terdaftar (fallback) per platform: web | android. */
function unassignedRunsDir(root, platform) { return path.join(dataRoot(root), PATHS.unassigned_runs[platform === 'android' ? 'android' : 'web']); }

/** Folder pengetahuan project aktif (sub: kunci PATHS.project, mis. 'builds', 'mobile_knowledge'). */
function projectPath(root, key, platform) {
  const ap = activeProfile(root);
  if (!ap.alias) return null;
  return path.join(ap.projectDir, String(PATHS.project[key]).replace('{platform}', platform || 'web'));
}

/** Urutan pencarian file uji (upload/push): test-data/files fitur -> fixtures generik. */
function supportDirs(root, featureDir) {
  const out = [];
  if (featureDir) out.push(path.join(featureDir, PATHS.feature.test_files));
  out.push(path.join(root, PATHS.fixtures));
  return out;
}

/** Cari file uji berdasarkan nama (basename) di supportDirs; null bila tidak ada. */
function findSupportFile(root, featureDir, name) {
  const b = path.basename(String(name || ''));
  if (!b) return null;
  for (const d of supportDirs(root, featureDir)) { const f = path.join(d, b); if (fs.existsSync(f)) return f; }
  return null;
}

/** Prefiks artefak: project.yaml › file_prefix, kosong = slug folder project (D-028). */
function filePrefix(featureDir) {
  const pd = path.dirname(path.dirname(path.resolve(featureDir)));
  for (const f of PATHS.project_files) {
    const pf = path.join(pd, f);
    if (!fs.existsSync(pf)) continue;
    const m = /^file_prefix:\s*["']?([A-Za-z0-9_.-]*)/m.exec(fs.readFileSync(pf, 'utf-8'));
    if (m && m[1]) return m[1];
  }
  return path.basename(pd);
}
/** Nama file berprefiks untuk folder fitur: <prefix>_<fitur>_<name>. */
function prefixedName(featureDir, name) {
  const fd = path.resolve(featureDir);
  return PATHS.artifact_pattern.replace('{prefix}', filePrefix(fd)).replace('{feature}', path.basename(fd)).replace('{name}', name);
}
/** Path artefak fitur (kunci PATHS.artifacts): yang ada dipakai (baru, lalu lama); belum ada -> nama baru. */
function artifactPath(featureDir, key) {
  const fd = path.resolve(featureDir); const base = PATHS.artifacts[key];
  const nu = path.join(fd, prefixedName(fd, base)); const old = path.join(fd, base);
  return (fs.existsSync(nu) || !fs.existsSync(old)) ? nu : old;
}

/** Folder fitur aktif (QA_WORK_FEATURE) bila terdaftar, selain itu null. */
function activeFeatureDir(root) {
  const ap = activeProfile(root); const f = process.env.QA_WORK_FEATURE;
  if (!ap.alias || !f) return null;
  const d = path.join(ap.workDir, f); return fs.existsSync(d) ? d : null;
}

function readQaEnv(root) {
  const p = activeProfile(root);
  if (!p.alias) return { ...p.base };
  if (!fs.existsSync(p.secretsFile)) {
    throw new Error(`Profil aktif ${p.alias} tidak punya file rahasia .secrets/${p.alias}.env. Salin projects/_template/secrets.env.example lalu isi.`);
  }
  return { ...p.base, ...parseEnvFile(p.secretsFile), QA_ACTIVE_PROFILE: p.alias };
}


/** Slug fitur dari nama bebas: "test-cases-Filter_Data" -> "filter-data". */
function featureSlug(name) {
  return String(name || '').toLowerCase()
    .replace(/\.(md|xlsx|json)$/, '')
    .replace(/^(\d+-)?test[-_]?cases?[-_]?/, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

/** Bila file berada di projects/<slug>/features/<fitur>/..., kembalikan <fitur>; selain itu null. */
function featureFromPath(root, file) {
  if (!file) return null;
  const rel = path.relative(path.join(dataRoot(root), PATHS.projects), path.resolve(root, file)).split(path.sep);
  return rel.length >= 4 && !rel[0].startsWith('..') && !rel[0].startsWith('_') && rel[1] === PATHS.features && !rel[2].startsWith('_') ? rel[2] : null; // folder _xxx (mis. _audit) bukan fitur
}

/**
 * Lokasi folder run & laporan (projects/<slug>/features/<fitur>/runs|reports).
 * Fitur terdaftar bila folder fitur sudah ada (dibuat saat M0 Intake).
 * Fitur belum terdaftar / tanpa profil -> legacyDir (runner-skill/<platform>-execution/_unassigned-runs).
 * QA_WORK_FEATURE (env) memaksa slug fitur.
 */
function resolveRunLocation(root, featureName, legacyDir, sourceFile) {
  const ap = activeProfile(root);
  const slug = process.env.QA_WORK_FEATURE || featureFromPath(root, sourceFile) || featureSlug(featureName);
  if (ap.alias && slug) {
    const fdir = path.join(ap.workDir, slug);
    if (fs.existsSync(fdir)) {
      return { mode: 'work', alias: ap.alias, feature: slug, featureDir: fdir,
        runsDir: path.join(fdir, PATHS.feature.runs), reportsDir: path.join(fdir, PATHS.feature.reports) };
    }
  }
  return { mode: 'legacy', alias: ap.alias, feature: slug || null, featureDir: null, runsDir: legacyDir, reportsDir: legacyDir };
}

/** Catat run baru di projects/<slug>/features/<fitur>/runs/index.json (hanya mode work). */
function registerRun(root, loc, entry) {
  if (!loc || loc.mode !== 'work') return null;
  const f = path.join(loc.runsDir, 'index.json');
  fs.mkdirSync(loc.runsDir, { recursive: true });
  let idx = { alias: loc.alias, feature: loc.feature, runs: [] };
  if (fs.existsSync(f)) { try { idx = JSON.parse(fs.readFileSync(f, 'utf-8')); } catch (e) { /* index rusak -> buat ulang */ } }
  idx.runs = idx.runs || [];
  const rec = { ...entry, registered_at: new Date().toISOString() };
  if (entry.path) rec.path = path.relative(dataRoot(root), path.resolve(root, entry.path));
  else delete rec.path; // pembaruan entri (mis. qa_review) tidak boleh menghapus path yang sudah ada
  const i = idx.runs.findIndex(r => r.run_id === rec.run_id);
  if (i >= 0) idx.runs[i] = { ...idx.runs[i], ...rec }; else idx.runs.push(rec);
  fs.writeFileSync(f, JSON.stringify(idx, null, 2));
  return f;
}

/**
 * Daftar role dari field Role TC: "{{role:owner}}, {{role:agent}}" / "owner, agent" -> ['owner','agent'].
 * Satu TC boleh menyebut >1 role (skenario sama diuji per role) -> TC masuk ke run setiap role itu.
 */
function rolesOf(roleField) {
  const raw = String(roleField || '').trim();
  if (!raw) return [];
  const tagged = [...raw.matchAll(/\{\{\s*role\s*:\s*([^}]+?)\s*\}\}/gi)].map(m => m[1]);
  const list = tagged.length ? tagged : raw.split(/\s*(?:,|;|\/|\bdan\b|\band\b)\s*/i);
  return [...new Set(list.map(r => r.trim().toLowerCase()).filter(Boolean))];
}

/**
 * Hasil per TC dari semua run fitur (runs/index.json -> report_data.json tiap run), terbaru dulu.
 * Dipakai untuk ketergantungan antar run (Depends on) dan ringkasan fitur gabungan.
 */
function featureResults(root, loc) {
  if (!loc || loc.mode !== 'work') return {};
  const f = path.join(loc.runsDir, 'index.json');
  if (!fs.existsSync(f)) return {};
  let idx; try { idx = JSON.parse(fs.readFileSync(f, 'utf-8')); } catch (e) { return {}; }
  const out = {};
  for (const r of idx.runs || []) {
    if (!r.path) continue;
    const rd = path.join(dataRoot(root), r.path, 'report_data.json');
    if (!fs.existsSync(rd)) continue;
    let d; try { d = JSON.parse(fs.readFileSync(rd, 'utf-8')); } catch (e) { continue; }
    const when = r.finished_at || r.registered_at || '';
    for (const [grp, items] of Object.entries(d.roles || {})) {
      for (const it of items || []) {
        (out[it.id] = out[it.id] || []).push({ status: it.status, run_id: r.run_id, run_path: r.path, run_role: d.run_role || it.role || grp,
          run_tag: d.run_tag || (d.mutation && d.mutation.tag) || null, finished_at: when, reviewed: d.review_status === 'REVIEWED' });
      }
    }
  }
  for (const k of Object.keys(out)) out[k].sort((a, b) => String(b.finished_at).localeCompare(String(a.finished_at)));
  return out;
}

/** Kriteria masuk eksekusi: Status Ready & tidak menunggu Q-PM (Blocked by khusus layer non-UI tidak menahan UI). null = siap. */
function notReadyReason(tc) {
  const st = String(tc.tc_status || tc.status || '').trim().toLowerCase();
  if (st && !['ready', 'siap'].includes(st)) return `Status TC "${tc.tc_status || tc.status}" (belum Ready)`;
  const b = String(tc.blocked_by || '').trim();
  if (b && !['—', '-', '–', 'none', 'tidak ada'].includes(b.toLowerCase())) {
    if (/\blayer\b/i.test(b) && !/\bUI\b/.test(b)) return null;
    return `Blocked by: ${b}`;
  }
  return null;
}

/** Hasil PASSED terbaru untuk TC tertentu (ketergantungan antar run) atau null. */
function latestPassed(root, loc, tcId) {
  const list = featureResults(root, loc)[tcId] || [];
  return list.find(x => /^PASSED/.test(String(x.status || ''))) || null;
}

module.exports = { PATHS, dataRoot, filePrefix, prefixedName, artifactPath, projectDirFor, qaPath, unassignedRunsDir, projectPath, supportDirs, findSupportFile, activeFeatureDir, parseEnvFile, activeProfile, readQaEnv, featureSlug, featureFromPath, resolveRunLocation, registerRun, rolesOf, featureResults, latestPassed, notReadyReason };
