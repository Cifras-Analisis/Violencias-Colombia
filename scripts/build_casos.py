# -*- coding: utf-8 -*-
"""
Cubo de casos para el tablero de tasas.

Cada fila del cubo es una combinación de filtros con su conteo. La clave del INMLCF
guarda los DOS esquemas de edad (quinquenal y judicial) en la misma fila: como ambos
vienen del mismo registro, conservarlos juntos permite agregar por cualquiera de los
dos sin perder exactitud.

REGLA DURA: solo lectura sobre los archivos originales.
Salida: salida/casos.json
"""
import collections
import json
import os
import re
import sys
import unicodedata

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")
CHUNK = 200_000

ANIOS = list(range(2010, 2027))
IDX_ANIO = {a: i for i, a in enumerate(ANIOS)}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


# ---------------------------------------------------------------- INMLCF

ALIAS = {
    "anio": ["ano del hecho"],
    "sexo": ["sexo de la victima"],
    "edad_jud": ["grupo de edad judicial", "edad judicial"],
    "edad_quin": ["grupo de edad quinquenal", "grupo de edad de la victima"],
    "cod_mpio": ["codigo dane municipio"],
    "zona": ["zona del hecho"],
    "localidad": ["localidad del hecho"],
    "clasificacion": ["contexto del hecho", "contexto de violencia", "manera de muerte"],
}
LOOKUP = {v: k for k, vs in ALIAS.items() for v in vs}

SIN = "Sin información"
NULOS = {
    "", "sin informacion", "sin info", "no sabe / no informa", "por determinar",
    "no habia sido implementada", "sin dato", "no reporta", "nan", "none", "na", "-",
}

HOM, SUI, INT, FAM, PAR, SEX = (
    "Homicidio", "Suicidio", "Violencia interpersonal",
    "Violencia intrafamiliar", "Violencia de pareja", "Violencia sexual",
)
TIPOS_INMLCF = [HOM, SUI, INT, FAM, PAR, SEX]

MAPA_PRELIM = {
    "1 presuntos homicidios": HOM,
    "2 suicidios": SUI,
    "1 lesiones no fatales por violencia interpersonal": INT,
    "2 examenes medicolegales por presunto delito sexual": SEX,
    "3 lesiones no fatales contra ninos, ninas y adolescentes por violencia intrafamiliar": FAM,
    "4 lesiones no fatales por violencia entre otros familiares": FAM,
    "5 lesiones no fatales contra el adulto mayor por violencia intrafamiliar": FAM,
    "6 lesiones no fatales por violencia de pareja": PAR,
}

FUENTES_INMLCF = [
    ("Presuntos_Homicidios._Colombia,_2015_a_2024._Cifras_definitivas_Nacional_20260827.csv", HOM),
    ("Violencia_interpersonal._Colombia,_años_2015_a_2024._Cifras_definitivas_Nacional_20260827.csv", INT),
    ("Violencia_intrafamiliar._Colombia,_años_2015_a_2024._Nacional_Cifras_definitivas_20260827.csv", FAM),
    ("Lesiones_por_Violencia_de_Pareja_en_Colombia_-_Histórico_Nacional_20260827.csv", PAR),
    (os.path.join(EXTRA, "INMLCF_presuntos_suicidios_2015_2024.csv"), SUI),
    (os.path.join(EXTRA, "INMLCF_examenes_presunto_delito_sexual_2015_2024.csv"), SEX),
    ("Lesiones_no_fatales_de_causa_externa_-_Información_preliminar_-_enero_de_2025_a_junio_de_2026_Nacional_20260827.csv", None),
    (os.path.join(EXTRA, "INMLCF_lesiones_fatales_preliminar_2025_jun2026.csv"), None),
]

