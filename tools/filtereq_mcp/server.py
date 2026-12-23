#!/usr/bin/env python3
"""Servidor MCP de FilterEQ (Filtros NOA).

Le da a Claude herramientas fijas para consultar y editar filterEQ_data.json
respetando las reglas de la base. No usa IA: solo lee y escribe el archivo.

Variables de entorno:
  FILTEREQ_REPO   carpeta del repositorio clonado (por defecto: la carpeta
                  donde esta este archivo, dos niveles arriba)
"""
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

REPO = Path(os.environ.get("FILTEREQ_REPO") or Path(__file__).resolve().parents[2])
DATA = REPO / "filterEQ_data.json"

mcp = FastMCP("filtereq")

# ----------------------------------------------------------------- utilidades
SEP = " / "
# marcas que repiten codigos entre registros de forma normal (no son duplicados)
MARCAS_LIBRES = {"OEM", "OTRAS", "OTROS"}
ALIAS_MARCA = {
    "HIFIFILTER": "HIFI", "HIFI_FILTER": "HIFI", "HIFI FILTER": "HIFI",
    "LUBERFINER": "LUBER FINER", "PRO FILTER": "PROFILTER", "PROFILT": "PROFILTER",
    "EMAFI": "EMAFI",
}


def n2(s: str) -> str:
    """Normaliza un codigo: sin espacios, guiones, puntos ni barras; mayusculas.
    El numero final entre parentesis de WIX/Mann cambia con el tiempo y no cuenta: WA11150 (10) = WA11150."""
    s = re.sub(r"(?<=[A-Za-z0-9])\s*\(\s*\d+\s*\)\s*$", "", str(s))
    return re.sub(r"[\s\-\./]", "", s).upper()


def nz(s: str) -> str:
    """Como n2 pero sin ceros a la izquierda tras el prefijo de letras (EF-0417 = EF417)."""
    return re.sub(r"^([A-Z]+)0+(?=\d)", r"\1", n2(s))


def norm_rosca(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "").lower().replace(",", ".").replace("*", "x"))


_ultima_sync = 0.0


def sincronizar() -> None:
    """Baja la ultima version publicada antes de trabajar (como mucho cada 30 s).
    No toca nada si hay cambios sin publicar; sin internet sigue con la copia local."""
    global _ultima_sync
    if time.time() - _ultima_sync < 30:
        return
    _ultima_sync = time.time()
    try:
        if not git("status", "--short", "filterEQ_data.json").stdout.strip():
            git("pull", "--ff-only", "-q", timeout=25)
    except (OSError, subprocess.SubprocessError):
        pass


