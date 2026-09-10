# -*- coding: utf-8 -*-
"""
Toma cubo.json + geo.json + las proyecciones de población y produce el archivo
único que se incrusta en el dashboard: salida/datos.json

- Unifica categorías que solo difieren en tildes, mayúsculas o espacios
  ("Cortopunzante" / "Corto punzante", "Compañero (a)" / "Compañero(a)"...).
- Recorta las colas largas a las N categorías más frecuentes + "Otros".
- Alinea los nombres de localidad con los del mapa.
- Adjunta población por grupo de edad y sexo para poder mostrar tasas.
"""
import json
import math
import os
import re
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")
SIN = "Sin información"

TOPE = {"agresor": 9, "escenario": 9, "circunstancia": 9, "mecanismo": 9,
        "escolaridad": 9, "estado_civil": 7, "etnia": 6}

# Los archivos usan dos codificaciones distintas de escolaridad y estado civil
# (una antigua y una alineada a la CINE). Aquí se juntan en una sola escala.
FUSIONES = {
    "escolaridad": {
        "educacioninicialyeducacionpreescolar": "preescolar",
        "educacionbasicaprimaria": "basicaprimaria",
        "educacionbasicasecundariaosecundariabaja": "basicasecundaria",
        "educacionmediaosecundariaalta": "media",
        "mediaacademica": "media",
        "educaciontecnicaprofesionalytecnologica": "tecnicaotecnologica",
        "tecnologica": "tecnicaotecnologica",
        "tecnica": "tecnicaotecnologica",
        "tecnicoprofesional": "tecnicaotecnologica",
        "educacionuniversitaria": "universitaria",
        "universitario": "universitaria",
        "educaciondeposgrado": "posgrado",
        "postgrado": "posgrado",
        "especializacionmaestriaoequivalente": "posgrado",
        "doctorado": "posgrado",
        "ninguna": "sinescolaridad",
        "ninguno": "sinescolaridad",
    },
    "estado_civil": {
        "separadoadivorciadoa": "separadoa",
        "divorciadoa": "separadoa",
    },
}
ETIQUETAS = {
    "escolaridad": {
        "preescolar": "Preescolar",
        "basicaprimaria": "Básica primaria",
        "basicasecundaria": "Básica secundaria",
        "media": "Media (10º y 11º)",
        "tecnicaotecnologica": "Técnica o tecnológica",
        "universitaria": "Universitaria",
        "posgrado": "Posgrado",
        "sinescolaridad": "Sin escolaridad",
    },
    "estado_civil": {"separadoa": "Separado(a) o divorciado(a)"},
    "zona": {
        "centropobladocorregimientoinspecciondepoliciaycaserio": "Centro poblado",
        "parteruralveredaycampo": "Zona rural",
    },
}
ARTICULOS = ("la ", "los ", "las ", "el ")


def sin_tildes(s):
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c))


def clave(s):
    """Clave de unificación: sin tildes, sin mayúsculas, sin espacios ni signos."""
    t = sin_tildes(s).lower().strip()
    t = re.sub(r"\(\s*a\s*\)", " ", t)          # "compañero (a)" == "compañero(a)"
    for a in ARTICULOS:
        if t.startswith(a):
            t = t[len(a):]
    t = re.sub(r"[^a-z0-9]+", "", t)
    if t in ("otra", "otro", "otros", "otras"):
        return "otros"
    if t in ("pordeterminar", "sininformacion", "noaplica", "nosabenoinforma", "noreporta"):
        return "sininformacion"
    return t


def mejor_etiqueta(variantes):
    """De varias grafías, la que trae tildes y aparece más veces."""
    def puntaje(par):
        txt, n = par
        acentos = sum(1 for c in txt if ord(c) > 127)
        mayus = 1 if txt[:1].isupper() else 0
        return (acentos > 0, mayus, n, -len(txt))
    return max(variantes.items(), key=puntaje)[0]


# ---------------------------------------------------------------------------
# Población
# ---------------------------------------------------------------------------
# Se reagrupa la edad simple (0-100, como vienen DANE y SDP) en los MISMOS
# tramos que build_cube.py usa para las víctimas (ORDEN_JUD), para poder medir
# tasas sobre cualquier combinación de tramos que arme el usuario en el
# tablero, no solo sobre agrupaciones fijas de antemano.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_cube import ORDEN_JUD as GRUPOS  # noqa: E402

