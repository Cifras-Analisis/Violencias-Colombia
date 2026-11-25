# -*- coding: utf-8 -*-
"""
Cubo de población municipal del DANE por año, municipio, sexo, tramo de edad y área.

Se construye desde las edades SIMPLES (0..100) de los anexos del DANE, así que los
tramos de edad se pueden recortar exactamente igual que los del INMLCF y las tasas
quedan bien alineadas. Solo lectura sobre los archivos originales.

Salida: salida/poblacion.json
"""
import json
import os
import re
import sys
import unicodedata

import openpyxl

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")

ANIOS = list(range(2010, 2027))
IDX_ANIO = {a: i for i, a in enumerate(ANIOS)}

# Tramos quinquenales del INMLCF (cortes en 15-17 y 18-19, no en 15-19).
TRAMOS_QUIN = [
    (0, 4), (5, 9), (10, 14), (15, 17), (18, 19), (20, 24), (25, 29), (30, 34),
    (35, 39), (40, 44), (45, 49), (50, 54), (55, 59), (60, 64), (65, 69),
    (70, 74), (75, 79), (80, 100),
]
ETIQ_QUIN = [
    "(00 a 04)", "(05 a 09)", "(10 a 14)", "(15 a 17)", "(18 a 19)", "(20 a 24)",
    "(25 a 29)", "(30 a 34)", "(35 a 39)", "(40 a 44)", "(45 a 49)", "(50 a 54)",
    "(55 a 59)", "(60 a 64)", "(65 a 69)", "(70 a 74)", "(75 a 79)", "(80 y más)",
]

# Tramos "judiciales" del INMLCF: parten en 14 y en 28 para que la definición legal
# de juventud (14 a 28, Ley 1622 de 2013) salga exacta sin recodificar edades.
TRAMOS_JUD = [
    (0, 4), (5, 9), (10, 13), (14, 17), (18, 19), (20, 24), (25, 28), (29, 34),
    (35, 39), (40, 44), (45, 49), (50, 54), (55, 59), (60, 64), (65, 69),
    (70, 74), (75, 79), (80, 100),
]
ETIQ_JUD = [
    "(00 a 04)", "(05 a 09)", "(10 a 13)", "(14 a 17)", "(18 a 19)", "(20 a 24)",
    "(25 a 28)", "(29 a 34)", "(35 a 39)", "(40 a 44)", "(45 a 49)", "(50 a 54)",
    "(55 a 59)", "(60 a 64)", "(65 a 69)", "(70 a 74)", "(75 a 79)", "(80 y más)",
]

# Tramos de edad con que la Fiscalía publica sus procesados: 14-17, 18-26, 27-59 y
# 60+. Se recortan exactos desde las edades simples para que la tasa de procesados
# por 100.000 habitantes use el mismo grupo del numerador y del denominador.
TRAMOS_FGN = [
    (0, 4), (5, 9), (10, 13), (14, 17), (18, 26), (27, 59), (60, 100),
]
ETIQ_FGN = [
    "(00 a 04)", "(05 a 09)", "(10 a 13)", "(14 a 17)", "(18 a 26)", "(27 a 59)",
    "(60 y más)",
]

# Tramos del PARD (ICBF): 0-5, 6-11, 12-17 y 18+. Se recortan exactos desde las
# edades simples para que la tasa de procesos por 100.000 NNA use el mismo grupo
# del numerador y del denominador (antes se aproximaba con los bins judiciales).
TRAMOS_PARD = [
    (0, 5), (6, 11), (12, 17), (18, 100),
]
ETIQ_PARD = [
    "(00 a 05)", "(06 a 11)", "(12 a 17)", "(18 y más)",
]

# Rangos del RNMC de la Policía (traslados por protección, art. 155 de la Ley 1801):
# 14-18, 19-29, 30-59 y 60+. Se recortan exactos para que la tasa de traslados de
# cada rango use el mismo grupo de edad en el numerador y en el denominador.
TRAMOS_RNMC = [
    (0, 13), (14, 18), (19, 29), (30, 59), (60, 100),
]
ETIQ_RNMC = [
    "(00 a 13)", "(14 a 18)", "(19 a 29)", "(30 a 59)", "(60 y más)",
]