EDADES_JUD = [
    "(00 a 04)", "(05 a 09)", "(10 a 13)", "(14 a 17)", "(18 a 19)", "(20 a 24)",
    "(25 a 28)", "(29 a 34)", "(35 a 39)", "(40 a 44)", "(45 a 49)", "(50 a 54)",
    "(55 a 59)", "(60 a 64)", "(65 a 69)", "(70 a 74)", "(75 a 79)", "(80 y más)",
]
IX_JUD = {norm(e): i for i, e in enumerate(EDADES_JUD)}
# algunas fuentes escriben "(80 y mas)" sin tilde; norm() ya la quita, así que ambas caen igual

SEXOS = ["Hombre", "Mujer", SIN]
AREAS = ["Cabecera", "Centros poblados y rural disperso", SIN]

# Zona del hecho -> área geográfica del DANE
def indice_area(v):
    n = norm(v)
    if n.startswith("cabecera"):
        return 0
    if "centro poblado" in n or "rural" in n or "vereda" in n:
        return 1
    return 2


# ---------------------------------------------------------------- PONAL

PONAL_ARCHIVOS = [
    ("PONAL_violencia_intrafamiliar_2010_mar2026.csv", "Violencia intrafamiliar", None),
    ("PONAL_delitos_sexuales_2010_mar2026.csv", "Delitos sexuales", None),
    ("PONAL_lesiones_personales_2010_mar2026.csv", "Lesiones personales", None),
    ("PONAL_amenazas_2010_mar2026.csv", "Amenazas", None),
    # Delitos de alto impacto con cobertura nacional por municipio. Estos traen una
    # columna de subtipo, así que cada archivo aporta varios delitos distintos.
    ("PONAL_hurto_motos_automotores_2010_jul2026.csv", "Hurto", "tipo de hurto"),
    ("PONAL_hurto_residencias_comercio_2010_jul2026.csv", "Hurto", "tipo de hurto"),
    ("PONAL_hurto_abigeato_bancos_pirateria_2010_jul2026.csv", "Hurto", "tipo de hurto"),
    ("PONAL_homicidios_accidente_transito_2010_jul2026.csv",
     "Homicidio en accidente de tránsito", "descripcion conducta"),
    ("PONAL_terrorismo_2010_jul2026.csv", "Terrorismo", None),
]

RE_ARTICULO = re.compile(r"^articulo\s*\d+\.\s*", re.I)


def limpiar_delito(valor, respaldo):
    """«ARTÍCULO 239. HURTO AUTOMOTORES» -> «Hurto automotores».

    Se prefiere derivar el nombre del propio dato en vez de una tabla fija, para que
    un subtipo nuevo en la fuente no quede silenciosamente fuera del tablero.
    """
    t = str(valor).strip()
    if not t or t.lower() in NULOS:
        return respaldo
    # se baja a minúsculas conservando tildes: norm() las quitaría
    t = re.sub(r"\s+", " ", t).lower()
    t = RE_ARTICULO.sub("", t)
    t = re.sub(r"\(\s*", "(", t).replace(" )", ")").strip()
    return t[:1].upper() + t[1:] if t else respaldo
# Los tres tramos de la PONAL coinciden con los cortes del esquema judicial:
# MENORES = 0 a 13, ADOLESCENTES = 14 a 17, ADULTOS = 18 y más.
ETARIOS = ["MENORES", "ADOLESCENTES", "ADULTOS", SIN]
IX_ETARIO = {"menores": 0, "adolescentes": 1, "adultos": 2}


def limpiar(serie):
    s = serie.fillna("").astype(str).str.strip()
    return s.mask(s.map(lambda x: norm(x) in NULOS), SIN)


