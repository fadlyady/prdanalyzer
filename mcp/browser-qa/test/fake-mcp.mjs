/** Server MCP browser tiruan (tanpa Chrome) untuk selftest runner/run_plan.mjs. Perilaku diatur lewat target/expected di plan. */
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import fs from 'node:fs'; import path from 'node:path'; import { createRequire } from 'node:module';
const ROOT = process.env.QA_WORKSPACE_ROOT; const QA = createRequire(import.meta.url)(path.join(ROOT, 'scripts', 'lib', 'qa-env.cjs'));
const out = o => ({ content: [{ type: 'text', text: JSON.stringify(o) }] });
let runDir = null; let page = '/';
const trace = o => { if (runDir) fs.appendFileSync(path.join(runDir, 'fake_calls.jsonl'), JSON.stringify(o) + '\n'); };
const H = {
  qa_init_browser: ({ featureName }) => { const loc = QA.resolveRunLocation(ROOT, featureName, '/tmp'); runDir = path.join(loc.runsDir, `run_${featureName}_${process.env.FAKE_TS || '20261201_000000'}`); fs.mkdirSync(runDir, { recursive: true });
    return out({ status: 'READY', path: '/' }); },
  qa_load_plan: () => process.env.FAKE_PLAN_REJECT ? out({ status: 'PLAN_REJECTED', reason: 'Plan belum disetujui user.' }) : out({ status: 'PLAN_LOCKED', approvedBy: 'qa', mode: 'full', dataTag: 'QAAUTO-W1' }),
  qa_login_role: (a) => { trace({ tool: 'login', ...a }); return out({ status: process.env.FAKE_LOGIN || 'LOGIN_OK', role: a.role, keyUsed: 'USER_OWNER_1' }); },
  qa_navigate: (a) => { page = a.path || page; trace({ tool: 'navigate', ...a }); return out({ status: 'DONE', path: page }); },
  qa_execute_action: (a) => {
    trace({ tool: 'action', ...a });
    const t = a.target || {};
    if (t.selector) return out({ status: 'PLAN_VIOLATION', actionBlocked: true, reason: 'selector harus dikirim tingkat atas' });
    if (t.text === 'CRASH') process.exit(1);
    if (t.text === 'MISSING' || t.text === 'VERIFIED-GONE') return out({ status: 'FAILED', reason: 'Elemen tidak ditemukan di halaman.', evidence: 'x.png', path: page });
    if (t.text === 'AMBIG') return out({ status: 'AMBIGUOUS', reason: '2 elemen terlihat cocok', path: page });
    if (t.text === 'VIOLATE') return out({ status: 'PLAN_VIOLATION', actionBlocked: true, reason: 'di luar plan' });
    if (t.text === 'PARTIAL') return out({ status: 'PARTIAL TEST WITH REASON', actionBlocked: true, reason: 'mode safe' });
    return out({ status: 'DONE', path: page });
  },
  qa_assert_element: (a) => { trace({ tool: 'assert', ...a }); return out({ status: a.expectedValue === 'FAILME' ? 'FAILED' : 'PASSED', actualValue: 'x' }); },
  qa_record_result: (a) => { const f = path.join(runDir, 'run_results.json'); const d = fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : { results: [] }; d.results.push(a); fs.writeFileSync(f, JSON.stringify(d)); return out({ status: 'RECORDED' }); },
  qa_close_browser: () => out({ status: 'CLOSED', runDir: runDir ? path.relative(ROOT, runDir) : null }),
};
const server = new Server({ name: 'fake-browser', version: '1' }, { capabilities: { tools: {} } });
server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: Object.keys(H).map(name => ({ name, inputSchema: { type: 'object' } })) }));
server.setRequestHandler(CallToolRequestSchema, async (req) => H[req.params.name](req.params.arguments || {}));
await server.connect(new StdioServerTransport());
