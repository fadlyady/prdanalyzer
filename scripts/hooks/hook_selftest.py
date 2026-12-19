#!/usr/bin/env python3
"""Selftest hook deny_raw_automation: kasus yang harus ditolak & yang harus lolos."""
import json, os, subprocess, sys
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'deny_raw_automation.py')
BLOCK = [
    'cat .secrets/APP_A.env', 'grep -r PASS .secrets/', 'cat .env', 'python3 -c "print(open(\'.secrets/APP_A.env\').read())"',
    'cp .secrets/APP_A.env /tmp/x', 'node -e "require(\'./mcp/browser-qa/src/plan-lock.js\').signApproval"', 'cat .secrets/.approval_key',
    'echo {} > plans/a.approval.json', 'npm run qa:ready -- x && cat .secrets/APP_B.env', 'node -e "const {chromium}=require(\'playwright\')"',
    'npx playwright test', 'google-chrome --remote-debugging-port=9222', 'adb shell input tap 100 200', 'adb -s ABC shell am start -n x/y',
    'appium --port 4723', 'psql postgres://x', 'curl -X POST https://staging.example.com/api/x', 'curl https://x.example.com -d a=1',
    'python3 scripts/x.py && psql -c "select 1"', 'python3 -c "import os; os.system(\'adb shell input text 1\')"',
]
ALLOW = [
    'npm run qa:ready -- projects/x/plans/p.json', 'npm run qa:run:web -- plan.json --only A', 'node mcp/browser-qa/runner/run_plan.mjs p.json',
    'node scripts/qa_plan_approve.mjs plans/p.json', 'python3 scripts/qa_plan.py validate p.json', 'grep -rn playwright docs/',
    'rg appium mcp/', 'ls .secrets', 'cp projects/_template/secrets.env.example .secrets/APP_C.env', 'git status', 'git add -A',
    'adb devices', 'curl -s https://registry.npmjs.org/playwright', 'python3 scripts/qa_feature.py where', 'npm install',
    'bash scripts/selftest_all.sh', 'cat agents/shared/CORE_RULES.md', 'find . -name "*.env.example"',
]
P = [0, 0]
def run(cmd):
    r = subprocess.run([sys.executable, HOOK], input=json.dumps({'tool_name': 'Bash', 'tool_input': {'command': cmd}}), capture_output=True, text=True)
    return r.returncode
for c in BLOCK:
    ok = run(c) == 2; P[0 if ok else 1] += 1; print(('PASS  ' if ok else 'FAIL  ') + 'tolak: ' + c)
for c in ALLOW:
    ok = run(c) == 0; P[0 if ok else 1] += 1; print(('PASS  ' if ok else 'FAIL  ') + 'izinkan: ' + c)
ok = subprocess.run([sys.executable, HOOK], input='bukan json', capture_output=True, text=True).returncode == 0
P[0 if ok else 1] += 1; print(('PASS  ' if ok else 'FAIL  ') + 'input bukan JSON -> tidak memblokir')
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