def procesar_inmlcf(df, tipo_fijo, acum, control, etiqueta):
    df = df.rename(columns=lambda c: LOOKUP.get(norm(c), None))
    df = df.loc[:, [c for c in df.columns if c]]
    df = df.loc[:, ~df.columns.duplicated()]
    for col in set(ALIAS) - set(df.columns):
        df[col] = SIN
    for col in ALIAS:
        df[col] = limpiar(df[col])

    if tipo_fijo:
        df["tipo"] = tipo_fijo
    else:
        df["tipo"] = df["clasificacion"].map(lambda v: MAPA_PRELIM.get(norm(v), ""))
        df = df[df["tipo"] != ""]
    if df.empty:
        return

    anio = pd.to_numeric(df["anio"].str.replace(r"[^0-9]", "", regex=True), errors="coerce")
    df["ai"] = anio.map(IDX_ANIO)
    df = df[df["ai"].notna()]
    if df.empty:
        return
    df["ai"] = df["ai"].astype(int)

    mpio = df["cod_mpio"].str.replace(r"[^0-9]", "", regex=True)
    df["mpio"] = mpio.where(mpio != "", "00000").str.zfill(5)

    # Solo el tramo judicial: es el que parte en 14-17 y 25-28, así que permite armar
    # exacta la juventud legal (14 a 28) y la ampliada (hasta 34). El quinquenal corta
    # en 15-17 y 25-29 y no deja reproducir ninguno de los dos.
    df["ej"] = df["edad_jud"].map(lambda v: IX_JUD.get(norm(v), 18))
    df["sx"] = df["sexo"].map(lambda v: 0 if v == "Hombre" else (1 if v == "Mujer" else 2))
    df["ar"] = df["zona"].map(indice_area)

    control[etiqueta] += len(df)
    for t, n in df["tipo"].value_counts().items():
        control["tipo::" + t] += int(n)

    g = df.groupby(["tipo", "ai", "mpio", "sx", "ej", "ar"], observed=True).size()
    for clave, n in g.items():
        acum[clave] += int(n)


def procesar_ponal(path, delito, col_subtipo, acum, control):
    """Los archivos de la PONAL no comparten exactamente el mismo esquema: unos
    rotulan «GRUPO ETARIO» y otros «GRUPO ETARÍO», y el de terrorismo no trae ni
    género ni grupo etario. Las columnas ausentes caen a «Sin información»."""
    total = 0
    for chunk in pd.read_csv(path, dtype=str, chunksize=CHUNK, on_bad_lines="skip",
                             low_memory=False):
        chunk.columns = [norm(c) for c in chunk.columns]
        fecha = chunk["fecha hecho"].astype(str).str.strip()
        anio = pd.to_numeric(fecha.str.extract(r"(\d{4})")[0], errors="coerce")
        ai = anio.map(IDX_ANIO)
        ok = ai.notna()
        if not ok.any():
            continue
        sub = chunk[ok].copy()
        sub["ai"] = ai[ok].astype(int)
        cod = sub["codigo dane"].astype(str).str.replace(r"[^0-9]", "", regex=True)
        sub["mpio"] = cod.str.zfill(8).str[:5]

        if "genero" in sub.columns:
            gen = sub["genero"].map(norm)
            sub["sx"] = gen.map(lambda v: 0 if v.startswith("mascul")
                                else (1 if v.startswith("femen") else 2))
        else:
            sub["sx"] = 2

        col_et = next((c for c in sub.columns if c.startswith("grupo etar")), None)
        sub["et"] = sub[col_et].map(lambda v: IX_ETARIO.get(norm(v), 3)) if col_et else 3

        if col_subtipo and col_subtipo in sub.columns:
            sub["delito"] = sub[col_subtipo].map(lambda v: limpiar_delito(v, delito))
        else:
            sub["delito"] = delito

        cant = pd.to_numeric(sub["cantidad"].astype(str).str.replace(r"[^0-9-]", "", regex=True),
                             errors="coerce").fillna(0).astype(int)
        sub["n"] = cant
        total += int(cant.sum())
        g = sub.groupby(["delito", "ai", "mpio", "sx", "et"], observed=True)["n"].sum()
        for (d, a, m, s, e), n in g.items():
            acum[(d, a, m, s, e)] += int(n)
    control["ponal::" + delito] = control.get("ponal::" + delito, 0) + total
    return total


