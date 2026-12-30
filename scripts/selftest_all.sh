#!/usr/bin/env bash
# Semua selftest + pemeriksaan "repo bersih": selftest tidak boleh membuat/mengubah file di repo
# (data uji ditulis ke QA_DATA_ROOT sementara). Dipanggil: npm run qa:selftest
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
MARK="$(mktemp)"; sleep 1
FAILED=0
run() { echo "── $*"; if ! (eval "$@"); then echo "!! GAGAL: $*"; FAILED=1; fi; }
run node scripts/lib/verdict_selftest.mjs
run python3 scripts/lib/tc_roundtrip_selftest.py
run python3 agents/skills/convert-with-calculation/test/calc_selftest.py
run python3 scripts/lib/plan_summary_selftest.py
run python3 scripts/lib/contract_selftest.py
run python3 scripts/lib/artifact_naming_selftest.py
run python3 scripts/lib/tc_template_selftest.py
run python3 scripts/lib/exec_plan_selftest.py
run python3 scripts/lib/analysis_check_selftest.py
run python3 scripts/lib/knowledge_selftest.py
run python3 scripts/lib/selfcheck_selftest.py
run python3 scripts/lib/tc_quality_selftest.py
run python3 scripts/lib/plan_wave_selftest.py
run python3 scripts/lib/review_close_selftest.py
run python3 scripts/qa_skill_lint.py --quiet
for t in scripts/lib/guard_selftest.py scripts/hooks/hook_selftest.py; do [ -f "$t" ] && run python3 "$t"; done
run "cd mcp/browser-qa && node test/selftest.mjs && node test/contract_selftest.mjs && node test/runner_selftest.mjs"
run "cd mcp/mobile-qa && node test/selftest.mjs && node test/runner_selftest.mjs"
[ -f scripts/qa_client_setup.py ] && run python3 scripts/qa_client_setup.py --check
CHANGED="$(find . -newer "$MARK" -type f -not -path './.git/*' -not -path '*/node_modules/*' -not -path '*/__pycache__/*' -not -name '.DS_Store' | head -20)"
rm -f "$MARK"
if [ -n "$CHANGED" ]; then echo "!! Selftest menulis ke repo (harus ke QA_DATA_ROOT sementara):"; echo "$CHANGED"; FAILED=1; fi
[ "$FAILED" = 0 ] && echo "SELFTEST OK — semua lulus, repo tidak berubah." || echo "SELFTEST GAGAL"
exit $FAILED