def cargar() -> list:
    sincronizar()
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def guardar(d: list) -> None:
    txt = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    json.loads(txt)  # valida antes de escribir
    fd, tmp = tempfile.mkstemp(dir=str(REPO), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(txt)
    os.replace(tmp, DATA)


def codigos(valor: str) -> list:
    return [c.strip() for c in str(valor).split(SEP) if c.strip()]


def tokens_codigo(c: str) -> list:
    t = [n2(c)]
    for x in (c.replace(" ", "").upper(), nz(c)):
        if x and x not in t:
            t.append(x)
    return t


def tokens_registro(r: dict) -> set:
    """Tokens que producen hoy los codigos de un registro (para decidir cuales sobran)."""
    out = set()
    for v in r["b"].values():
        for c in codigos(v):
            out.update(tokens_codigo(c))
    return out


def agregar_tokens(r: dict, nuevos) -> None:
    q = [t for t in r.get("q", "").split("|") if t]
    for t in nuevos:
        if t and t not in q:
            q.append(t)
    r["q"] = "|".join(q)


def marca_valida(d: list, marca: str, nueva: bool):
    m = marca.strip().upper()
    m = ALIAS_MARCA.get(m, m)
    existentes = {k for r in d for k in r["b"]}
    if m in existentes:
        return m, None
    for k in existentes:
        if k.replace(" ", "") == m.replace(" ", ""):
            return k, None
    if nueva:
        return m, None
    cerca = sorted(k for k in existentes if k[:3] == m[:3])
    return None, f"La marca '{marca}' no existe en la base. Marcas parecidas: {cerca or 'ninguna'}. Si es una marca nueva, repetir con marca_nueva=True."


def formatear_codigo(marca: str, codigo: str) -> str:
    c = codigo.strip()
    if marca == "LANSS":
        # convencion de la app: sin guion y sin ceros a la izquierda (BL-2088 -> BL2088, EF-0417 -> EF417)
        m = re.match(r"^([A-Za-z]+)[\s\-]*0*(\d.*)$", c)
        if m:
            return (m.group(1) + m.group(2)).upper().replace(" ", "")
    return c


def principal(r: dict) -> str:
    if r.get("rc"):
        for k, v in r["b"].items():
            if r["rc"] in codigos(v):
                return f"{k} {r['rc']}"
        return r["rc"]
    for k in ("WIX", "MAXFIL", "EMAFI", "PROFILTER"):
        if k in r["b"]:
            return f"{k} {codigos(r['b'][k])[0]}"
    k = next(iter(r["b"]), "")
    return f"{k} {codigos(r['b'][k])[0]}" if k else "(vacio)"


def medidas_txt(r: dict) -> str:
    m = r.get("m") or {}
    partes = []
    for lab, key in ((m.get("l1"), "d1"), (m.get("l2"), "d2"), (m.get("l3"), "h")):
        if m.get(key):
            partes.append(f"{lab or key}: {m[key]}")
    return ", ".join(partes)


def resumen(d: list, i: int, largo: bool = False) -> str:
    r = d[i]
    marcas = "; ".join(f"{k} {v}" for k, v in r["b"].items())
    linea = f"#{i} {principal(r)}"
    if medidas_txt(r):
        linea += f" | {medidas_txt(r)}"
    if r.get("r"):
        linea += f" | rosca {r['r']}"
    t = (r.get("m") or {}).get("t")
    if t:
        linea += f" | {t}"
    if largo:
        linea += f"\n  marcas: {marcas}"
        if r.get("a"):
            linea += "\n  aplicaciones: " + " || ".join(re.sub(r"\s+", " ", a) for a in r["a"])
        if r.get("d"):
            linea += f"\n  descripcion: {r['d']}"
    else:
        linea += f" | {marcas[:160]}"
        if r.get("a"):
            linea += " | " + re.sub(r"\s+", " ", r["a"][0])[:70]
    return linea


def buscar_indices(d: list, codigo: str, marca: str = None) -> list:
    n = n2(codigo)
    z = nz(codigo)
    res = []
    for i, r in enumerate(d):
        for k, v in r["b"].items():
            if marca and k != marca:
                continue
            if any(n2(c) == n or nz(c) == z for c in codigos(v)):
                res.append(i)
                break
    return res


def resolver(d: list, ref):
    """ref: numero de registro (#) o cualquier codigo. Devuelve (indice, error)."""
    raw = str(ref).strip()
    s = raw.lstrip("#")
    if raw.startswith("#") and s.isdigit():
        return (int(s), None) if int(s) < len(d) else (None, f"No existe el registro #{s}.")
    if s.isdigit() and int(s) < len(d) and not buscar_indices(d, s):
        return int(s), None
    idx = buscar_indices(d, s)
    if len(idx) == 1:
        return idx[0], None
    if not idx:
        return None, f"No encontre ningun registro con '{ref}'."
    return None, f"'{ref}' esta en {len(idx)} registros; indicar el numero (#):\n" + "\n".join(resumen(d, i) for i in idx)


def duplicado_misma_marca(d: list, marca: str, codigo: str, excluir: int):
    if marca in MARCAS_LIBRES:
        return []
    return [i for i in buscar_indices(d, codigo, marca) if i != excluir]


# ------------------------------------------------------------------ consulta
@mcp.tool()
def buscar(texto: str, max_resultados: int = 15) -> str:
    """Busca registros por cualquier codigo (de cualquier marca), codigo OEM, o texto de aplicacion.
    Ignora guiones, espacios y mayusculas (EF-0417 = EF417)."""
    d = cargar()
    n, z = n2(texto), nz(texto)
    pts = {}
    for i, r in enumerate(d):
        p = 0
        for v in r["b"].values():
            for c in codigos(v):
                cn, cz = n2(c), nz(c)
                if cn == n or cz == z:
                    p = max(p, 4)
                elif len(n) >= 3 and (cn.startswith(n) or cz.startswith(z)):
                    p = max(p, 3)
                elif len(n) >= 3 and n in cn:
                    p = max(p, 2)
        if p == 0 and len(n) >= 4:
            blob = n2(" ".join(r.get("a") or []) + " " + (r.get("d") or ""))
            if n in blob:
                p = 1
        if p:
            pts[i] = p
    orden = sorted(pts, key=lambda i: (-pts[i], i))[:max_resultados]
    if not orden:
        return f"Sin resultados para '{texto}'."
    return f"{len(pts)} resultado(s) para '{texto}' (muestro {len(orden)}):\n" + "\n".join(resumen(d, i) for i in orden)


@mcp.tool()
def ver_registro(ref: str) -> str:
    """Muestra un registro completo. ref = numero (#) o cualquier codigo del registro."""
    d = cargar()
    i, err = resolver(d, ref)
    return err or resumen(d, i, largo=True)


@mcp.tool()
def buscar_por_medidas(medida1: float, altura: float, medida2: float = None, tolerancia: float = 3,
                       rosca: str = None, tipo: str = None, max_resultados: int = 20) -> str:
    """Busca registros por medidas en mm. medida1 = diametro exterior (o largo en paneles),
    altura = alto, medida2 = diametro interior/ancho (opcional). Opcional: rosca (ej '3/4x16', 'M20x1.5')
    y tipo (texto que aparezca en el tipo, ej 'aceite', 'panel')."""
    d = cargar()
    res = []
    for i, r in enumerate(d):
        m = r.get("m") or {}
        try:
            a = float(str(m.get("d1") or "").replace(",", "."))
            h = float(str(m.get("h") or "").replace(",", "."))
        except ValueError:
            continue
        dif = max(abs(a - medida1), abs(h - altura))
        if medida2 is not None:
            try:
                b = float(str(m.get("d2") or "").replace(",", "."))
                dif = max(dif, abs(b - medida2))
            except ValueError:
                continue
        if dif > tolerancia:
            continue
        if rosca and norm_rosca(rosca) not in norm_rosca(r.get("r")):
            continue
        if tipo and tipo.lower() not in ((m.get("t") or "") + " " + (r.get("d") or "")).lower():
            continue
        res.append((dif, i))
    res.sort()
    if not res:
        return "Sin registros dentro de esa tolerancia."
    return f"{len(res)} registro(s) (muestro {min(len(res), max_resultados)}), ordenados por diferencia maxima:\n" + "\n".join(
        f"[±{dif:g} mm] " + resumen(d, i) for dif, i in res[:max_resultados])


@mcp.tool()
def buscar_duplicados(marca: str = None, max_resultados: int = 40) -> str:
    """Lista codigos que aparecen en mas de un registro dentro de la misma marca (posibles errores).
    Sin marca: revisa todas salvo OEM/OTRAS/OTROS."""
    d = cargar()
    seen = {}
    for i, r in enumerate(d):
        for k, v in r["b"].items():
            if k in MARCAS_LIBRES or (marca and k != marca.upper()):
                continue
            for c in codigos(v):
                seen.setdefault((k, nz(c)), []).append((i, c))
    dup = {k: v for k, v in seen.items() if len({i for i, _ in v}) > 1}
    if not dup:
        return "No hay codigos repetidos."
    out = [f"{len(dup)} codigo(s) repetido(s) (muestro {min(len(dup), max_resultados)}):"]
    for (k, _), v in list(dup.items())[:max_resultados]:
        out.append(f"{k} {v[0][1]}: registros " + ", ".join(f"#{i}" for i, _ in v))
    return "\n".join(out)


# ------------------------------------------------------------------- edicion
def _agregar(d, i, m, codigo, reemplaza_a=None, forzar=False):
    """Agrega en memoria. Devuelve (ok, mensaje)."""
    c = formatear_codigo(m, codigo)
    r = d[i]
    otros = duplicado_misma_marca(d, m, c, i)
    if otros and not forzar:
        return False, (f"NO agregado: {m} {c} ya esta en otro(s) registro(s):\n" + "\n".join(resumen(d, j) for j in otros) +
                       "\nSi igual corresponde, repetir con forzar=True (o usar mover_codigo).")
    actuales = codigos(r["b"].get(m, ""))
    if any(nz(x) == nz(c) for x in actuales):
        return False, f"Sin cambios: {m} {c} ya estaba en #{i}."
    if m == "WIX" and reemplaza_a:
        lista = [c] + [x for x in actuales if nz(x) != nz(c)]
        if not any(nz(x) == nz(reemplaza_a) for x in lista):
            lista.append(reemplaza_a)
        toks = tokens_codigo(c) + tokens_codigo(reemplaza_a)
    else:
        lista = actuales + [c]
        toks = tokens_codigo(c)
    r["b"][m] = SEP.join(lista)
    agregar_tokens(r, toks)
    aviso = f" Aviso: tambien esta en {[f'#{j}' for j in otros]} (forzado)." if otros else ""
    return True, f"{m} {r['b'][m]} en #{i}.{aviso}"


def _quitar(d, i, m, codigo):
    """Quita en memoria. Devuelve (ok, mensaje, codigo_real)."""
    r = d[i]
    antes = codigos(r["b"].get(m, ""))
    real = next((x for x in antes if nz(x) == nz(codigo)), None)
    if not real:
        return False, f"{m} {codigo} no esta en #{i}. Codigos de {m} ahi: {antes or 'ninguno'}.", None
    nuevos = [x for x in antes if x != real]
    if not nuevos and len(r["b"]) == 1:
        return False, f"NO quitado: #{i} quedaria sin ningun codigo.", real
    if nuevos:
        r["b"][m] = SEP.join(nuevos)
    else:
        del r["b"][m]
    sobran = set(tokens_codigo(real)) - tokens_registro(r)
    r["q"] = "|".join(t for t in r.get("q", "").split("|") if t and t not in sobran)
    aviso = ""
    if r.get("rc") and nz(r["rc"]) == nz(real):
        aviso = f" Aviso: {real} era el codigo principal (rc) del registro; revisar."
    return True, f"quitado {m} {real} de #{i}.{aviso}", real


@mcp.tool()
def agregar_codigo(ref: str, marca: str, codigo: str, reemplaza_a: str = None,
                   forzar: bool = False, marca_nueva: bool = False) -> str:
    """Agrega un codigo de una marca a un registro (ref = # o codigo del registro).
    - LANSS se guarda sin guion ni ceros a la izquierda (BL-2088 -> BL2088).
    - WIX con reemplaza_a: el codigo nuevo va primero y el anterior queda despues ('WL7171 / 51334').
    - Si el mismo codigo ya esta en OTRO registro de la misma marca, no lo agrega salvo forzar=True."""
    d = cargar()
    i, err = resolver(d, ref)
    if err:
        return err
    m, err = marca_valida(d, marca, marca_nueva)
    if err:
        return err
    ok, msg = _agregar(d, i, m, codigo, reemplaza_a, forzar)
    if not ok:
        return msg
    guardar(d)
    return f"Listo: {msg}\n" + resumen(d, i)


@mcp.tool()
def quitar_codigo(ref: str, marca: str, codigo: str) -> str:
    """Quita un codigo de una marca de un registro (si era el unico de esa marca, saca la marca)."""
    d = cargar()
    i, err = resolver(d, ref)
    if err:
        return err
    m, err = marca_valida(d, marca, False)
    if err:
        return err
    ok, msg, _ = _quitar(d, i, m, codigo)
    if not ok:
        return msg
    guardar(d)
    return f"Listo: {msg}\n" + resumen(d, i)


@mcp.tool()
def mover_codigo(desde: str, hacia: str, marca: str, codigo: str, forzar: bool = False) -> str:
    """Mueve un codigo de un registro a otro (desde / hacia = # o un codigo de cada registro).
    Todo o nada: si algo falla, no cambia nada."""
    d = cargar()
    i, err = resolver(d, desde)
    if err:
        return err
    j, err = resolver(d, hacia)
    if err:
        return err
    if i == j:
        return "Origen y destino son el mismo registro."
    m, err = marca_valida(d, marca, False)
    if err:
        return err
    ok, msg1, real = _quitar(d, i, m, codigo)
    if not ok:
        return msg1
    ok, msg2 = _agregar(d, j, m, real, forzar=forzar)
    if not ok:
        return msg2  # no se guardo nada
    guardar(d)
    return f"Movido {m} {real}: #{i} -> #{j}\n{msg1}\n{msg2}\n" + resumen(d, i) + "\n" + resumen(d, j)


def _num(x):
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(x or ""))
    return float(m.group(1).replace(",", ".")) if m else None


