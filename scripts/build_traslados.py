# -*- coding: utf-8 -*-
"""Traslados por protección (art. 155 de la Ley 1801 de 2016) desde el RNMC de la Policía.

Fuente: «Estadística de comportamientos contrarios a la convivencia» (policia.gov.co, Atención y
Servicio a la Ciudadanía > Oferta Institucional), un archivo Excel por trimestre desde 2017. La
Policía (JESEP, respuesta SIPQR2S 1023922-20261112) indica filtrar el artículo 155. Los archivos
están en fuentes_adicionales/traslados_proteccion_RNMC/ y se abren solo en lectura.

Qué trae cada fila: departamento y municipio (códigos DANE), fecha, hora, localidad o comuna, tipo de
lugar, artículo, numeral, rango de edad, nacionalidad, población vulnerable y CANTIDAD (el conteo:
cada fila no es una persona). No trae sexo ni la causal del traslado (el numeral del art. 155 viene
genérico), ni la duración en el Centro de Traslado por Protección: eso lo administran las alcaldías.
El rango de edad del RNMC es 14-18, 19-29, 30-59 y 60+; los valores no reconocidos quedan en
«Sin información» y no se reparten.

Salida: salida/traslados.json
"""
import glob
import json
import pickle
import os
import re
import sys
import unicodedata
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(BASE, "fuentes_adicionales", "traslados_proteccion_RNMC")
OUT = os.path.join(BASE, "salida", "traslados.json")
CACHE = os.path.join(BASE, "salida", "_cache_traslados")   # un resultado por archivo (leer los 40 tarda ~15 min)

EDADES = ["14 a 18", "19 a 29", "30 a 59", "60 y más"]
SIN = "Sin información"


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().upper()


def edad(v):
    n = norm(v)
    for e, pat in (("14 a 18", "14 A 18"), ("19 a 29", "19 A 29"), ("30 a 59", "30 A 59"), ("60 y más", "60")):
        if pat in n:
            return e
    return SIN


def fecha(v):
    if isinstance(v, (int, float)):
        return date(1899, 12, 30) + timedelta(days=int(v))
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v))
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(v))
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    return None


def hora(v):
    if isinstance(v, (int, float)):
        h = int(v) if v >= 1 else int(round(v * 24))   # 15.0 o fracción de día
        return h if 0 <= h <= 23 else None
    m = re.match(r"(\d{1,2})", str(v or ""))
    return int(m[1]) if m and int(m[1]) <= 23 else None


def filas(ruta):
    """Itera filas (listas de valores) de un .xlsb o .xlsx."""
    if ruta.endswith(".xlsb"):
        from pyxlsb import open_workbook
        with open_workbook(ruta) as wb:
            with wb.get_sheet(1) as s:
                for row in s.rows():
                    yield [c.v for c in row]
    else:
        import openpyxl
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        for row in wb.worksheets[0].iter_rows(values_only=True):
            yield list(row)
        wb.close()


def procesar(ruta):
    col = None
    agg = defaultdict(float)          # (anio, mpio5, edad) -> n
    loc = defaultdict(float)          # (anio, localidad, edad) -> n (solo Bogotá)
    lugar = defaultdict(float)        # (anio, terr, tipo) -> n
    franja = defaultdict(float)       # (anio, terr, hora) -> n
    total_archivo = 0.0
    fmin = fmax = None
    sin_fecha = 0.0
    m = re.search(r"ANIO_(\d{4})_(\d)", os.path.basename(ruta))
    anio_n, trim_n = int(m[1]), int(m[2])
    fuera = defaultdict(float)        # fecha -> n, registros fuera del trimestre del archivo
    for v in filas(ruta):
        if col is None:
            nv = [norm(x) if x is not None else "" for x in v]
            if "ARTICULO" in nv and "CANTIDAD" in nv:
                col = {k: nv.index(k) for k in nv if k}
            continue
        art = v[col["ARTICULO"]]
        if not art:
            continue
        q = v[col["CANTIDAD"]] or 0
        total_archivo += q
        if not re.match(r"ART\.? ?155\b", norm(art)):
            continue
        f = fecha(v[col["FECHA"]])
        if f is None:
            sin_fecha += q
            continue
        fmin = f if fmin is None or f < fmin else fmin
        fmax = f if fmax is None or f > fmax else fmax
        if f.year != anio_n or (f.month - 1) // 3 + 1 != trim_n:
            fuera[str(f)] += q
        dp = str(v[col["CODIGO DEPARTAMENTO"]]).split(".")[0].zfill(2)
        mp = str(v[col["CODIGO MUNICIPIO"]]).split(".")[0].zfill(3)
        cod = dp + mp
        e = edad(v[col["RANGO EDAD"]])
        a = f.year
        agg[(a, cod, e)] += q
        terr = "11" if dp == "11" else None
        tipo = str(v[col["TIPO LUGAR"]] or "").strip() or SIN
        h = hora(v[col["HORA"]])
        for t in ("COL", terr):
            if t:
                lugar[(a, t, tipo)] += q
                franja[(a, t, h if h is not None else -1)] += q
        if dp == "11":
            loc[(a, str(v[col["LOCALIDAD/COMUNA"]] or SIN).strip(), e)] += q
    if col is None:
        raise SystemExit(f"!! sin encabezado: {ruta}")
    return {"archivo": os.path.basename(ruta), "fmin": str(fmin), "fmax": str(fmax), "sin_fecha": sin_fecha,
            "fuera": dict(fuera),
            "agg": dict(agg), "loc": dict(loc), "lugar": dict(lugar), "franja": dict(franja)}


