#!/usr/bin/env python3
"""Arma filterEQ_lista.json desde la lista exportada de Pracsys (.xlsx).
Uso: python3 tools/lista_codigos.py LISTA.xlsx
Solo lee codigo y marca: NUNCA guarda costos ni proveedores (la pagina es publica).
  fuera: codigos de las marcas propias que estan en FilterEQ pero no en la lista
  mas:   codigos en lista de otras marcas, solo para filtros sin ningun codigo propio en lista"""
import collections, json, re, sys
from pathlib import Path
import openpyxl
RAIZ = Path(__file__).resolve().parents[1]
PROPIAS = {'WIX': 'WIX', 'EMAFI': 'EMAFI', 'MAXFIL': 'MAXFIL', 'PROFILTER': 'PRO FILTER', 'FARO': 'FARO'}
# Mann no se destaca por pedido de Filtros NOA (dic 2026), aunque este en la lista
OTRAS = {'DONALDSON': 'DONALDSON', 'FLEETGUARD': 'FLEETGUARD', 'MARENO': 'MARENO',
         'RUTAFIL': 'RUTAFIL', 'PICBORG': 'PICBORG', 'HENGST': 'HENGST', 'RACOR': 'RACOR PARKER'}
def n(s): return re.sub(r'[\s\-./]', '', re.sub(r'(?<=\w)\s*\(\s*\d+\s*\)\s*$', '', str(s))).upper()
hoja = openpyxl.load_workbook(sys.argv[1], data_only=True, read_only=True).worksheets[0]
filas = hoja.iter_rows(values_only=True); cab = [str(x).strip() for x in next(filas)]
ic, im = cab.index('Cód art prov'), cab.index('Marca')
L = collections.defaultdict(set)
for r in filas:
    if r[ic]: L[str(r[im]).strip().upper()].add(n(r[ic]))
for m in PROPIAS.values(): assert len(L[m]) > 100, f'La marca {m} no aparece en la lista'
fuera, mas = collections.defaultdict(set), collections.defaultdict(set)
for r in json.load(open(RAIZ / 'filterEQ_data.json', encoding='utf-8')):
    cod = lambda b: [n(c) for c in r['b'].get(b, '').split(' / ') if c.strip()]
    hay = False
    for b, m in PROPIAS.items():
        for c in cod(b):
            if c in L[m]: hay = True
            else: fuera[b].add(c)
    if not hay:
        for b, m in OTRAS.items(): mas[b] |= {c for c in cod(b) if c in L[m]}
o = {'fuera': {b: sorted(v) for b, v in fuera.items()}, 'mas': {b: sorted(v) for b, v in mas.items() if v}}
json.dump(o, open(RAIZ / 'filterEQ_lista.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print({b: len(v) for b, v in o['fuera'].items()}, o['mas'])