def _rosca_cmp(x) -> str:
    return re.sub(r"^m(?=\d)", "", norm_rosca(x).replace("-", "x").replace('"', "")).replace("nan", "")


@mcp.tool()
def unificar_registros(principal: str, otro: str, confirmar: bool = False, forzar: bool = False) -> str:
    """Une dos registros que son el MISMO filtro: pasa todo lo de 'otro' a 'principal' y borra 'otro'.
    principal / otro = # o un codigo que este solo en ese registro.
    Sin confirmar muestra como quedaria y las diferencias, sin cambiar nada: mostrarselo a la persona
    y repetir con confirmar=True solo si esta de acuerdo. Si medidas o rosca no coinciden, o no comparten
    ningun codigo, pueden ser filtros distintos: no une salvo forzar=True.
    Al unir, los # de los registros siguientes bajan uno."""
    d = cargar()
    i, err = resolver(d, principal)
    if err:
        return err
    j, err = resolver(d, otro)
    if err:
        return err
    if i == j:
        return "Los dos son el mismo registro."
    a, b = d[i], d[j]
    ma, mb = a.get("m") or {}, b.get("m") or {}
    dudas = []
    for k, nom in (("d1", "diam. ext./largo"), ("d2", "diam. int./ancho"), ("h", "alto")):
        x, y = _num(ma.get(k)), _num(mb.get(k))
        if x is not None and y is not None and abs(x - y) > 3:
            dudas.append(f"{nom}: {ma[k]} contra {mb[k]}")
    ra, rb = _rosca_cmp(a.get("r")), _rosca_cmp(b.get("r"))
    if ra and rb and ra != rb:
        dudas.append(f"rosca: {a['r']} contra {b['r']}")
    comunes = {(k, nz(c)) for k, v in a["b"].items() for c in codigos(v)} & \
              {(k, nz(c)) for k, v in b["b"].items() for c in codigos(v)}
    if not comunes:
        dudas.append("no comparten ningun codigo")

    nuevo = json.loads(json.dumps(a))
    for k, v in b["b"].items():
        lista = codigos(nuevo["b"].get(k, ""))
        for c in codigos(v):
            if not any(nz(c) == nz(x) for x in lista):
                lista.append(c)
        nuevo["b"][k] = SEP.join(lista)
    apps = list(a.get("a") or [])
    vistas = {n2(x) for x in apps}
    for x in b.get("a") or []:
        if n2(x) not in vistas:
            apps.append(x)
            vistas.add(n2(x))
    nuevo["a"] = apps
    if not nuevo.get("d"):
        nuevo["d"] = b.get("d", "")
    if mb and not any(ma.get(k) for k in ("d1", "d2", "h")):
        nuevo["m"] = {**mb, "t": ma.get("t") or mb.get("t", "")}
    elif mb and (ma.get("l1"), ma.get("l2")) == (mb.get("l1"), mb.get("l2")):
        for k in ("d1", "d2", "h", "t"):
            if not ma.get(k) and mb.get(k):
                nuevo["m"][k] = mb[k]
    if not ra and rb:
        nuevo["r"] = b["r"]
    if not nuevo.get("rc") and b.get("rc") and "WIX" not in a["b"]:
        nuevo["rc"] = b["rc"]
    mn = nuevo.get("m") or {}
    descartadas = {str(mb.get(k)) for k in ("d1", "d2", "h") if mb.get(k)} - {str(mn.get(k)) for k in ("d1", "d2", "h")}
    agregar_tokens(nuevo, [t for v in nuevo["b"].values() for c in codigos(v) for t in tokens_codigo(c)])
    agregar_tokens(nuevo, [t for t in b.get("q", "").split("|") if t not in descartadas])
    agregar_tokens(nuevo, [str(mn[k]) for k in ("d1", "d2", "h") if mn.get(k)])

    aviso = ("\nATENCION, pueden ser filtros distintos: " + "; ".join(dudas) + ".") if dudas else ""
    if dudas and not forzar:
        return ("NO unificado." + aviso + "\nVerificar en catalogo. Si igual son el mismo filtro, repetir con forzar=True.\n" +
                resumen(d, i, True) + "\n" + resumen(d, j, True))
    if not confirmar:
        return (f"VISTA PREVIA (no se cambio nada){aviso}\nQuedaria:\n" + resumen([nuevo], 0, True).replace("#0", f"#{i}", 1) +
                f"\nSe borraria: " + resumen(d, j) + "\nPara hacerlo, repetir con confirmar=True.")
    d[i] = nuevo
    del d[j]
    guardar(d)
    pos = i - 1 if j < i else i
    return f"Unificado: #{j} paso a formar parte de este registro ({len(d)} registros en total).{aviso}\n" + resumen(d, pos, True)


