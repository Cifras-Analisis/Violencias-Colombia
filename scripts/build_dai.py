# -*- coding: utf-8 -*-
"""
Capa de Bogotá: delitos de alto impacto por localidad (Secretaría Distrital de
Seguridad, Convivencia y Justicia) + población por localidad de la SDP.

Advertencia importante sobre esta fuente: los conteos por año NO son de año
completo. El campo CMMES del geojson dice el corte ("Ene-Jul"), así que cada año
está acumulado solo hasta ese mes. No es comparable con los años completos del
INMLCF ni de la Policía.

Salida: salida/dai.json
"""
import json
import os
import re
import sys
import unicodedata
import zipfile

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")

# Prefijos de las columnas del geojson -> nombre del delito
DELITOS = {
    "CMH": "Homicidio",
    "CMLP": "Lesiones personales",
    "CMHP": "Hurto a personas",
    "CMHR": "Hurto a residencias",
    "CMHC": "Hurto a comercio",
    "CMHA": "Hurto de automotores",
    "CMHM": "Hurto de motocicletas",
    "CMHB": "Hurto de bicicletas",
    "CMHCE": "Hurto de celulares",
    "CMDS": "Delitos sexuales",
    "CMVI": "Violencia intrafamiliar",
}
ANIOS = list(range(2018, 2027))


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def clave_loc(s):
    t = norm(s)
    for a in ("la ", "los ", "las ", "el "):
        if t.startswith(a):
            t = t[len(a):]
    return re.sub(r"[^a-z0-9]+", "", t)


def leer_casos():
    zp = os.path.join(EXTRA, "BOG_delito_alto_impacto_2018_jul2026.geojson.zip")
    with zipfile.ZipFile(zp) as z:
        nombre = [n for n in z.namelist() if n.lower().endswith(("json", "geojson"))][0]
        gj = json.loads(z.read(nombre).decode("utf-8", "replace"))

    corte = gj["features"][0]["properties"].get("CMMES", "")
    localidades, filas = [], []
    for f in gj["features"]:
        p = f["properties"]
        loc = str(p.get("CMNOMLOCAL", "")).strip()
        if not loc:
            continue
        li = len(localidades)
        localidades.append(loc)
        for pref, delito in DELITOS.items():
            di = list(DELITOS.values()).index(delito)
            for anio in ANIOS:
                # el sufijo de 2 dígitos: unos campos terminan en CONT y otros en CON
                for suf in ("CONT", "CON"):
                    k = "{}{:02d}{}".format(pref, anio % 100, suf)
                    if k in p:
                        v = p[k]
                        if v:
                            filas.append([di, ANIOS.index(anio), li, int(v)])
                        break
    return localidades, filas, corte


def leer_poblacion(localidades):
    path = os.path.join(EXTRA, "SDP_proyecciones_poblacion_localidad_2005_2035.ods")
    df = pd.read_excel(path, engine="odf", header=4)
    df.columns = [str(c).strip() for c in df.columns]
    col_loc = [c for c in df.columns if norm(c) == "nombre localidad"][0]
    col_anio = [c for c in df.columns if norm(c) == "ano"][0]
    cols_edad = [c for c in df.columns if re.match(r"^(Hombres|Mujeres)_\d+$", str(c))]

    df["_k"] = df[col_loc].map(clave_loc)
    df["_a"] = pd.to_numeric(df[col_anio], errors="coerce")
    df["_tot"] = df[cols_edad].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1)

    ix = {clave_loc(l): i for i, l in enumerate(localidades)}
    pob = [[0] * len(localidades) for _ in ANIOS]
    g = df.groupby(["_k", "_a"])["_tot"].sum()
    for (k, a), v in g.items():
        if k in ix and a in ANIOS:
            pob[ANIOS.index(a)][ix[k]] = int(v)
    faltan = [l for l in localidades if clave_loc(l) not in ix or
              not any(pob[t][ix[clave_loc(l)]] for t in range(len(ANIOS)))]
    if faltan:
        print("  sin población (se mostrarán solo cifras absolutas):", faltan)
    return pob


def main():
    localidades, filas, corte = leer_casos()
    print("localidades:", len(localidades), "| filas:", len(filas))
    print("corte temporal declarado por la fuente:", corte)
    pob = leer_poblacion(localidades)

    salida = {
        "delitos": list(DELITOS.values()),
        "anios": ANIOS,
        "localidades": localidades,
        "campos": ["delito", "anio", "localidad", "n"],
        "filas": filas,
        "poblacion": pob,
        "corte": corte,
    }
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, "dai.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print("dai.json -> {:.0f} KB".format(os.path.getsize(dest) / 1000))


if __name__ == "__main__":
    sys.exit(main())