_LIMITES = []
for _t in GRUPOS:
    if _t == "(80 y mas)":
        _LIMITES.append((80, 200))
    else:
        _a, _b = re.findall(r"\d+", _t)
        _LIMITES.append((int(_a), int(_b)))


def grupo_de_edad(e):
    for i, (a, b) in enumerate(_LIMITES):
        if a <= e <= b:
            return i
    return len(GRUPOS) - 1


def poblacion_bogota(anios):
    """ODS de la SDP -> pob[localidad][sexo 0=H,1=M][grupo][año]"""
    ruta = os.path.join(EXTRA, "SDP_proyecciones_poblacion_localidad_2005_2035.ods")
    if not os.path.exists(ruta):
        return {}
    T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    X = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    with zipfile.ZipFile(ruta) as z:
        raiz = ET.fromstring(z.read("content.xml"))
    tabla = next(raiz.iter(T + "table"))

    def celdas(fila):
        out = []
        for c in fila.findall(T + "table-cell"):
            rep = min(int(c.get(T + "number-columns-repeated", "1")), 400)
            v = c.get(X + "value")
            if v is None:
                v = "".join(c.itertext()).strip()
            out.extend([v] * rep)
        return out

    filas = [celdas(f) for f in tabla.findall(T + "table-row")]
    enc = next(f for f in filas if f and str(f[0]).strip() == "Departamento")
    icol = {str(c).strip(): i for i, c in enumerate(enc)}
    cols_edad = []
    for nombre, i in icol.items():
        m = re.match(r"^(Hombres|Mujeres)_(\d+)$", nombre)
        if m:
            cols_edad.append((0 if m.group(1) == "Hombres" else 1, int(m.group(2)), i))

    pob = {}
    for f in filas:
        if not f or str(f[0]).strip() != "11" or len(f) < len(enc):
            continue
        loc = str(f[icol["Nombre Localidad"]]).strip()
        try:
            anio = int(float(f[icol["AÑO"]]))
        except (ValueError, TypeError):
            continue
        if anio not in anios or not loc:
            continue
        ai = anios.index(anio)
        d = pob.setdefault(clave(loc), {"nombre": loc,
                                        "v": [[[0] * len(anios) for _ in GRUPOS] for _ in range(2)]})
        for sx, edad, i in cols_edad:
            try:
                n = int(float(f[i]))
            except (ValueError, TypeError):
                continue
            d["v"][sx][grupo_de_edad(edad)][ai] += n
    return pob


def poblacion_departamental(anios):
    """XLSX del DANE -> pob[cod_dpto][sexo][grupo][año]  (disponible desde 2020)"""
    ruta = os.path.join(EXTRA, "DANE_DCD-area-sexo-edad-proyepoblacion-dep-2020-2050-ActPostCOVID-19.xlsx")
    if not os.path.exists(ruta):
        return {}
    df = pd.read_excel(ruta, header=11)
    df.columns = [str(c).strip() for c in df.columns]
    col_area = next(c for c in df.columns if "REA GEOGR" in sin_tildes(c).upper() or "AREA GEOGR" in sin_tildes(c).upper())
    df = df[df[col_area].astype(str).str.strip().str.lower() == "total"]
    cols_edad = []
    for c in df.columns:
        m = re.match(r"^(Hombres|Mujeres)_(\d+)$", c)
        if m:
            cols_edad.append((0 if m.group(1) == "Hombres" else 1, int(m.group(2)), c))
    pob = {}
    for _, r in df.iterrows():
        try:
            anio = int(r["AÑO"])
        except (ValueError, TypeError, KeyError):
            continue
        if anio not in anios:
            continue
        ai = anios.index(anio)
        cod = str(r["DP"]).strip().zfill(2)
        d = pob.setdefault(cod, [[[0] * len(anios) for _ in GRUPOS] for _ in range(2)])
        for sx, edad, c in cols_edad:
            v = r[c]
            if pd.notna(v):
                d[sx][grupo_de_edad(edad)][ai] += int(v)
    return pob