@mcp.tool()
def fijar_campo(ref: str, campo: str, valor: str) -> str:
    """Cambia un dato de un registro. campo: 'd1' (diam. ext./largo), 'd2' (diam. int./ancho), 'h' (alto),
    'rosca', 'descripcion' o 'tipo'. Para borrar, valor vacio."""
    d = cargar()
    i, err = resolver(d, ref)
    if err:
        return err
    r = d[i]
    c = campo.strip().lower()
    if c in ("d1", "d2", "h", "tipo"):
        m = r.setdefault("m", {"l1": "Diám. Ext.", "l2": "Diám. Int.", "l3": "Alto", "d1": "", "d2": "", "h": "", "t": ""})
        key = "t" if c == "tipo" else c
        viejo = m.get(key, "")
        m[key] = valor.strip()
        if key != "t":
            q = [t for t in r.get("q", "").split("|") if t and t != viejo]
            r["q"] = "|".join(q)
            if valor.strip():
                agregar_tokens(r, [valor.strip()])
    elif c == "rosca":
        viejo = r.get("r", "")
        if valor.strip():
            r["r"] = valor.strip()
        else:
            r.pop("r", None)
        q = [t for t in r.get("q", "").split("|") if t and t != norm_rosca(viejo).upper()]
        r["q"] = "|".join(q)
        if valor.strip():
            agregar_tokens(r, [norm_rosca(valor).upper()])
    elif c == "descripcion":
        r["d"] = valor.strip()
    else:
        return "campo debe ser: d1, d2, h, rosca, descripcion o tipo."
    guardar(d)
    return f"Listo: {campo} de #{i} = '{valor}'.\n" + resumen(d, i, largo=True)


