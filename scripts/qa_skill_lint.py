#!/usr/bin/env python3
"""Lint skill (standards/skill-authoring.md): frontmatter, panjang, istilah lama, tool klien lain, rujukan path yang hilang.

  python3 scripts/qa_skill_lint.py [<folder skill> ...] [--strict-all] [--quiet]

- Skill dengan `metadata: authoring: v1` diperiksa ketat (pelanggaran = error, exit 1).
- Skill lain (belum ditulis ulang, F3) hanya diberi peringatan; --strict-all memperlakukan semuanya ketat (untuk melihat sisa kerja).
- Juga diperiksa: status `implemented` di agents/shared/DECISIONS.md menunjuk file yang ada (peringatan).
"""
import glob, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
LEGACY = ['PRD_Analysis_', 'questions-for-pm', 'execution_context.json', 'role batching', 'decription', 'universal_executor',
          '--legacy15', '15 kolom', 'Triple-Layer', 'Gherkin']
CLIENT_TOOLS = ['ask_question', 'grep_search', 'view_file', 'run_terminal_command', 'codebase_search']
PATH_RX = re.compile(r'`((?:scripts|agents|mcp|runner-skill|projects/_template)/[^`\s]+)`')
MAX_OK, MAX_ERR = 200, 300


def frontmatter(text):
    m = re.match(r'^---\n(.*?)\n---\n', text, re.S)
    if not m:
        return None, text
    import yaml
    try:
        return yaml.safe_load(m.group(1)) or {}, text[m.end():]
    except Exception as e:  # noqa: BLE001
        return {'_error': str(e)}, text[m.end():]


def path_exists(p):
    p = p.split('#')[0].rstrip('.,:;)')
    if any(x in p for x in ('<', '{', '*', '…', '...')):
        return True
    p = re.split(r'\s', p)[0]
    return os.path.exists(os.path.join(ROOT, p)) or bool(glob.glob(os.path.join(ROOT, p + '*')))


def lint_skill(d, strict):
    out = []  # (level, pesan)
    f = os.path.join(d, 'SKILL.md'); name = os.path.basename(d.rstrip('/'))
    if not os.path.exists(f):
        return [('error', 'SKILL.md tidak ada')], False
    text = open(f, encoding='utf-8').read()
    fm, body = frontmatter(text)
    v1 = bool(fm and str((fm.get('metadata') or {}).get('authoring', '')) == 'v1')
    hard = 'error' if (strict or v1) else 'peringatan'
    if fm is None:
        out.append(('error', 'frontmatter YAML (--- … ---) tidak ada'))
        fm = {}
    if fm.get('_error'):
        out.append(('error', f"frontmatter tidak valid: {fm['_error']}"))
    if fm.get('name') != name:
        out.append(('error', f"name \"{fm.get('name')}\" ≠ nama folder \"{name}\""))
    if not re.match(r'^[a-z0-9-]{1,64}$', str(fm.get('name', ''))):
        out.append(('error', 'name harus huruf kecil/angka/tanda hubung, ≤64 karakter'))
    desc = str(fm.get('description') or '')
    if not desc.strip():
        out.append(('error', 'description kosong'))
    if len(desc) > 1024:
        out.append(('error', f'description {len(desc)} karakter (> 1.024)'))
    if re.search(r'<[A-Za-z/][^>]*>', desc):
        out.append(('error', 'description memuat tag <...>'))
    n = body.count('\n') + 1
    if n < 30 and not os.path.isdir(os.path.join(d, 'references')) or not re.search(r'(?m)^#{1,3} ', body):
        out.append(('error', f'isi hanya {n} baris / tanpa judul — kemungkinan terpotong'))
    if n > MAX_ERR:
        out.append((hard, f'isi {n} baris (> {MAX_ERR})'))
    elif n > MAX_OK:
        out.append(('peringatan', f'isi {n} baris (> {MAX_OK}; target router ≤{MAX_OK})'))
    files = [f] + sorted(glob.glob(os.path.join(d, 'references', '*.md')))
    for ff in files:
        rel = os.path.relpath(ff, d); t = open(ff, encoding='utf-8').read()
        for term in LEGACY:
            if term.lower() in t.lower():
                out.append((hard, f'{rel}: istilah lama "{term}"'))
        for tool in CLIENT_TOOLS:
            if re.search(r'\b' + re.escape(tool) + r'\b', t):
                out.append((hard, f'{rel}: nama tool klien lain "{tool}" — tulis niatnya'))
        if re.search(r'\bclaude/[\w.-]+\.md\b', t):
            out.append((hard, f'{rel}: merujuk dokumen Project claude/*.md (di luar repo)'))
        for p in sorted(set(PATH_RX.findall(t))):
            if not path_exists(p):
                out.append((hard, f'{rel}: rujukan `{p}` tidak ada di repo'))
    for ref in re.findall(r'`(references/[\w.-]+\.md)`', body):
        if not os.path.exists(os.path.join(d, ref)):
            out.append(('error', f'rujukan {ref} tidak ada'))
    return out, v1


def lint_decisions():
    f = os.path.join(ROOT, 'agents', 'shared', 'DECISIONS.md')
    out = []
    if not os.path.exists(f):
        return out
    for line in open(f, encoding='utf-8'):
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) >= 5 and re.match(r'^D-\d+', cells[0]) and cells[4].lower() == 'implemented':
            for p in PATH_RX.findall(cells[3]):
                if not path_exists(p):
                    out.append(('peringatan', f'{cells[0]} implemented tetapi `{p}` tidak ada'))
    return out


def main(a):
    strict = '--strict-all' in a; quiet = '--quiet' in a
    dirs = [x for x in a if not x.startswith('--')] or sorted(glob.glob(os.path.join(ROOT, 'agents', 'skills', '*/')))
    errs = warns = 0
    for d in dirs:
        res, v1 = lint_skill(d, strict)
        e = sum(1 for lv, _ in res if lv == 'error'); w = len(res) - e
        errs += e; warns += w
        tag = 'v1' if v1 else 'lama'
        if e or not quiet:
            print(f"{'GAGAL' if e else 'OK   '} {os.path.basename(d.rstrip('/')):<28} [{tag}] {e} error, {w} peringatan")
        for lv, msg in res:
            if lv == 'error' or not quiet:
                print(f'      {lv.upper() if lv == "error" else lv}: {msg}')
    dec = lint_decisions()
    for lv, msg in dec:
        print(f'      DECISIONS {lv}: {msg}')
    warns += len(dec)
    print(f'SKILL LINT: {errs} error, {warns} peringatan.')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