def ajustar_bogota_a_dane(pb, dane_bogota, anios):
    """Reescala las localidades para que sumen el total DANE de Bogotá.

    Devuelve el desvío máximo que había antes del ajuste, para dejar constancia
    de que las dos fuentes ya venían prácticamente alineadas.
    """
    if not pb or not dane_bogota:
        return "no aplicado"
    peor = 0.0
    for sx in (0, 1):
        for g in range(len(GRUPOS)):
            for ai in range(len(anios)):
                objetivo = dane_bogota[sx][g][ai]
                actual = sum(d["v"][sx][g][ai] for d in pb.values())
                if not actual or not objetivo:
                    continue
                k = objetivo / actual
                peor = max(peor, abs(k - 1))
                for d in pb.values():
                    d["v"][sx][g][ai] = int(round(d["v"][sx][g][ai] * k))
    return "desvío previo máx. {:.2%}".format(peor)


# ---------------------------------------------------------------------------
# Unificación de categorías
# ---------------------------------------------------------------------------

def unificar(cubo, corte, alias_geo=None):
    cats, filas = cubo["cats"], cubo["filas"]
    n_anios = len(filas[0]) - 5 if filas else 12

    # Para dpto y municipio la clave real es el código DANE
    fus = FUSIONES.get(corte, {})

    def key_de(cat):
        if corte in ("dpto", "municipio"):
            return cat.split("|", 1)[0]
        k = clave(cat)
        return fus.get(k, k)

    total_por_cat = [0] * len(cats)
    for f in filas:
        total_por_cat[f[4]] += sum(f[5:])

    variantes = {}
    for i, c in enumerate(cats):
        etiqueta = c.split("|", 1)[1] if corte in ("dpto", "municipio") and "|" in c else c
        variantes.setdefault(key_de(c), {}).setdefault(etiqueta, 0)
        variantes[key_de(c)][etiqueta] += total_por_cat[i]

    etiqueta_de = {}
    for k, v in variantes.items():
        etiqueta_de[k] = re.sub(r"\s+", " ", mejor_etiqueta(v)).strip()
    for k, nombre in ETIQUETAS.get(corte, {}).items():
        if k in etiqueta_de:
            etiqueta_de[k] = nombre
    if alias_geo:
        for k, nombre in alias_geo.items():
            if k in etiqueta_de:
                etiqueta_de[k] = nombre

    totales = {k: sum(v.values()) for k, v in variantes.items()}
    tope = TOPE.get(corte)
    if tope and len(totales) > tope:
        ordenadas = [k for k in sorted(totales, key=lambda k: -totales[k]) if k != "otros"]
        conserva = set(ordenadas[:tope]) | {"sininformacion"}
        conserva.discard("otros")   # "Otro/Otra" ya es la bolsa de residuo
    else:
        conserva = set(totales)

    nuevas = sorted(conserva, key=lambda k: -totales[k])
    if len(conserva) < len(totales):
        nuevas.append("__otros__")
        etiqueta_de["__otros__"] = "Otros"
    idx = {k: i for i, k in enumerate(nuevas)}

    acc = {}
    for f in filas:
        k = key_de(cats[f[4]])
        if k not in conserva:
            k = "__otros__"
        llave = (f[0], f[1], f[2], f[3], idx[k])
        dest = acc.setdefault(llave, [0] * n_anios)
        for j in range(n_anios):
            dest[j] += f[5 + j]

    return {
        "cats": [etiqueta_de[k] for k in nuevas],
        "claves": nuevas,
        "filas": [list(k) + v for k, v in acc.items()],
    }


def comprimir(filas, n_anios):
    """[..., a0..a11] -> [..., mascara, solo los años no nulos].

    La mayoría de las filas tienen datos en uno o dos años (el cubo está muy
    partido por territorio), así que guardar los doce siempre triplicaría el
    archivo. La máscara dice qué años vienen.
    """
    out = []
    for f in filas:
        cab, arr = f[:5], f[5:]
        mask, vals = 0, []
        for i, v in enumerate(arr):
            if v:
                mask |= 1 << i
                vals.append(v)
        if mask:
            out.append(cab + [mask] + vals)
    return out


