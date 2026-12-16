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
print(f'\n{P[0]} PASS, {P[1]} FAIL'); sys.exit(1 if P[1] else 0)
