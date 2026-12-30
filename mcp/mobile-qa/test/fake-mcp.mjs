/** Server MCP tiruan (tanpa device) untuk selftest runner/run_plan.mjs. Perilaku diatur lewat target/expected di plan. */
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import fs from 'node:fs'; import path from 'node:path'; import { createRequire } from 'node:module';
const ROOT = process.env.QA_WORKSPACE_ROOT; const QA = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const out = o => ({ content: [{ type: 'text', text: JSON.stringify(o) }] });
const H = {
  qa_init_app: ({ featureName }) => { const loc = QA.resolveRunLocation(ROOT, featureName, '/tmp'); const d = path.join(loc.runsDir, `run_${featureName}_${process.env.FAKE_TS || '20261127_000000'}`); fs.mkdirSync(d, { recursive: true });
    QA.registerRun(ROOT, loc, { run_id: path.basename(d), path: d, status: 'started' }); return out({ status: 'READY', runDir: path.relative(ROOT, d), app: { package: 'x.stag', versionName: '1.stag', versionCode: 1 }, device: { brand: 'f', model: 'm', release: '15' }, notes: ['data app dibersihkan'] }); },
  qa_load_plan: () => process.env.FAKE_PLAN_REJECT ? out({ status: 'PLAN_REJECTED', reason: 'Plan belum disetujui user.' }) : out({ status: 'PLAN_LOCKED', approvedBy: 'qa', sha256: 'abc' }),
  qa_set_mutation_permission: () => out({ status: 'CURRENT_POLICY', mode: 'full', dataTag: 'QAAUTO-T1' }),
  qa_login_role: ({ role }) => out({ status: process.env.FAKE_LOGIN || 'PASSED', role, credentialKey: 'USER_OWNER_MAIN' }),
  qa_navigate_home: () => out({ ok: true, method: 'back', screen: { title: 'Home' } }),
  qa_execute_action: ({ target = {}, stepId }) => {
    if (target.label === 'VIOLATE') return out({ status: 'PLAN_VIOLATION', reason: `target berbeda (${stepId})` });
    if (target.label === 'CRASH') process.exit(1);
    if (target.label === 'PARTIAL') return out({ status: 'PARTIAL TEST WITH REASON', reason: 'mode safe' });
    if (target.label === 'MISSING') return out({ status: 'FAILED', error: 'Elemen tidak ditemukan di layar' });
    return out({ status: 'DONE', tier: 'id', confidence: 'HIGH', foreground: 'x.stag' });
  },
  qa_assert_element: ({ expected }) => out({ result: expected === 'FAILME' ? 'FAIL' : 'PASS', confidence: 'HIGH', actual: expected }),
  qa_capture_evidence: () => out({ screenshot: null }),
  qa_device_control: () => out({ status: 'DONE', note: 'ok' }),
  qa_push_support_file: () => out({ status: 'PUSHED' }),
  qa_close_app: () => out({ status: 'CLOSED' }),
  qa_inspect_screen: () => out({ elements: [], foreground: 'x.stag' }),
  qa_screen_recording: () => out({ status: 'OK' }),
};
const server = new Server({ name: 'fake-mobile', version: '1' }, { capabilities: { tools: {} } });
server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: Object.keys(H).map(name => ({ name, inputSchema: { type: 'object' } })) }));
server.setRequestHandler(CallToolRequestSchema, async (req) => H[req.params.name](req.params.arguments || {}));
await server.connect(new StdioServerTransport());
