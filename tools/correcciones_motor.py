#!/usr/bin/env python3
"""Correcciones de Filtros NOA sobre filterEQ_motor.json (los catalogos a veces estan mal).
Correr SIEMPRE despues de regenerar el archivo. Se puede repetir sin problema."""
import json, re
from pathlib import Path
P = Path(__file__).resolve().parents[1] / 'filterEQ_motor.json'
m = json.loads(P.read_text(encoding='utf-8'))
cambios = []
HILUX = re.compile(r'^hilux', re.I)
MAH247 = {'MAH247', 'MAH247N', 'MHC647', 'X:WP9290', 'X:WP24483', 'M:CU1919', 'M:CUK1919', 'W:AKX1965', 'W:AKX1965/C', 'W:AKX1965C'}
def ini(a): x = re.match(r'(\d{4})', a); return int(x[1]) if x else 0
def fin(a): x = re.search(r'→ ?(\d{4})$', a); return int(x[1]) if x else 9999
for k in list(m):
    nuevas = []
    for f in m[k]:
        f = list(f)
        if f[0].upper() == 'TOYOTA' and HILUX.match(f[1]):
            a, t = f[3], f[2].lower().replace(',', '.')
            # Hilux 2.5 y 3.0 turbodiesel: 2005 a 2015
            if ini(a) >= 2005 and fin(a) == 9999 and re.search(r'\b(2\.5|2500|3\.0)', t):
                f[3] = f'{ini(a)} → 2015'
            # MAH 247 / WP9290: solo Hilux 2005 a 2015 (la 2015 en adelante lleva MAH 337)
            if k in MAH247:
                if ini(a) < 2005 or ini(a) >= 2015:
                    cambios.append((k, 'quita', f)); continue
                if fin(f[3]) == 9999: f[3] = f'{ini(a)} → 2015'
            if f[3] != a: cambios.append((k, a, f))
        if f not in nuevas: nuevas.append(f)
    m[k] = nuevas
P.write_text(json.dumps(m, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
for c in cambios: print(*c)
print(len(cambios), 'correcciones')