@mcp.tool()
def agregar_aplicacion(ref: str, texto: str, reemplazar: bool = False) -> str:
    """Agrega una aplicacion/vehiculo a un registro (se ve debajo del filtro). reemplazar=True deja solo esta."""
    d = cargar()
    i, err = resolver(d, ref)
    if err:
        return err
    r = d[i]
    t = re.sub(r"\s+", " ", texto).strip()
    r["a"] = [t] if reemplazar else list(r.get("a") or []) + ([t] if t not in (r.get("a") or []) else [])
    agregar_tokens(r, [w for w in re.sub(r"[^\w/>]+", " ", t).upper().split() if len(w) > 2])
    guardar(d)
    return f"Listo: aplicaciones de #{i}:\n" + resumen(d, i, largo=True)


@mcp.tool()
def crear_registro(marca: str, codigo: str, tipo: str = "", medida1: str = "", medida2: str = "",
                   altura: str = "", rosca: str = "", aplicacion: str = "", descripcion: str = "",
                   forzar: bool = False, marca_nueva: bool = False) -> str:
    """Crea un registro nuevo con un primer codigo. Si ese codigo ya existe en la misma marca, no lo crea
    salvo forzar=True. Luego usar agregar_codigo para sumarle equivalencias."""
    d = cargar()
    m, err = marca_valida(d, marca, marca_nueva)
    if err:
        return err
    c = formatear_codigo(m, codigo)
    otros = duplicado_misma_marca(d, m, c, -1)
    if otros and not forzar:
        return f"NO creado: {m} {c} ya existe:\n" + "\n".join(resumen(d, j) for j in otros)
    r = {"b": {m: c}, "a": [re.sub(r"\s+", " ", aplicacion).strip()] if aplicacion.strip() else [],
         "d": descripcion.strip(), "s": "",
         "m": {"l1": "Diám. Ext.", "l2": "Diám. Int.", "l3": "Alto", "d1": medida1.strip(),
               "d2": medida2.strip(), "h": altura.strip(), "t": tipo.strip()}, "q": ""}
    if rosca.strip():
        r["r"] = rosca.strip()
    toks = tokens_codigo(c) + [x.strip() for x in (medida1, medida2, altura) if x.strip()]
    if rosca.strip():
        toks.append(norm_rosca(rosca).upper())
    toks += [w for w in re.sub(r"[^\w/>]+", " ", aplicacion).upper().split() if len(w) > 2]
    agregar_tokens(r, toks)
    d.append(r)
    guardar(d)
    return f"Creado #{len(d) - 1}:\n" + resumen(d, len(d) - 1, largo=True)


