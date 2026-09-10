# -*- coding: utf-8 -*-
"""
Construye el cubo agregado que alimenta el dashboard de violencias y juventudes.

REGLA DURA: solo lee los archivos originales. Nunca los abre en modo escritura.
Salida: salida/cubo.json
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

ANIOS = list(range(2015, 2027))
IDX_ANIO = {a: i for i, a in enumerate(ANIOS)}

# --------------------------------------------------------------------------
# 1. Normalización de nombres de columna
# --------------------------------------------------------------------------


def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


ALIAS = {
    "anio": ["ano del hecho", "ano del hecho "],
    "mes": ["mes del hecho"],
    "dia": ["dia del hecho"],
    "hora": ["rango de hora del hecho x 3 horas", "rango de hora del hecho (x3 horas)"],
    "sexo": ["sexo de la victima"],
    "edad_judicial": ["grupo de edad judicial", "edad judicial"],
    "quinquenal": [
        "grupo de edad quinquenal",
        "grupo de edad de la victima",
    ],
    "ciclo": ["ciclo vital"],
    "cod_dpto": ["codigo dane departamento"],
    "cod_mpio": ["codigo dane municipio"],
    "dpto": ["departamento del hecho dane"],
    "mpio": ["municipio del hecho dane"],
    "localidad": ["localidad del hecho"],
    "zona": ["zona del hecho"],
    "escenario": ["escenario del hecho"],
    "mecanismo": [
        "mecanismo causal de la lesion fatal",
        "mecanismo causal de la lesion no fatal",
        "mecanismo causal",
    ],
    "agresor": ["presunto agresor detallado", "presunto agresor"],
    "escolaridad": ["escolaridad"],
    "estado_civil": ["estado civil"],
    "etnia": ["pertenencia etnica"],
    "circunstancia": [
        "circunstancia del hecho detallada",
        "circunstancia del hecho",
    ],
    "clasificacion": [
        "contexto del hecho",
        "contexto de violencia",
        "manera de muerte",
    ],
}
LOOKUP = {}
for canon, variants in ALIAS.items():
    for v in variants:
        LOOKUP[v] = canon

NULOS = {
    "",
    "sin informacion",
    "sin información",
    "sin info",
    "no sabe / no informa",
    "no habia sido implementada",
    "no había sido implementada",
    "sin dato",
    "no reporta",
    "nan",
    "none",
    "na",
    "-",
}
SIN = "Sin información"

# --------------------------------------------------------------------------
# 2. Fuentes: qué archivo aporta qué tipo de violencia
# --------------------------------------------------------------------------

HOM, SUI, INT, FAM, PAR, SEX = (
    "Homicidio",
    "Suicidio",
    "Violencia interpersonal",
    "Violencia intrafamiliar",
    "Violencia de pareja",
    "Violencia sexual",
)
TIPOS = [HOM, SUI, INT, FAM, PAR, SEX]

# En los archivos preliminares (2025-2026) una sola tabla mezcla todos los tipos:
# la columna "subtipo" dice cuál es. Este mapa la traduce a la categoría canónica.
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

FUENTES = [
    # (ruta, tipo fijo o None, preliminar)
    ("Presuntos_Homicidios._Colombia,_2015_a_2024._Cifras_definitivas_Nacional_20260827.csv", HOM, False),
    ("Violencia_interpersonal._Colombia,_años_2015_a_2024._Cifras_definitivas_Nacional_20260827.csv", INT, False),
    ("Violencia_intrafamiliar._Colombia,_años_2015_a_2024._Nacional_Cifras_definitivas_20260827.csv", FAM, False),
    ("Lesiones_por_Violencia_de_Pareja_en_Colombia_-_Histórico_Nacional_20260827.csv", PAR, False),
    (os.path.join(EXTRA, "INMLCF_presuntos_suicidios_2015_2024.csv"), SUI, False),
    (os.path.join(EXTRA, "INMLCF_examenes_presunto_delito_sexual_2015_2024.csv"), SEX, False),
    ("Lesiones_no_fatales_de_causa_externa_-_Información_preliminar_-_enero_de_2025_a_junio_de_2026_Nacional_20260827.csv", None, True),
    (os.path.join(EXTRA, "INMLCF_lesiones_fatales_preliminar_2025_jun2026.csv"), None, True),
]

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12,
}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
DIAS_N = {norm(d): d.capitalize() for d in DIAS}

# Tramos de edad: se conservan TODOS los que trae la fuente (Grupo de Edad
# judicial del INMLCF), sin colapsarlos. Así el usuario arma en el tablero
# cualquier rango que necesite (14-28, 14-34, 14-39...) combinando tramos,
# en vez de que el pipeline decida de antemano una agrupación fija.
ORDEN_JUD = [
    "(00 a 04)", "(05 a 09)", "(10 a 13)", "(14 a 17)", "(18 a 19)", "(20 a 24)",
    "(25 a 28)", "(29 a 34)", "(35 a 39)", "(40 a 44)", "(45 a 49)", "(50 a 54)",
    "(55 a 59)", "(60 a 64)", "(65 a 69)", "(70 a 74)", "(75 a 79)", "(80 y mas)",
]
# Variantes de grafía -> tramo canónico (algunas fuentes usan "(0 a 4)", etc.)
ALIAS_EDAD = {
    "(0 a 4)": "(00 a 04)", "(5 a 9)": "(05 a 09)",
    "(80 y m as)": "(80 y mas)",
}
EDAD_RESIDUO = {"por determinar"}  # se funde con "Sin información"

ARTICULOS = ("la ", "los ", "las ", "el ")


def clave_texto(v):
    """Clave estable para agrupar grafías distintas del mismo nombre.

    Sin ella, "Ciudad Bolivar" y "Ciudad Bolívar" o "Mártires" y "Los Mártires"
    se convertirían en territorios distintos.
    """
    t = norm(v)
    for a in ARTICULOS:
        if t.startswith(a):
            t = t[len(a):]
    return re.sub(r"[^a-z0-9]+", "", t) or "sininformacion"

# --------------------------------------------------------------------------
# 3. Definición de los cubos
#    Clave de filtro: (tipo, sexo, edad, ambito) + una variable de corte.
#    Los años van como arreglo denso de 12 posiciones -> muy compacto.
# --------------------------------------------------------------------------

# El territorio es un EJE DE FILTRO: cada departamento es un territorio y,
# dentro de Bogotá, cada localidad es el suyo. Así el filtro territorial alcanza
# a los paneles de desglose. Medido sobre los 2,3 millones de casos, cruzar
# también el día x hora y el mes por territorio dispararía el archivo a ~50 MB,
# así que esos dos se quedan a nivel Colombia / Bogotá, con aviso en el tablero.
CORTES_TERR = [
    "total", "mecanismo", "agresor", "escenario", "zona",
    "escolaridad", "estado_civil", "etnia", "circunstancia",
]
CORTES_AMB = ["diahora", "mes"]
CORTES = CORTES_TERR + CORTES_AMB

acumulado = {c: collections.defaultdict(lambda: [0] * len(ANIOS)) for c in CORTES}
acum_mpio = collections.defaultdict(lambda: [0] * len(ANIOS))
nombres_dpto = {}
nombres_terr = {}
control = collections.Counter()
filas_leidas = collections.Counter()


def limpiar(serie):
    s = serie.fillna("").astype(str).str.strip()
    s = s.mask(s.map(lambda x: norm(x) in NULOS), SIN)
    return s


def procesar(df, tipo_fijo, preliminar, etiqueta):
    df = df.rename(columns=lambda c: LOOKUP.get(norm(c), None))
    df = df.loc[:, [c for c in df.columns if c]]
    df = df.loc[:, ~df.columns.duplicated()]

    for col in set(ALIAS) - set(df.columns):
        df[col] = SIN
    for col in ALIAS:
        df[col] = limpiar(df[col])

    # Tipo de violencia
    if tipo_fijo:
        df["tipo"] = tipo_fijo
    else:
        df["tipo"] = df["clasificacion"].map(lambda v: MAPA_PRELIM.get(norm(v), ""))
        df = df[df["tipo"] != ""]
        if df.empty:
            return

    # Año: quitar separador de miles ("2,015" en violencia de pareja)
    anio = pd.to_numeric(
        df["anio"].str.replace(r"[^0-9]", "", regex=True), errors="coerce"
    )
    df["ai"] = anio.map(IDX_ANIO)
    df = df[df["ai"].notna()]
    if df.empty:
        return
    df["ai"] = df["ai"].astype(int)

    # Códigos DANE: quitar separador de miles y rellenar con ceros
    dpto = df["cod_dpto"].str.replace(r"[^0-9]", "", regex=True)
    df["cod_dpto"] = dpto.where(dpto != "", "00").str.zfill(2)
    mpio = df["cod_mpio"].str.replace(r"[^0-9]", "", regex=True)
    df["cod_mpio"] = mpio.where(mpio != "", "00000").str.zfill(5)

    # Edad: se conserva el tramo original del INMLCF (solo se normaliza grafía)
    jud = df["edad_judicial"].map(norm)
    jud = jud.map(lambda v: ALIAS_EDAD.get(v, v))
    df["edad"] = jud.where(jud.isin(ORDEN_JUD), SIN)
    df.loc[jud.isin(EDAD_RESIDUO), "edad"] = SIN

    # Sexo
    df["sexo"] = df["sexo"].where(df["sexo"].isin(["Hombre", "Mujer"]), SIN)

    # Mes y día
    df["mes"] = df["mes"].map(lambda v: MESES.get(norm(v), 0)).astype(str)
    df["dia"] = df["dia"].map(lambda v: DIAS_N.get(norm(v), SIN))
    df["hora"] = df["hora"].str.strip("()").str.strip()
    df["diahora"] = df["dia"] + "|" + df["hora"]

    # Departamento y municipio con nombre legible, para el mapa y el ranking
    df["dpto"] = df["cod_dpto"] + "|" + df["dpto"]
    df["mpio"] = df["cod_mpio"] + "|" + df["mpio"]
    df["total"] = "Total"

    # Territorio: el departamento, salvo dentro de Bogotá donde baja a localidad
    es_bog = df["cod_dpto"] == "11"
    df["terr"] = df["cod_dpto"]
    df.loc[es_bog, "terr"] = "L|" + df.loc[es_bog, "localidad"].map(clave_texto)
    df["ambito"] = "CO"
    for cod, nom in zip(df["cod_dpto"], df["dpto"]):
        nombres_dpto.setdefault(cod, nom)
    for t, cod, nom, loc in zip(df["terr"], df["cod_dpto"], df["dpto"], df["localidad"]):
        if t not in nombres_terr:
            nombres_terr[t] = (cod, loc if t.startswith("L|") else nom)

    control[etiqueta] += len(df)
    for t, n in df["tipo"].value_counts().items():
        control["tipo::" + t] += int(n)

    for corte in CORTES_TERR:
        g = df.groupby(["tipo", "sexo", "edad", "terr", corte, "ai"], observed=True).size()
        dest = acumulado[corte]
        for (tp, sx, ed, terr, val, ai), n in g.items():
            dest[(tp, sx, ed, terr, val)][ai] += int(n)

    bog = df[es_bog]
    for corte in CORTES_AMB:
        for amb, sub in (("CO", df), ("BOG", bog)):
            if sub.empty:
                continue
            g = sub.groupby(["tipo", "sexo", "edad", corte, "ai"], observed=True).size()
            dest = acumulado[corte]
            for (tp, sx, ed, val, ai), n in g.items():
                dest[(tp, sx, ed, amb, val)][ai] += int(n)

    g = df.groupby(["tipo", "sexo", "edad", "mpio", "ai"], observed=True).size()
    for (tp, sx, ed, mp, ai), n in g.items():
        acum_mpio[(tp, sx, ed, mp)][ai] += int(n)


def main():
    for ruta, tipo_fijo, prelim in FUENTES:
        path = ruta if os.path.isabs(ruta) else os.path.join(BASE, ruta)
        etiqueta = os.path.basename(path)[:60]
        if not os.path.exists(path):
            print("  !! falta:", etiqueta)
            continue
        print("Leyendo", etiqueta, "...", flush=True)
        enc = "utf-8"
        try:
            pd.read_csv(path, nrows=5, encoding=enc)
        except UnicodeDecodeError:
            enc = "latin-1"
        n = 0
        for chunk in pd.read_csv(
            path, dtype=str, chunksize=CHUNK, encoding=enc,
            on_bad_lines="skip", low_memory=False,
        ):
            n += len(chunk)
            procesar(chunk, tipo_fijo, prelim, etiqueta)
        filas_leidas[etiqueta] = n
        print("   filas leídas: {:,}  |  clasificadas: {:,}".format(n, control[etiqueta]))

    # ---------------- serializar ----------------
    edades = ORDEN_JUD + [SIN]

    # Territorios ordenados: primero los departamentos, luego las localidades
    terr_claves = sorted(nombres_terr, key=lambda t: (t.startswith("L|"), nombres_terr[t][0], t))
    dims = {
        "tipo": TIPOS,
        "sexo": ["Hombre", "Mujer", SIN],
        "edad": edades,
        "territorio": terr_claves,
        "ambito": ["CO", "BOG"],
        "anios": ANIOS,
    }
    ix = {k: {v: i for i, v in enumerate(vs)} for k, vs in dims.items()}

    cubos = {}
    for corte in CORTES:
        eje = "territorio" if corte in CORTES_TERR else "ambito"
        cats = sorted({k[4] for k in acumulado[corte]})
        if corte == "mes":
            cats = sorted(cats, key=lambda c: int(c) if c.isdigit() else 99)
        cix = {c: i for i, c in enumerate(cats)}
        filas = []
        for (tp, sx, ed, ej, val), arr in acumulado[corte].items():
            if not any(arr):
                continue
            filas.append([ix["tipo"][tp], ix["sexo"][sx], ix["edad"][ed],
                          ix[eje][ej], cix[val]] + arr)
        cubos[corte] = {"cats": cats, "eje": eje, "filas": filas}

    mun_cats = sorted({k[3] for k in acum_mpio})
    mix = {c: i for i, c in enumerate(mun_cats)}
    mun_filas = [
        [ix["tipo"][tp], ix["sexo"][sx], ix["edad"][ed], 0, mix[mp]] + arr
        for (tp, sx, ed, mp), arr in acum_mpio.items() if any(arr)
    ]

    salida = {
        "meta": {
            "fuente": "INMLCF - Instituto Nacional de Medicina Legal y Ciencias Forenses",
            "generado": pd.Timestamp.now().strftime("%Y-%m-%d"),
            "preliminar_desde": 2025,
            "filas_por_archivo": dict(filas_leidas),
            "clasificadas_por_tipo": {k[6:]: v for k, v in control.items() if k.startswith("tipo::")},
        },
        "dims": dims,
        "territorios": {
            "claves": terr_claves,
            "cats": [nombres_terr[t][1] for t in terr_claves],
            "dpto": [nombres_terr[t][0] for t in terr_claves],
            "esLoc": [1 if t.startswith("L|") else 0 for t in terr_claves],
        },
        "nombres_dpto": nombres_dpto,
        "cortes_territoriales": CORTES_TERR,
        "cubos": cubos,
        "municipios": {"cats": mun_cats, "filas": mun_filas},
    }

    os.makedirs(OUT, exist_ok=True)
    destino = os.path.join(OUT, "cubo.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))

    print("\n=== CONTROL DE INTEGRIDAD ===")
    for k, v in filas_leidas.items():
        print("  {:<62} leídas {:>9,}  clasificadas {:>9,}".format(k, v, control[k]))
    print("\n=== CASOS POR TIPO DE VIOLENCIA ===")
    for t in TIPOS:
        print("  {:<26} {:>10,}".format(t, control["tipo::" + t]))
    print("\n  total clasificado: {:,}".format(sum(control["tipo::" + t] for t in TIPOS)))
    print("\ncubo.json -> {:.1f} MB".format(os.path.getsize(destino) / 1e6))
    for c in CORTES:
        print("   {:<14} {:>6,} filas x {:>4} categorías".format(
            c, len(cubos[c]["filas"]), len(cubos[c]["cats"])))
    print("   {:<14} {:>6,} filas x {:>4} municipios".format(
        "municipios", len(mun_filas), len(mun_cats)))


if __name__ == "__main__":
    sys.exit(main())
