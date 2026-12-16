#!/usr/bin/env python3
"""Adapter klien agent — membangkitkan file registrasi tiap klien dari SATU sumber (D-029).

Sumber:  agents/shared/CORE_RULES.md (aturan inti) · agents/shared/mcp-servers.json (MCP) · agents/skills/* (skill)
Klien:
  --client claude        CLAUDE.md (impor CORE_RULES), .mcp.json, .claude/settings.json (deny + hook), symlink .claude/skills/*
  --client cursor        .cursor/mcp.json
  --client antigravity   agents/mcp_config.json + AGENTS.md  (format aturan Antigravity diverifikasi saat diaktifkan)
  --client agents-md     AGENTS.md (klien lain yang membaca AGENTS.md)
  --client all           semua di atas
  --check                bandingkan file yang ada dengan hasil bangkitan; beda = exit 1 (dipanggil qa:selftest)
Jangan mengedit file hasil secara manual; ubah sumbernya lalu jalankan ulang.
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_RULES = 'agents/shared/CORE_RULES.md'
SRC_MCP = 'agents/shared/mcp-servers.json'
SKILLS = 'agents/skills'
HEADER = 'Dibangkitkan scripts/qa_client_setup.py dari {src} — jangan diedit manual.'


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        return f.read()


def mcp_servers(prefix=''):
    servers = json.loads(read(SRC_MCP))['servers']
    out = {}
    for name, s in servers.items():
        args = [(prefix + a) if a.endswith(('.js', '.mjs')) else a for a in s['args']]
        out[name] = {'command': s['command'], 'args': args}
    return {'mcpServers': out}


def dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + '\n'


def files_for(client):
    """{path relatif: isi} untuk klien."""
    f = {}
    if client in ('claude', 'all'):
        f['CLAUDE.md'] = (f'<!-- {HEADER.format(src=SRC_RULES)} -->\n# PRD-Analyzer — workflow QA\n\n'
                          f'@{SRC_RULES}\n\n'
                          'Skill: `.claude/skills/*` → `agents/skills/*`. MCP: `.mcp.json` (dari `agents/shared/mcp-servers.json`).\n'
                          'Pengaman di harness: `.claude/settings.json` (deny `.secrets`/`.env`, hook `scripts/hooks/deny_raw_automation.py`).\n')
        f['.mcp.json'] = dump(mcp_servers())
        f['.claude/settings.json'] = dump({
            # Engine (mcp/**/src) sengaja TIDAK di-deny: pengembangan engine dilakukan bersama agent. Larangan mengubah engine
            # saat sesi run ada di CORE_RULES; penyegelan hash engine menyusul (CS-50).
            'permissions': {'deny': ['Read(./.secrets/**)', 'Read(./.env)', 'Edit(./.secrets/**)', 'Edit(./.env)',
                                     'Write(./.secrets/**)', 'Write(./.env)']},
            'hooks': {'PreToolUse': [{'matcher': 'Bash', 'hooks': [
                {'type': 'command', 'command': 'python3 "$CLAUDE_PROJECT_DIR/scripts/hooks/deny_raw_automation.py"'}]}]},
        })
    if client in ('cursor', 'all'):
        f['.cursor/mcp.json'] = dump(mcp_servers('${workspaceFolder}/'))
    if client in ('antigravity', 'all'):
        f['agents/mcp_config.json'] = dump(mcp_servers())
    if client in ('antigravity', 'agents-md', 'all'):
        f['AGENTS.md'] = f'<!-- {HEADER.format(src=SRC_RULES)} -->\n' + read(SRC_RULES)
    return f


def skill_links():
    base = os.path.join(ROOT, SKILLS)
    return sorted(n for n in os.listdir(base) if os.path.isfile(os.path.join(base, n, 'SKILL.md')))


def write(client):
    for rel, content in files_for(client).items():
        p = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(p) or ROOT, exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(content)
        print('tulis', rel)
    if client in ('claude', 'all'):
        d = os.path.join(ROOT, '.claude', 'skills'); os.makedirs(d, exist_ok=True)
        for n in skill_links():
            link, target = os.path.join(d, n), os.path.join('..', '..', SKILLS, n)
            if os.path.islink(link) and os.readlink(link) == target:
                continue
            if os.path.lexists(link):
                print(f'LEWATI {link}: sudah ada dan bukan symlink yang benar'); continue
            os.symlink(target, link); print('symlink', os.path.relpath(link, ROOT), '->', target)
        for n in sorted(os.listdir(d)):  # skill yang sudah dihapus/diarsipkan: buang symlink yatimnya
            link = os.path.join(d, n)
            if os.path.islink(link) and n not in skill_links() and os.readlink(link).startswith(os.path.join('..', '..', SKILLS)):
                os.unlink(link); print('hapus symlink yatim', os.path.relpath(link, ROOT))
    if client == 'antigravity':
        print('CATATAN: format file aturan Antigravity belum diverifikasi; AGENTS.md + agents/mcp_config.json dibuat. '
              'Periksa dokumentasi Antigravity saat mengaktifkan (D-029).')


def check():
    errs = []
    for rel, content in files_for('all').items():
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            if rel in ('CLAUDE.md', '.mcp.json', '.claude/settings.json'):
                errs.append(f'{rel} belum ada (jalankan --client claude)')
            continue
        if open(p, encoding='utf-8').read() != content:
            errs.append(f'{rel} berbeda dari sumber (jalankan ulang --client yang sesuai)')
    for n in skill_links():
        link = os.path.join(ROOT, '.claude', 'skills', n)
        if not (os.path.islink(link) and os.readlink(link) == os.path.join('..', '..', SKILLS, n)):
            errs.append(f'.claude/skills/{n} tidak menunjuk {SKILLS}/{n}')
    sd = os.path.join(ROOT, '.claude', 'skills')
    for n in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if os.path.islink(os.path.join(sd, n)) and n not in skill_links():
            errs.append(f'.claude/skills/{n} menunjuk skill yang tidak ada (jalankan --client claude)')
    for e in errs:
        print('BEDA ', e)
    print('CLIENT CHECK OK' if not errs else f'CLIENT CHECK GAGAL ({len(errs)})')
    return 1 if errs else 0


def main(argv):
    if '--check' in argv:
        return check()
    if '--client' in argv:
        c = argv[argv.index('--client') + 1]
        if c not in ('claude', 'cursor', 'antigravity', 'agents-md', 'all'):
            print('klien tidak dikenal:', c); return 1
        write(c); return 0
    print(__doc__); return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