def procesar_con_cache(ruta):
    os.makedirs(CACHE, exist_ok=True)
    st = os.stat(ruta)
    cp = os.path.join(CACHE, f"{os.path.basename(ruta)}.{st.st_size}.{int(st.st_mtime)}.v2.pkl")
    if os.path.exists(cp):
        with open(cp, "rb") as f:
            return pickle.load(f)
    r = procesar(ruta)
    with open(cp, "wb") as f:
        pickle.dump(r, f)
    return r


def main():
    rutas = sorted(glob.glob(os.path.join(DIR, "ANIO_*.xls*")))
    if len(rutas) < 40:
        print(f"!! falta: se esperaban 40 archivos trimestrales y hay {len(rutas)}")
    res = list(ProcessPoolExecutor(max_workers=4).map(procesar_con_cache, rutas))
    mpio = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    loc = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    lugar = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    franja = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    archivos = []
    for r in res:
        archivos.append({"archivo": r["archivo"], "desde": r["fmin"], "hasta": r["fmax"],
                         "traslados": sum(r["agg"].values()), "sin_fecha": r["sin_fecha"],
                         "fuera_del_trimestre": r["fuera"]})
        if r["fuera"]:
            print(f"   {r['archivo']}: {sum(r['fuera'].values()):,.0f} traslados fuera del trimestre "
                  f"(se asignan por su fecha): {dict(sorted(r['fuera'].items())[:5])}")
        for (a, cod, e), n in r["agg"].items():
            mpio[cod][str(a)][e] += n
        for (a, l, e), n in r["loc"].items():
            loc[l][str(a)][e] += n
        for (a, t, tipo), n in r["lugar"].items():
            lugar[t][str(a)][tipo] += n
        for (a, t, h), n in r["franja"].items():
            franja[t][str(a)][str(h) if h >= 0 else SIN] += n
    # los registros fuera del trimestre del archivo deben ser pocos: si no, el archivo trae otro periodo
    for x in archivos:
        assert sum(x["fuera_del_trimestre"].values()) < 0.01 * x["traslados"], x
    corte = max(x["hasta"] for x in archivos)
    anios = sorted({a for c in mpio.values() for a in c})

    def limpio(d):
        return {k: (limpio(v) if isinstance(v, dict) else int(round(v))) for k, v in d.items()}

    out = {"meta": {"fuente": "Policía Nacional, RNMC — comportamientos contrarios a la convivencia, art. 155",
                    "corte": corte, "anios": anios, "edades": EDADES + [SIN], "archivos": archivos},
           "mpio": limpio(mpio), "localidad_bogota": limpio(loc), "lugar": limpio(lugar), "hora": limpio(franja)}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    tot = defaultdict(float)
    bog = defaultdict(float)
    for cod, s in mpio.items():
        for a, es in s.items():
            tot[a] += sum(es.values())
            if cod.startswith("11"):
                bog[a] += sum(es.values())
    print(f"traslados.json -> {os.path.getsize(OUT) / 1e3:.0f} KB | corte {corte}")
    for a in anios:
        print(f"  {a}: Colombia {tot[a]:>9,.0f} | Bogotá {bog[a]:>8,.0f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