def main():
    with open(os.path.join(OUT, "cubo.json"), encoding="utf-8") as f:
        cubo = json.load(f)
    with open(os.path.join(OUT, "geo.json"), encoding="utf-8") as f:
        geo = json.load(f)

    anios = cubo["dims"]["anios"]

    # Los territorios de Bogotá toman el nombre oficial del mapa, para que el
    # coloreado del mapa y el ranking hablen exactamente de lo mismo.
    alias_loc = {clave(n): n for n in geo.get("bog", {}).get("paths", {})}
    alias_loc[clave("Candelaria")] = "La Candelaria"
    # En el cubo el nombre del departamento viaja como "05|Antioquia" porque esa
    # columna se usa también como categoría; aquí se deja solo el nombre.
    limpio = lambda v: v.split("|", 1)[1] if "|" in v else v
    cubo["nombres_dpto"] = {k: limpio(v) for k, v in cubo["nombres_dpto"].items()}
    terr = cubo["territorios"]
    terr["cats"] = [limpio(v) for v in terr["cats"]]
    for i, cl in enumerate(terr["claves"]):
        if terr["esLoc"][i]:
            terr["cats"][i] = alias_loc.get(cl[2:], terr["cats"][i])
    sin_geo = [terr["cats"][i] for i, e in enumerate(terr["esLoc"])
               if e and clave(terr["cats"][i]) not in alias_loc]
    print("  territorios: {} ({} localidades){}".format(
        len(terr["claves"]), sum(terr["esLoc"]),
        "  !! sin mapa: " + ", ".join(sin_geo) if sin_geo else ""))

    n_anios = len(anios)
    cubos = {}
    for corte, c in cubo["cubos"].items():
        u = unificar(c, corte)
        u["eje"] = c.get("eje", "territorio")
        u["filas"] = comprimir(u["filas"], n_anios)
        cubos[corte] = u
        print("  {:<14} {:>4} -> {:>4} categorías, {:>7,} filas".format(
            corte, len(c["cats"]), len(u["cats"]), len(u["filas"])))

    mun = unificar({"cats": cubo["municipios"]["cats"], "filas": cubo["municipios"]["filas"]},
                   "municipio")
    mun["filas"] = comprimir(mun["filas"], n_anios)
    print("  municipios     {:>4} -> {:>4} municipios, {:>7,} filas".format(
        len(cubo["municipios"]["cats"]), len(mun["cats"]), len(mun["filas"])))

    # Mapa de la clave de localidad -> nombre en el geojson
    geo_bog = {clave(n): n for n in geo.get("bog", {}).get("paths", {})}

    pb = poblacion_bogota(anios)
    pd_ = poblacion_departamental(anios)

    # El DANE es la única base de las tasas. La desagregación por localidad solo
    # existe en el archivo de la SDP (que es la distribución que el propio DANE
    # calcula para Bogotá), así que se reescala año a año para que la suma de las
    # veinte localidades dé exactamente el total departamental del DANE.
    ajuste = ajustar_bogota_a_dane(pb, pd_.get("11"), anios)
    print("  población: {} localidades, {} departamentos · ajuste a DANE: {}".format(
        len(pb), len(pd_), ajuste))

    datos = {
        "meta": dict(cubo["meta"], grupos=GRUPOS,
                     pob_dpto_desde=2020,
                     fuentes=[
                         "INMLCF – Instituto Nacional de Medicina Legal y Ciencias Forenses",
                         "DANE – proyecciones de población departamental 2020–2050",
                         "SDP Bogotá – proyecciones de población por localidad 2005–2035",
                         "SDSCJ Bogotá – geometría de las localidades",
                     ]),
        "dims": cubo["dims"],
        "territorios": cubo["territorios"],
        "nombres_dpto": cubo["nombres_dpto"],
        "cortes_territoriales": cubo["cortes_territoriales"],
        "cubos": cubos,
        "municipios": mun,
        "geo": geo,
        "geo_bog": geo_bog,
        "pob_bog": {k: v["v"] for k, v in pb.items()},
        "pob_bog_nombre": {k: v["nombre"] for k, v in pb.items()},
        "pob_dpto": pd_,
    }

    dest = os.path.join(OUT, "datos.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    print("\ndatos.json -> {:.2f} MB".format(os.path.getsize(dest) / 1e6))


if __name__ == "__main__":
    main()