# Todos los esquemas deedad que se pre-agregan, con sus tramos y sus rótulos.
ESQUEMAS = {
    "quinquenal": (TRAMOS_QUIN, ETIQ_QUIN),
    "judicial": (TRAMOS_JUD, ETIQ_JUD),
    "fgn": (TRAMOS_FGN, ETIQ_FGN),
    "pard": (TRAMOS_PARD, ETIQ_PARD),
    "rnmc": (TRAMOS_RNMC, ETIQ_RNMC),
}

N_EDAD = 18
N_SEXO = 2   # 0 Hombre, 1 Mujer
N_AREA = 2   # 0 Cabecera, 1 Centros poblados y rural disperso

ARCHIVOS = [
    "DANE_MUN_AreaSexoEdad-2005-2017.xlsx",
    "DANE_MUN_AreaSexoEdad-2018-2042.xlsx",
]


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def indice_area(valor):
    n = norm(valor)
    if n.startswith("cabecera"):
        return 0
    if "centros poblados" in n or "rural" in n:
        return 1
    return None  # "Total" y cualquier otra cosa: se ignora, se recalcula sumando


def mapa_edad(tramos):
    """edad simple (0..100) -> índice de tramo."""
    m = {}
    for i, (lo, hi) in enumerate(tramos):
        for e in range(lo, hi + 1):
            m[e] = i
    return m


# Cubre las dos grafías del DANE («Hombres_84», «Hombres 84 años») y también el
# grupo abierto del final, que cada anexo cierra en una edad distinta
# («Hombres_85 y más», «Hombres 100 años y más»). Sin esa última pieza el tramo
# de 80 y más quedaría incompleto.
RE_EDAD = re.compile(r"^(hombres|mujeres)[ _]+(\d+)(?: anos?)?(\s*y mas)?$")


def localizar_encabezado(ws):
    """Devuelve (fila_datos, cols_meta, pos_sexo_edad).

    Los dos anexos del DANE no traen el mismo encabezado: el de 2005-2017 tiene una
    sola fila con columnas «Hombres_0», y el de 2018-2042 tiene dos filas (grupos
    combinados arriba) y rotula «Hombres 0 años». Se admiten ambos.
    """
    filas = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        filas.append(row)
        if i > 40:
            break

    for i, row in enumerate(filas):
        vals = [norm(v) if v is not None else "" for v in row[:8]]
        if "dpmp" in vals and "ano" in vals:
            meta = {norm(v): j for j, v in enumerate(row) if v is not None}
            # las edades pueden estar en esta misma fila o en la siguiente
            for cand in (row, filas[i + 1] if i + 1 < len(filas) else ()):
                pos = []
                for j, v in enumerate(cand):
                    if v is None:
                        continue
                    m = RE_EDAD.match(norm(v))
                    if m:
                        pos.append((j, 0 if m.group(1) == "hombres" else 1, int(m.group(2))))
                if pos:
                    ultima = max(i, i + 1 if cand is not row else i)
                    return ultima, meta, pos
            raise SystemExit("encabezado hallado pero sin columnas de edad")
        if i > 40:
            break
    raise SystemExit("no se encontró el encabezado")


def columnas_codigo_y_nombre(ws, fila_enc, cols):
    """El DANE rotula DPMP y MPIO de forma inconsistente entre anexos: en unos el
    código va en MPIO y el nombre en DPMP. Se decide por contenido, no por rótulo:
    la columna del código es la que trae valores de 5 dígitos."""
    cand = [cols[k] for k in ("dpmp", "mpio") if k in cols]
    muestra = {j: [] for j in cand}
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i <= fila_enc:
            continue
        for j in cand:
            if row[j] is not None:
                muestra[j].append(str(row[j]).strip().replace(",", ""))
        if i > fila_enc + 20:
            break
    for j in cand:
        vals = muestra[j]
        if vals and all(v.isdigit() and len(v) <= 5 for v in vals):
            otra = [k for k in cand if k != j]
            return j, (otra[0] if otra else j)
    raise SystemExit("no se pudo identificar la columna del código de municipio")


