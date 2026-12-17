#!/usr/bin/env python3
"""Selftest qa_guard_scan: pencocokan nilai rahasia (token utuh vs substring) & penyaringan peringatan data TC generik."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import qa_guard_scan as G  # noqa: E402
P = [0, 0]
def ok(c, m):
    P[0 if c else 1] += 1; print(('PASS  ' if c else 'FAIL  ') + m)
m = dict((v, f) for v, f in G.secret_matchers({'770011', 'Rahasia-Panjang-99', 'abc12'}))
ok(not m['770011']('nomor contoh 087700117890'), 'rahasia 6 digit di dalam nomor dummy -> tidak dianggap bocor')
ok(m['770011']('PIN 770011 dipakai'), 'rahasia 6 digit berdiri sendiri -> tertangkap')
ok(m['770011']('pin="770011"'), 'rahasia 6 digit dalam kutip -> tertangkap')
ok(m['Rahasia-Panjang-99']('x=Rahasia-Panjang-99abc'), 'rahasia panjang tetap substring')
ok(not m['abc12']('xabc123'), 'rahasia pendek alfanumerik -> token utuh')
gen = {'simpan', 'gagal menyimpan'}
f = G.filter_testdata({'Simpan', 'Gagal Menyimpan', 'Status', 'Andi Uji Coba', 'Template Official'}, gen)
ok('Simpan' not in f and 'Gagal Menyimpan' not in f, 'istilah UI generik tidak diperingatkan')
ok('Status' not in f, 'satu kata < 8 karakter tidak diperingatkan')
ok({'Andi Uji Coba', 'Template Official'} <= f, 'nama/label khas tetap diperingatkan')
ok(len(G.read_generic_terms()) > 20, 'daftar istilah generik terbaca')
import tempfile  # noqa: E402
_tmp = tempfile.mkdtemp(prefix='qa-guard-'); os.makedirs(os.path.join(_tmp, 'projects', 'tokoku', ), exist_ok=True)
os.makedirs(os.path.join(_tmp, 'projects', '_template'), exist_ok=True)
open(os.path.join(_tmp, 'projects', 'tokoku', 'project.yaml'), 'w').write(
    'alias: APP_T\nslug: tokoku\ndisplay_name: Tokoku Seller\ndetect_keywords: [tokoku seller, keranjang, id.tokoku.app, saldo]\n'
    'surfaces:\n  web-main: { platform: web, live_app: seller-dev-tokoku }\n')
open(os.path.join(_tmp, 'projects', '_template', 'project.yaml'), 'w').write('slug: <nama>\ndisplay_name: <Nama Produk>\n')
_root = G.ROOT; G.ROOT = _tmp
ids = G.read_project_identity(); G.ROOT = _root
ok({'tokoku', 'tokoku seller', 'id.tokoku.app', 'seller-dev-tokoku'} <= set(ids), f'identitas project dari project.yaml terbaca ({ids})')
ok('keranjang' not in ids and 'saldo' not in ids and 'seller' not in ids, 'kata kunci umum tidak dianggap identitas')
ok(not any('<' in x for x in ids), 'project _template dilewati')
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
