#!/usr/bin/env python3
"""Hook PreToolUse (Bash) — menolak perintah yang melewati guard workflow QA.

Input: JSON di stdin ({"tool_name": "Bash", "tool_input": {"command": "..."}}). Keluar 2 + alasan di stderr = diblokir;
0 = diizinkan. Aturan inti ada di agents/shared/CORE_RULES.md. Uji: python3 scripts/hooks/hook_selftest.py

Yang ditolak:
  1. Membaca/menyalin isi .secrets/ atau .env (ls & menyalin template *.example tetap boleh)
  2. Memalsukan persetujuan: signApproval, .approval_key, menulis *.approval.json
  3. Otomasi browser mentah (Playwright/CDP/Chrome remote debugging) di luar MCP/runner
  4. Otomasi HP mentah (adb shell input/am/monkey, appium)
  5. Klien DB langsung (psql, pg_dump, mysql)
  6. HTTP yang mengubah data (curl -X POST/PUT/PATCH/DELETE, --data, -d, -F)
Program baca-saja (grep, rg, find, ls, cat, head, tail, wc, git, sed -n) boleh menyebut kata playwright/appium dsb.,
tetapi tetap tidak boleh membaca isi .secrets/.env.
"""
import json, re, shlex, sys

READ_ONLY = {'grep', 'rg', 'find', 'ls', 'cat', 'head', 'tail', 'wc', 'git', 'sed', 'awk', 'echo', 'printf', 'diff', 'less', 'more', 'file', 'stat'}
TRUSTED = [r'^npm run qa:', r'^npm (ci|install)\b', r'^node mcp/[a-z-]+/runner/', r'^node scripts/qa_plan_approve\.mjs\b',
           r'^python3? scripts/', r'^bash scripts/', r'^node scripts/']
RAHASIA_REF = re.compile(r'(^|[\s\'"=:(/])\.secrets(/|\b)|(^|[\s\'"=:(/])\.env($|[\s\'";|)])')
RULES = [
    ('approval', re.compile(r'signApproval|\.approval_key|\.approval\.json'), 'memalsukan/mengubah persetujuan plan (hanya sah lewat dialog: node scripts/qa_plan_approve.mjs)'),
    ('browser', re.compile(r'(?i)playwright|connectOverCDP|remote-debugging-port|puppeteer|chromedriver'), 'otomasi browser mentah — pakai MCP browser-qa-guard atau npm run qa:run:web'),
    ('mobile', re.compile(r'(?i)\badb\s+(-s\s+\S+\s+)?shell\s+(input|am|monkey|pm\s+clear)|\bappium\b'), 'otomasi HP mentah — pakai MCP mobile-qa-guard atau npm run qa:run:mobile'),
    ('db', re.compile(r'(?i)(^|\s)(psql|pg_dump|mysql|mongosh)\b'), 'akses DB langsung — pakai MCP database-qa-* (read-only)'),
    ('http', re.compile(r'(?i)\bcurl\b.*(\s-X\s*(POST|PUT|PATCH|DELETE)\b|\s--data(-\w+)?\b|\s-d\s|\s-F\s|\s--form\b)'), 'request HTTP yang mengubah data'),
]


def segments(cmd):
    return [s.strip() for s in re.split(r'&&|\|\||;|\||\n', cmd) if s.strip()]


def program(seg):
    try:
        toks = shlex.split(seg)
    except ValueError:
        toks = seg.split()
    toks = [t for t in toks if not re.match(r'^[A-Z_][A-Z0-9_]*=', t)]  # lewati VAR=nilai di depan
    return (toks[0].split('/')[-1] if toks else ''), toks


def check(cmd):
    """None bila boleh; selain itu alasan penolakan."""
    for seg in segments(cmd):
        prog, toks = program(seg)
        if RAHASIA_REF.search(seg):
            allowed = prog == 'ls' or (prog == 'cp' and any(t.endswith('.example') for t in toks[1:-1])) or \
                re.match(r'^git\s+(status|add|commit|diff --stat|check-ignore)', seg)
            if not allowed:
                return 'membaca/menyalin .secrets atau .env — nilai rahasia hanya dibaca runner/MCP'
        if any(re.match(p, seg) for p in TRUSTED):
            if RULES[0][1].search(seg) and not re.match(r'^node scripts/qa_plan_approve\.mjs\b', seg):
                return RULES[0][2]
            continue
        for name, rx, why in RULES:
            if name != 'approval' and prog in READ_ONLY:
                continue
            if prog in ('curl', 'wget') and name not in ('approval', 'http'):
                continue  # mengunduh/membaca URL yang memuat kata 'playwright' dsb. bukan otomasi
            if rx.search(seg):
                return why
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0  # bukan input hook yang dikenal: jangan memblokir
    if data.get('tool_name') not in (None, 'Bash'):
        return 0
    cmd = str((data.get('tool_input') or {}).get('command') or '')
    why = check(cmd)
    if why:
        print(f'[QA HOOK] Ditolak: {why}. Lihat agents/shared/CORE_RULES.md.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