def procesar(path, acum, municipios, nombres, mapas):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[-1]]
    fila_enc, cols, pos_sexo_edad = localizar_encabezado(ws)

    c_dpmp, c_mpio = columnas_codigo_y_nombre(ws, fila_enc, cols)
    print("   columna código:", c_dpmp, "| nombre:", c_mpio,
          "| columnas de edad:", len(pos_sexo_edad), flush=True)
    c_dpnom = cols["dpnom"]
    c_anio = cols["ano"]
    c_area = cols["area geografica"]

    leidas = 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i <= fila_enc:
            continue
        cod = row[c_dpmp]
        if cod is None:
            continue
        # el año viene como número en un anexo y como texto en el otro
        try:
            anio = int(str(row[c_anio]).strip().replace(",", ""))
        except (TypeError, ValueError):
            continue
        ai = IDX_ANIO.get(anio)
        if ai is None:
            continue
        ar = indice_area(row[c_area])
        if ar is None:
            continue

        cod = str(cod).strip().replace(",", "").zfill(5)
        if cod not in municipios:
            municipios[cod] = len(municipios)
            nombres[cod] = (str(row[c_mpio]).strip(), str(row[c_dpnom]).strip())
        mi = municipios[cod]

        for j, sexo, edad in pos_sexo_edad:
            v = row[j]
            if not v:
                continue
            if not isinstance(v, (int, float)):
                try:
                    v = int(str(v).strip().replace(",", ""))
                except ValueError:
                    continue
            for esquema, mapa in mapas.items():
                ei = mapa.get(edad)
                if ei is None:
                    continue
                acum[esquema][(ai, mi, sexo, ei, ar)] = (
                    acum[esquema].get((ai, mi, sexo, ei, ar), 0) + int(v)
                )
        leidas += 1
        if leidas % 5000 == 0:
            print("   filas:", leidas, flush=True)
    wb.close()
    return leidas


def main():
    mapas = {k: mapa_edad(t) for k, (t, _e) in ESQUEMAS.items()}
    acum = {k: {} for k in mapas}
    municipios, nombres = {}, {}

    for nombre in ARCHIVOS:
        path = os.path.join(EXTRA, nombre)
        if not os.path.exists(path):
            print("  !! falta:", nombre)
            continue
        print("Leyendo", nombre, "...", flush=True)
        n = procesar(path, acum, municipios, nombres, mapas)
        print("   filas útiles:", n, flush=True)

    codigos = sorted(municipios, key=lambda c: municipios[c])
    n_mpio = len(codigos)
    print("municipios:", n_mpio)

    salida = {
        "anios": ANIOS,
        "municipios": codigos,
        "nombres": [nombres[c][0] for c in codigos],
        "departamentos": [nombres[c][1] for c in codigos],
        "esquemas": {k: e for k, (_t, e) in ESQUEMAS.items()},
        "forma": [len(ANIOS), n_mpio, N_SEXO, N_EDAD, N_AREA],
        "formas": {k: [len(ANIOS), n_mpio, N_SEXO, len(t), N_AREA]
                   for k, (t, _e) in ESQUEMAS.items()},
        "datos": {},
    }

    # Arreglo denso: [anio][mpio][sexo][edad][area]
    for esquema in mapas:
        n_edad = len(ESQUEMAS[esquema][0])
        total = len(ANIOS) * n_mpio * N_SEXO * n_edad * N_AREA
        plano = [0] * total
        for (ai, mi, sx, ei, ar), v in acum[esquema].items():
            idx = (((ai * n_mpio + mi) * N_SEXO + sx) * n_edad + ei) * N_AREA + ar
            plano[idx] = v
        salida["datos"][esquema] = plano
        print("  {}: {:,} celdas, {:,} no vacías".format(
            esquema, total, sum(1 for v in plano if v)))

    os.makedirs(OUT, exist_ok=True)
    destino = os.path.join(OUT, "poblacion.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print("poblacion.json -> {:.1f} MB".format(os.path.getsize(destino) / 1e6))


if __name__ == "__main__":
    sys.exit(main())