# ------------------------------------------------------------------ publicar
def git(*args, timeout=None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], timeout=timeout, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


@mcp.tool()
def estado() -> str:
    """Cantidad de registros y si hay cambios sin publicar."""
    d = cargar()
    s = git("status", "--short", "filterEQ_data.json").stdout.strip()
    return f"{len(d)} registros. " + ("Cambios SIN publicar en filterEQ_data.json (usar publicar)." if s else "Todo publicado.")


@mcp.tool()
def publicar(mensaje: str) -> str:
    """Valida el JSON, hace commit y push a main (GitHub Pages se actualiza en 1-2 minutos)."""
    try:
        d = cargar()
    except Exception as e:  # noqa: BLE001
        return f"NO publicado: el JSON es invalido ({e})."
    if not git("status", "--short", "filterEQ_data.json").stdout.strip():
        return "No hay cambios para publicar."
    git("pull", "--ff-only", "-q")
    a = git("add", "filterEQ_data.json")
    c = git("commit", "-q", "-m", mensaje)
    if c.returncode:
        return f"NO publicado (commit): {c.stderr or c.stdout}"
    p = git("push", "origin", "main")
    if p.returncode:
        return f"Commit hecho pero el push fallo: {p.stderr}"
    return f"Publicado ({len(d)} registros): {mensaje}. Se ve en la pagina en 1-2 minutos."


@mcp.tool()
def descartar_cambios(confirmar: bool = False) -> str:
    """Descarta TODOS los cambios sin publicar de filterEQ_data.json (vuelve a la ultima version publicada)."""
    if not confirmar:
        return "Esto borra los cambios sin publicar. Repetir con confirmar=True."
    r = git("checkout", "--", "filterEQ_data.json")
    return "Cambios descartados." if r.returncode == 0 else f"Error: {r.stderr}"


if __name__ == "__main__":
    mcp.run()