def main():
    acum_inm = collections.defaultdict(int)
    acum_pon = collections.defaultdict(int)
    control = collections.Counter()
    filas = collections.Counter()

    for ruta, tipo_fijo in FUENTES_INMLCF:
        path = ruta if os.path.isabs(ruta) else os.path.join(BASE, ruta)
        etiqueta = os.path.basename(path)[:55]
        if not os.path.exists(path):
            print("  !! falta:", etiqueta)
            continue
        print("INMLCF:", etiqueta, flush=True)
        n = 0
        for chunk in pd.read_csv(path, dtype=str, chunksize=CHUNK,
                                 on_bad_lines="skip", low_memory=False):
            n += len(chunk)
            procesar_inmlcf(chunk, tipo_fijo, acum_inm, control, etiqueta)
        filas[etiqueta] = n
        print("   leídas {:,} | clasificadas {:,}".format(n, control[etiqueta]), flush=True)

    for nombre, delito, col_sub in PONAL_ARCHIVOS:
        path = os.path.join(EXTRA, nombre)
        if not os.path.exists(path):
            print("  !! falta:", nombre)
            continue
        print("PONAL:", nombre, flush=True)
        t = procesar_ponal(path, delito, col_sub, acum_pon, control)
        print("   casos (suma CANTIDAD): {:,}".format(t), flush=True)

    # ------------------------------------------------ serializar
    mpios_inm = sorted({k[2] for k in acum_inm})
    mpios_pon = sorted({k[2] for k in acum_pon})
    municipios = sorted(set(mpios_inm) | set(mpios_pon))
    ix_mpio = {m: i for i, m in enumerate(municipios)}

    filas_inm = [
        [TIPOS_INMLCF.index(tp), ai, ix_mpio[mp], sx, ej, ar, n]
        for (tp, ai, mp, sx, ej, ar), n in acum_inm.items()
    ]
    delitos_pon = sorted({k[0] for k in acum_pon})
    filas_pon = [
        [delitos_pon.index(dl), ai, ix_mpio[mp], sx, et, n]
        for (dl, ai, mp, sx, et), n in acum_pon.items()
    ]

    salida = {
        "meta": {
            "generado": pd.Timestamp.now().strftime("%Y-%m-%d"),
            "filas_leidas": dict(filas),
            "casos_por_tipo": {k[6:]: v for k, v in control.items() if k.startswith("tipo::")},
            "casos_ponal": {k[7:]: v for k, v in control.items() if k.startswith("ponal::")},
        },
        "anios": ANIOS,
        "municipios": municipios,
        "sexos": SEXOS,
        "areas": AREAS,
        "inmlcf": {
            "tipos": TIPOS_INMLCF,
            "edades": EDADES_JUD + [SIN],
            "campos": ["tipo", "anio", "mpio", "sexo", "edad", "area", "n"],
            "filas": filas_inm,
        },
        "ponal": {
            "delitos": delitos_pon,
            "etarios": ETARIOS,
            "campos": ["delito", "anio", "mpio", "sexo", "etario", "n"],
            "filas": filas_pon,
        },
    }

    os.makedirs(OUT, exist_ok=True)
    destino = os.path.join(OUT, "casos.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))

    print("\n=== CONTROL ===")
    for t in TIPOS_INMLCF:
        print("  {:<26} {:>10,}".format(t, control["tipo::" + t]))
    print("  {:<26} {:>10,}".format("TOTAL INMLCF", sum(control["tipo::" + t] for t in TIPOS_INMLCF)))
    for d in delitos_pon:
        print("  PONAL {:<20} {:>10,}".format(d, control["ponal::" + d]))
    print("\n  municipios: {:,}".format(len(municipios)))
    print("  filas INMLCF: {:,} | filas PONAL: {:,}".format(len(filas_inm), len(filas_pon)))
    print("  casos.json -> {:.1f} MB".format(os.path.getsize(destino) / 1e6))


if __name__ == "__main__":
    sys.exit(main())
