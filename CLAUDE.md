<!-- Dibangkitkan scripts/qa_client_setup.py dari agents/shared/CORE_RULES.md — jangan diedit manual. -->
# PRD-Analyzer — workflow QA

@agents/shared/CORE_RULES.md

Skill: `.claude/skills/*` → `agents/skills/*`. MCP: `.mcp.json` (dari `agents/shared/mcp-servers.json`).
Pengaman di harness: `.claude/settings.json` (deny `.secrets`/`.env`, hook `scripts/hooks/deny_raw_automation.py`).
