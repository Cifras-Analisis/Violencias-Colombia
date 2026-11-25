"""Encuesta de Convivencia y Seguridad Ciudadana (ECSC, DANE) -> salida/ecsc.json

Lee los microdatos originales (ZIP del catálogo de microdatos del DANE) sin
descomprimirlos a disco y calcula, por indicador, territorio y año:

    n    personas (u hogares) expandidas con FEX_C
    den  universo expandido del mismo indicador (personas de 15+, hogares,
         propietarios de vehículo o personas que frecuentan el lugar)
    cve  coeficiente de variación APROXIMADO (%), ver abajo

Años: la carpeta de cada edición se nombra por el año de referencia de la
victimización ("Durante {año}"). La percepción de inseguridad se pregunta en el
momento de la recolección, que es el año siguiente: se guarda con ese año
(anio + 1), igual que la publica el DANE.

Territorios: total nacional, cabecera, centros poblados y rural disperso, total
28 ciudades, total 13 ciudades y la cabecera de cada una de las 13 ciudades.
En 2016 la encuesta solo cubrió la zona urbana de 28 ciudades: no hay total
nacional ni zonas para ese año.

CVE: las bases públicas no traen estrato ni conglomerado de muestreo, así que el
CVE exacto del DANE no se puede recalcular. Se aproxima con
    CVE = sqrt(deff * (1 - p) / (n_ef * p))
donde n_ef es el tamaño efectivo de Kish del dominio y deff un efecto de
diseño calibrado contra los CVE publicados en el anexo oficial de la ECSC 2024
(año de referencia 2023). El valor es una aproximación, no la cifra del DANE.

Uso:  py scripts/build_ecsc.py
"""
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from glob import glob

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(RAIZ, "fuentes_adicionales", "Encuesta Seguridad y Convivencia DANE 2015-2025")
ANEXOS = os.path.join(DIR, "anexos")
SALIDA = os.path.join(RAIZ, "salida", "ecsc.json")

ANIOS = ["2016", "2018", "2019", "2020", "2021", "2023"]
PERSONA = ["DIRECTORIO", "SECUENCIA_ENCUESTA", "SECUENCIA_P", "ORDEN"]

CIUDADES = {
    "08001": "Barranquilla", "11001": "Bogotá D.C.", "68001": "Bucaramanga",
    "76001": "Cali", "13001": "Cartagena", "54001": "Cúcuta", "73001": "Ibagué",
    "17001": "Manizales", "05001": "Medellín", "23001": "Montería", "52001": "Pasto",
    "66001": "Pereira", "50001": "Villavicencio",
}
# Bogotá usa la misma clave ("11") que en las demás fuentes de series del tablero.
CLAVE_CIUDAD = {c: ("11" if c == "11001" else c) for c in CIUDADES}
TERRITORIOS = (
    [{"k": "COL", "l": "Total nacional"},
     {"k": "CAB", "l": "Cabeceras"},
     {"k": "CPRD", "l": "Centros poblados y rural disperso"},
     {"k": "T28", "l": "Total 28 ciudades"},
     {"k": "T13", "l": "Total 13 ciudades"}]
    + [{"k": CLAVE_CIUDAD[c], "l": n} for c, n in sorted(CIUDADES.items(), key=lambda x: x[1])]
)
NIVEL = {"COL": "agregado", "CAB": "agregado", "CPRD": "agregado", "T28": "agregado", "T13": "agregado"}

# Tramos judiciales del INMLCF; el primero empieza en 15 porque la ECSC solo
# pregunta a personas de 15 años y más (el INMLCF usa 14 a 17).
TRAMOS = [(15, 17), (18, 19), (20, 24), (25, 28), (29, 34), (35, 39), (40, 44), (45, 49),
          (50, 54), (55, 59), (60, 64), (65, 69), (70, 74), (75, 79), (80, 200)]
ETQ_TRAMO = [f"({a:02d} a {b:02d})" if b < 200 else "(80 y más)" for a, b in TRAMOS]
SIN = "Sin información"

UMBRAL_CVE = 15.0       # DANE: por encima de 15 % la estimación es solo descriptiva
UMBRAL_PREV = 1.0       # prevalencia baja: menos de 1 de cada 100


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


# ---------------------------------------------------------------- metadatos DDI
class DDI:
    """Etiquetas, categorías y archivo de cada variable, leídos del DDI del año."""

    def __init__(self, anio):
        ruta = os.path.join(DIR, anio, f"ECSC_{anio}_metadata_DDI.xml")
        r = ET.parse(ruta).getroot()
        n = r.tag.split("}")[0] + "}"
        archivos = {f.get("ID"): norm(f.findtext(n + "fileTxt/" + n + "fileName").replace(".NSDstat", ""))
                    for f in r.iter(n + "fileDscr")}
        self.vars = []
        for v in r.iter(n + "var"):
            cats = {}
            for c in v.iter(n + "catgry"):
                val = (c.findtext(n + "catValu") or "").strip()
                lab = (c.findtext(n + "labl") or "").strip()
                if val and lab:
                    cats[val] = lab
            self.vars.append({
                "nombre": v.get("name"),
                "etiqueta": (v.findtext(n + "labl") or "").strip().replace("\n", " "),
                "archivo": archivos.get(v.get("files"), ""),
                "cats": cats,
            })

    def buscar(self, patron, archivo=None, nombre=None):
        """Primera variable cuya etiqueta normalizada contiene `patron` (regex)."""
        for v in self.vars:
            if archivo and not re.search(archivo, v["archivo"]):
                continue
            if nombre and not re.fullmatch(nombre, v["nombre"]):
                continue
            if re.search(patron, norm(v["etiqueta"])):
                return v["nombre"]
        return None

    def info(self, nombre, archivo=None):
        for v in self.vars:
            if v["nombre"] == nombre and (archivo is None or re.search(archivo, v["archivo"])):
                return v
        return None


# ---------------------------------------------------------------- lectura de microdatos
class Microdatos:
    def __init__(self, anio):
        self.anio = anio
        self.miembros = {}
        for z in glob(os.path.join(DIR, anio, "*.zip")):
            with zipfile.ZipFile(z) as zf:
                for m in zf.namelist():
                    if m.lower().endswith(".dta"):
                        self.miembros[norm(os.path.basename(m)[:-4])] = (z, m)
        self._cache = {}

    def modulo(self, nombre_norm):
        # el archivo del DDI y el nombre en el ZIP coinciden salvo tildes y puntuación
        cand = [k for k in self.miembros if k == nombre_norm]
        if not cand:
            cand = [k for k in self.miembros if k.startswith(nombre_norm) or nombre_norm.startswith(k)]
        if not cand:
            raise KeyError(f"!! falta: módulo «{nombre_norm}» en {self.anio}")
        return sorted(cand, key=len)[0]

    def leer(self, nombre_norm, cols):
        k = self.modulo(nombre_norm)
        z, m = self.miembros[k]
        with zipfile.ZipFile(z) as zf:
            buf = io.BytesIO(zf.read(m))
        with pd.read_stata(buf, convert_categoricals=False, iterator=True) as rd:
            disponibles = set(rd.read(1).columns)
        buf.seek(0)
        usar = [c for c in dict.fromkeys(cols) if c in disponibles]
        return pd.read_stata(buf, columns=usar, convert_categoricals=False)

    def leer_csv(self, patron, cols):
        """Lee columnas de un CSV del ZIP (para módulos cuyo DTA es demasiado grande)."""
        for z in glob(os.path.join(DIR, self.anio, "*.zip")):
            with zipfile.ZipFile(z) as zf:
                for m in zf.namelist():
                    if m.lower().endswith(".csv") and re.search(patron, norm(os.path.basename(m))):
                        with zf.open(m) as fh:
                            cab = fh.readline().decode("utf-8-sig", "replace").strip().split(";")
                        usar = [c for c in dict.fromkeys(cols) if c in cab]
                        with zf.open(m) as fh:
                            return pd.read_csv(fh, sep=";", usecols=usar, encoding="utf-8-sig",
                                               dtype=str, low_memory=False)
        return None


def a_num(s):
    return pd.to_numeric(s, errors="coerce")


# ---------------------------------------------------------------- base por año
def construir_base(anio):
    """Una fila por persona de 15+ con todas las variables necesarias del año."""
    ddi = DDI(anio)
    md = Microdatos(anio)
    necesarias = set()
    resol = {}

    def var(clave, patron=None, archivo=None, nombre=None, obligatoria=False):
        """Resuelve una variable lógica por nombre fijo y/o etiqueta del DDI."""
        v = None
        if nombre and not patron:
            v = nombre if ddi.info(nombre, archivo) else None
        else:
            v = ddi.buscar(patron, archivo, nombre)
        if v is None and obligatoria:
            raise SystemExit(f"!! falta: variable «{clave}» en {anio}")
        resol[clave] = v
        if v:
            necesarias.add(v)
        return v

    # --- identificación
    var("sexo", r"^sexo$", nombre="P220", obligatoria=True)
    var("edad", r"anos cumplidos", nombre="P5785", obligatoria=True)
    # --- victimización (año de referencia)
    var("hurto_res", r"durante.*hurto a residen", nombre="P1392", obligatoria=True)
    var("hurto_gan", r"durante.*(vacas|ganado)", nombre="P1960")
    var("veh_prop", r"propietario", nombre="P522", obligatoria=True)
    var("hurto_veh", r"durante.*vehiculos fue hurtado", nombre="P1179", obligatoria=True)
    var("hurto_per", r"durante.*hurtaron un objeto personal", nombre="P1343", obligatoria=True)
    var("mismo_veh", r"mismo que acaba de reportar", nombre="P577")
    var("rina", r"durante.*rinas", nombre="P1315", obligatoria=True)
    var("extorsion", r"durante.*extorsionar", nombre="P1286", obligatoria=True)
    for i, n in enumerate(["P3115S1", "P3115S2", "P3115S3", "P3115S4"]):
        var(f"agr{i}", r".", nombre=n)
    var("agr_conoce", r"conocia a los agresores", nombre="P3313")
    var("agr_quien", r"agresores.*eran", nombre="P3314")
    # incidentes digitales: relación con quien lo cometió (puede marcar varias)
    for i in range(1, 11):
        var(f"dig_ag{i}", r".", nombre=f"P3275S{i}")
    # extorsión: quién intentó extorsionar (una respuesta)
    var("ext_quien", r"quien le intento extorsionar", nombre="P597")
    dig = ["P3306", "P3307", "P3308", "P3309", "P33010", "P33011", "P3312"]
    for n in dig:
        var("dig_" + n, r".", nombre=n)
    for i in range(1, 6):   # dispositivos usados para conectarse: universo de lo digital
        var(f"disp{i}", r".", nombre=f"P3305S{i}")
    # otros delitos: las letras cambian entre años, se buscan por etiqueta
    od = r"filtro|otros delitos"
    var("od_fraude", r"fraude o estafa", od, nombre=r"P(1976|1610)S\d+")
    var("od_amenazas", r"^b amenazas$", od, nombre=r"P(1976|1610)S\d+")
    var("od_acoso_mixto", r"acoso laboral psicologico sexual", od, nombre=r"P(1976|1610)S\d+")
    var("od_acoso_laboral", r"acoso laboral$", od, nombre=r"P(1976|1610)S\d+")
    var("od_acoso_escolar", r"acoso escolar", od, nombre=r"P(1976|1610)S\d+")
    var("od_acoso_sexual", r"^d acoso sexual$", od, nombre=r"P(1976|1610)S\d+")
    var("od_acoso_callejero", r"acoso sexual callejero", od, nombre=r"P(1976|1610)S\d+")
    var("od_violacion", r"^j violacion sexual$", od, nombre=r"P(1976|1610)S\d+")
    var("od_agresion_sexual", r"agresion sexual o violacion", od, nombre=r"P(1976|1610)S\d+")
    var("od_secuestro", r"secuestro", od, nombre=r"P(1976|1610)S\d+")
    var("od_desplazamiento", r"desplazamiento forzado", od, nombre=r"P(1976|1610)S\d+")
    # situaciones de acoso sexual (módulo de percepción, 2020+)
    sit = [v["nombre"] for v in ddi.vars if re.fullmatch(r"P3302S\d+", v["nombre"])]
    for n in sit:
        necesarias.add(n)
    resol["sit_acoso"] = sit
    # lugar y agresor de los módulos de víctimas
    var("rina_lugar", r"en que lugar se encontraba", nombre="P1311")
    var("rina_conoce", r"conocia a los agresores", nombre="P1298")
    var("rina_quien", r"agresores.*eran", nombre="P1297")
    var("hper_lugar", r"en que lugar ocurrio el ultimo o unico hurto", nombre="P1338")
    var("hveh_lugar", r"en que lugar se presento el hurto", nombre="P1256")
    # --- percepción (año de recolección)
    var("p_barrio_bin", r"como se siente.*barrio", nombre="P1362")
    var("p_ciudad_bin", r"como se siente.*(ciudad|municipio)", nombre="P1359")
    var("p_barrio", r"que tan seguro.*barrio o vereda$", nombre="P3105")
    var("p_ciudad", r"que tan seguro.*ciudad o municipio", nombre="P3107")
    var("p_noche", r"caminando solo.*noche", nombre="P3106")
    lugares = {
        "actividad": r"actividad principal", "parques": r"parques", "plazas": r"plazas de mercado",
        "transporte": r"transporte publico", "cajeros": r"cajeros", "via": r"^[a-z] en via publica",
        "rural": r"via rural", "puentes": r"puentes peatonales", "bares": r"discotecas",
    }
    for k, pat in lugares.items():
        var("pl_" + k, pat, nombre=r"P(3111|1356)S\d+")

    # --- leer y unir módulos: cada variable se lee del archivo que indica el DDI
    por_archivo = {}
    for v in necesarias:
        info = ddi.info(v)
        por_archivo.setdefault(info["archivo"], set()).add(v)

    pers = md.leer(norm("caracteristicas generales de las personas"),
                   PERSONA + ["FEX_C", resol["sexo"], resol["edad"]])
    for c in PERSONA:
        pers[c] = a_num(pers[c])
    pers["edad"] = a_num(pers[resol["edad"]])
    pers["sexo"] = a_num(pers[resol["sexo"]])
    pers["w"] = a_num(pers["FEX_C"])
    base = pers[pers["edad"] >= 15][PERSONA + ["edad", "sexo", "w"]].copy()

    viv = md.leer(norm("datos de la vivienda"), ["DIRECTORIO", "DEPMUNI", "CLASE", "Clase", "CIUDADES28"])
    viv["DIRECTORIO"] = a_num(viv["DIRECTORIO"])
    clase = viv["CLASE"] if "CLASE" in viv else (viv["Clase"] if "Clase" in viv else None)
    if clase is None:
        viv["cab"] = True
    else:
        s = clase.astype(str).str.strip().str.lower()
        viv["cab"] = s.str.startswith("cab") | s.isin(["1", "1.0"])
    viv["dm"] = a_num(viv["DEPMUNI"]).fillna(0).astype(int).astype(str).str.zfill(5)
    viv["c28"] = True if "CIUDADES28" not in viv else (a_num(viv["CIUDADES28"]) == 1)
    base = base.merge(viv[["DIRECTORIO", "dm", "cab", "c28"]], on="DIRECTORIO", how="left")
    if base["dm"].isna().any():
        raise SystemExit(f"!! {anio}: personas sin vivienda")

    hogar = ["DIRECTORIO", "SECUENCIA_ENCUESTA"] if anio == "2016" else ["DIRECTORIO", "SECUENCIA_P"]

    # módulo de problemas, desacuerdos, conflictos o disputas (bienal, 18+): se lee del CSV
    prob = {"prob_vif": "P1670S14A1_11", "prob_vsex": "P1670S14A1_10", "prob_educ": "P1670S12A1_6"}
    resol["prob"] = {}
    for clave, v in prob.items():
        info = ddi.info(v)
        if info and "problemas" in info["archivo"]:
            resol["prob"][clave] = v
    if resol["prob"]:
        dfp = md.leer_csv(r"problemas.*con priorizacion", PERSONA + list(resol["prob"].values()))
        if dfp is None:
            raise SystemExit(f"!! falta: CSV del módulo de problemas en {anio}")
        for c in dfp.columns:
            dfp[c] = a_num(dfp[c].str.strip().str.replace(",", ".", regex=False))
        dfp = dfp.drop_duplicates(PERSONA)
        dfp["prob_resp"] = True
        base = base.merge(dfp.rename(columns={v: k for k, v in resol["prob"].items()}),
                          on=PERSONA, how="left")
        base["prob_resp"] = base["prob_resp"].fillna(False).astype(bool)

    for arch, cols in por_archivo.items():
        if arch.startswith("caracteristicas generales de las personas"):
            continue
        df = md.leer(arch, PERSONA + sorted(cols))
        for c in df.columns:
            df[c] = a_num(df[c])
        cols_hog = [c for c in cols if c in (resol["hurto_res"], resol["hurto_gan"])]
        cols_per = [c for c in df.columns if c not in PERSONA and c not in cols_hog]
        if cols_per:
            dfp = df.drop_duplicates(PERSONA)[PERSONA + cols_per]
            base = base.merge(dfp, on=PERSONA, how="left")
        for c in cols_hog:
            # delito del hogar: se asigna a todas las personas de 15+ del hogar
            h = df.groupby(hogar)[c].apply(lambda s: (s == 1).any()).rename("hh_" + c).reset_index()
            h0 = df.groupby(hogar)[c].apply(lambda s: s.notna().any()).rename("hhr_" + c).reset_index()
            base = base.merge(h, on=hogar, how="left").merge(h0, on=hogar, how="left")
    base["hogar"] = base[hogar].astype(str).agg("-".join, axis=1)
    return base, resol, ddi


# ---------------------------------------------------------------- dominios
def dominios(base, anio):
    d = {}
    if anio != "2016":
        d["COL"] = np.ones(len(base), bool)
        d["CAB"] = base["cab"].to_numpy(bool)
        d["CPRD"] = ~base["cab"].to_numpy(bool)
        d["T28"] = (base["c28"].to_numpy(bool)) & base["cab"].to_numpy(bool)
        d["T13"] = base["dm"].isin(list(CIUDADES)).to_numpy() & base["cab"].to_numpy(bool)
    else:
        d["T28"] = np.ones(len(base), bool)
        d["T13"] = base["dm"].isin(list(CIUDADES)).to_numpy()
    for c, k in CLAVE_CIUDAD.items():
        m = (base["dm"] == c).to_numpy()
        if anio != "2016":
            m = m & base["cab"].to_numpy(bool)
        d[k] = m
    return d


def kish(w):
    s = w.sum()
    s2 = (w * w).sum()
    return (s * s / s2) if s2 > 0 else 0.0


def celda(w, ind, den, deff):
    """[n, den, cve] para una celda. ind y den son máscaras booleanas."""
    wd = w[den]
    D = float(wd.sum())
    if D <= 0:
        return None
    N = float(w[den & ind].sum())
    p = N / D
    cve = None
    if 0 < p < 1:
        ne = kish(wd)
        if ne > 0:
            cve = round(100 * np.sqrt(deff * (1 - p) / (ne * p)), 1)
    return [round(N), round(D), cve]


# ---------------------------------------------------------------- indicadores
def eq(base, col, *vals):
    if not col or col not in base:
        return None
    return base[col].isin(vals).to_numpy()


def cat_lugar(etq):
    e = norm(etq)
    if re.search(r"trabajo o estudio|actividad principal", e):
        return "Lugar de trabajo o estudio"
    if re.search(r"areas comunes", e):
        return "Áreas comunes del conjunto"
    if re.search(r"otra residencia|otras viviendas", e):
        return "Otra residencia o finca"
    if re.search(r"su residencia|parqueadero residencial|esta vivienda", e):
        return "Su residencia o finca"
    if re.search(r"transporte publico", e):
        return "Transporte público"
    if re.search(r"discoteca|bar|entretenimiento", e):
        return "Bar, discoteca o entretenimiento"
    if re.search(r"parqueadero", e):
        return "Parqueadero"
    if re.search(r"parque|recreativo", e):
        return "Parque o espacio recreativo"
    if re.search(r"comercial|plaza de mercado", e):
        return "Zona comercial o plaza de mercado"
    if re.search(r"rural|trocha|carretera", e):
        return "Vía rural o carretera"
    if re.search(r"calle|avenida|via publica", e):
        return "Calle o vía pública"
    if re.search(r"vehiculo", e):
        return "En un vehículo"
    return "Otro lugar"


AGRESOR = {1: "Familiar", 2: "Amigo(a)", 3: "Vecino(a)", 4: "Conocido(a)", 5: "Pareja o ex pareja"}


def serie_lugar(base, ddi, col):
    info = ddi.info(col)
    mapa = {}
    for val, lab in (info["cats"] if info else {}).items():
        try:
            mapa[float(val)] = cat_lugar(lab)
        except ValueError:
            pass
    return base[col].map(mapa).fillna(SIN)


# relación con el agresor en incidentes digitales: etiqueta del DDI -> categoría
AGR_DIGITAL = [("Pareja o ex pareja", r"esposo|pareja|novio"), ("Amigo(a)", r"amigo"),
               ("Familiar", r"familiar"), ("Compañero(a) de estudios", r"estudios"),
               ("Compañero(a) de trabajo", r"trabajaba"), ("Vecino(a)", r"vecino"),
               ("Desconocido(a)", r"desconocid|ninguna relacion"), ("Otra relación", r"otra")]
EXTORSOR = [("Seguridad informal o comunitaria", r"seguridad (informal|comunitaria)"),
            ("Persona particular", r"persona particular"), ("Combo o pandilla", r"combo|pandilla"),
            ("Grupo armado organizado o banda criminal", r"grupos? armad|bacrim|banda criminal"),
            ("Guerrilla", r"guerrilla"), ("Alguien desde la cárcel", r"carcel"),
            ("No sabe / no responde", r"no sabe|no responde")]


def mascaras_digital(base, ddi, resol, ind):
    """Una máscara por relación (las respuestas no son excluyentes). Quien fue víctima
    y no marcó ninguna queda en «Sin información»."""
    out, alguna = {}, np.zeros(len(base), bool)
    for i in range(1, 11):
        c = resol.get(f"dig_ag{i}")
        if not c or c not in base:
            continue
        info = ddi.info(c) or {}
        et = norm(info.get("etiqueta", ""))
        cat = next((g for g, rx in AGR_DIGITAL if re.search(rx, et)), None)
        if not cat:
            continue
        m = (base[c] == 1).to_numpy()
        out[cat] = out.get(cat, np.zeros(len(base), bool)) | m
        alguna |= m
    if not out:
        return None
    out[SIN] = ind & ~alguna
    return out


def serie_extorsor(base, ddi, col):
    info = ddi.info(col) or {}
    mapa = {}
    for val, lab in info.get("cats", {}).items():
        cat = next((g for g, rx in EXTORSOR if re.search(rx, norm(lab))), None)
        try:
            mapa[float(val)] = cat or "Otro"
        except ValueError:
            pass
    return base[col].map(mapa).fillna(SIN)


def serie_agresor(base, conoce, quien):
    s = pd.Series(SIN, index=base.index)
    if conoce in base:
        s[base[conoce] == 2] = "Desconocido(a)"
    if quien in base:
        for k, v in AGRESOR.items():
            s[base[quien] == k] = v
    return s


def indicadores_anio(base, resol, ddi, anio):
    """Lista de (id, máscara indicador, máscara denominador, extras)."""
    r = resol
    out = {}
    todos = np.ones(len(base), bool)
    hog_res = base.get("hh_" + str(r["hurto_res"]))
    hog_gan = base.get("hh_" + str(r["hurto_gan"])) if r["hurto_gan"] else None

    def m(col, *v):
        return eq(base, col, *v)

    hres = hog_res.fillna(False).to_numpy(bool) if hog_res is not None else None
    hgan = hog_gan.fillna(False).to_numpy(bool) if hog_gan is not None else None
    hper = m(r["hurto_per"], 1)
    if r["mismo_veh"]:
        hper_dane = hper & ~m(r["mismo_veh"], 1)
    else:
        hper_dane = hper
    hveh = m(r["hurto_veh"], 1)
    rina = m(r["rina"], 1)
    ext = m(r["extorsion"], 1)
    digs = [m(r["dig_" + n], 1) for n in ["P3306", "P3307", "P3308", "P3309", "P33010", "P33011", "P3312"]
            if r.get("dig_" + n)]
    dig = np.any(digs, axis=0) if digs else None
    agrs = [m(r[f"agr{i}"], 1) for i in range(4) if r.get(f"agr{i}")]
    agr = np.any(agrs, axis=0) if agrs else None

    # victimización general con la definición del DANE para cada año: hurtos a
    # personas, vehículos, residencia y ganado (estos dos del hogar), riñas,
    # extorsión e incidentes digitales (estos desde 2020).
    vict = hper | hveh | rina | ext
    if hres is not None:
        vict = vict | hres
    if hgan is not None:
        vict = vict | hgan
    if dig is not None and int(anio) >= 2020:
        vict = vict | dig
    out["victimizacion"] = (vict, todos)
    # el DANE no cuenta como hurto a personas el que ya se reportó con el del vehículo
    out["hurto_personas"] = (hper_dane, todos)
    # hogares: una fila por hogar (la primera persona de 15+)
    primero = ~base.duplicated("hogar").to_numpy()
    if hres is not None:
        out["hurto_residencia"] = (hres, primero)
    if hgan is not None and base["hhr_" + r["hurto_gan"]].fillna(False).any():
        out["hurto_ganado"] = (hgan, primero)
    prop = m(r["veh_prop"], 1)
    out["hurto_vehiculos"] = (hveh, prop)
    out["rinas"] = (rina, todos)
    if agr is not None:
        out["agresion_fisica"] = (agr, todos)
    out["extorsion"] = (ext, todos)
    for k in ["od_amenazas", "od_fraude", "od_acoso_mixto", "od_acoso_laboral", "od_acoso_escolar",
              "od_acoso_sexual", "od_acoso_callejero", "od_violacion", "od_agresion_sexual",
              "od_secuestro", "od_desplazamiento"]:
        if r.get(k):
            out[k[3:]] = (m(r[k], 1), todos)
    if dig is not None:
        disp = [m(r[f"disp{i}"], 1) for i in range(1, 6) if r.get(f"disp{i}")]
        usuarios = np.any(disp, axis=0) if disp else todos
        out["digital"] = (dig, usuarios)
    # módulo de problemas (bienal, personas de 18+ que respondieron el módulo)
    if r.get("prob"):
        resp = base["prob_resp"].to_numpy(bool) & (base["edad"] >= 18).to_numpy()
        for clave in r["prob"]:
            out[clave] = (eq(base, clave, 1), resp)
    if r["sit_acoso"]:
        sit = np.any([m(c, 1) for c in r["sit_acoso"]], axis=0)
        resp = np.any([base[c].notna().to_numpy() for c in r["sit_acoso"]], axis=0)
        if resp.any():
            out["situaciones_acoso_sexual"] = (sit, todos)
    # hogar y pareja
    if agr is not None and r["agr_quien"]:
        out["agresion_familiar"] = (agr & m(r["agr_quien"], 1), todos)
        out["agresion_pareja"] = (agr & m(r["agr_quien"], 5), todos)
    if r["rina_quien"]:
        out["rina_familiar_pareja"] = (rina & m(r["rina_quien"], 1, 5), todos)
    lug_rina = serie_lugar(base, ddi, r["rina_lugar"]) if r["rina_lugar"] else None
    if lug_rina is not None:
        out["rina_residencia"] = (rina & lug_rina.isin(["Su residencia o finca", "Áreas comunes del conjunto"]).to_numpy(), todos)
        out["rina_trabajo_estudio"] = (rina & (lug_rina == "Lugar de trabajo o estudio").to_numpy(), todos)
    lug_hper = serie_lugar(base, ddi, r["hper_lugar"]) if r["hper_lugar"] else None
    if lug_hper is not None:
        out["hurto_trabajo_estudio"] = (hper & (lug_hper == "Lugar de trabajo o estudio").to_numpy(), todos)

    # percepción: inseguro o muy inseguro (escala de 4 desde 2019); antes, «inseguro»
    if r["p_ciudad"]:
        out["p_ciudad"] = (m(r["p_ciudad"], 3, 4), m(r["p_ciudad"], 1, 2, 3, 4))
    elif r["p_ciudad_bin"]:
        out["p_ciudad"] = (m(r["p_ciudad_bin"], 2), m(r["p_ciudad_bin"], 1, 2))
    if r["p_barrio"]:
        out["p_barrio"] = (m(r["p_barrio"], 3, 4), m(r["p_barrio"], 1, 2, 3, 4))
    elif r["p_barrio_bin"]:
        out["p_barrio"] = (m(r["p_barrio_bin"], 2), m(r["p_barrio_bin"], 1, 2))
    if r["p_noche"]:
        out["p_noche"] = (m(r["p_noche"], 3, 4), m(r["p_noche"], 1, 2, 3, 4))
    for k in ["actividad", "parques", "plazas", "transporte", "cajeros", "via", "rural", "puentes", "bares"]:
        c = r.get("pl_" + k)
        if not c:
            continue
        if c.startswith("P1356"):   # 1 seguro, 2 inseguro, 3 no frecuenta
            out["pl_" + k] = (m(c, 2), m(c, 1, 2))
        else:                        # 1-4 escala, 5 no frecuenta
            out["pl_" + k] = (m(c, 3, 4), m(c, 1, 2, 3, 4))

    desg = {
        "lugar": {"rinas": lug_rina, "hurto_personas": lug_hper,
                  "hurto_vehiculos": serie_lugar(base, ddi, r["hveh_lugar"]) if r["hveh_lugar"] else None},
        "agresor": {"rinas": serie_agresor(base, r["rina_conoce"], r["rina_quien"]) if r["rina_quien"] else None,
                    "agresion_fisica": serie_agresor(base, r["agr_conoce"], r["agr_quien"]) if r["agr_quien"] else None,
                    "extorsion": serie_extorsor(base, ddi, r["ext_quien"]) if r.get("ext_quien") else None,
                    "digital": (mascaras_digital(base, ddi, r, out["digital"][0])
                                if "digital" in out else None)},
    }
    return out, desg


# ---------------------------------------------------------------- catálogo de indicadores
CATALOGO = [
    # id, nombre, grupo, unidad, tipo, definición
    ("victimizacion", "Victimización general", "Victimización general", "persona", "victimizacion",
     "Personas de 15 años y más que sufrieron al menos un delito en el año: hurto a personas, a vehículos "
     "(incluye bicicletas), a residencia y de ganado (estos dos se asignan a todas las personas del hogar), "
     "riñas y peleas, extorsión o intento de extorsión y, desde 2020, incidentes de seguridad digital. "
     "Es la definición del DANE."),
    ("hurto_personas", "Hurto a personas", "Hurtos", "persona", "victimizacion",
     "Personas de 15+ a quienes les hurtaron un objeto personal durante el año."),
    ("hurto_residencia", "Hurto a residencias", "Hurtos", "hogar", "victimizacion",
     "Hogares que sufrieron hurto a la residencia durante el año (porcentaje sobre hogares)."),
    ("hurto_ganado", "Hurto de ganado, semovientes o aves", "Hurtos", "hogar", "victimizacion",
     "Hogares que sufrieron hurto de ganado, semovientes o aves de corral (porcentaje sobre hogares)."),
    ("hurto_vehiculos", "Hurto de vehículos (incluye bicicletas)", "Hurtos", "propietario", "victimizacion",
     "Propietarios de algún vehículo (automóvil, moto, bicicleta o vehículo agrícola) a quienes les hurtaron "
     "un vehículo o una parte. Porcentaje sobre propietarios; desde 2021 el DANE publica las bicicletas aparte."),
    ("rinas", "Riñas y peleas", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ que se vieron involucradas en riñas o peleas con violencia física."),
    ("agresion_fisica", "Agresión física", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ a quienes alguien conocido o desconocido empujó, golpeó, agredió con un objeto o "
     "arma, o sometió a otra agresión física. Se pregunta desde 2019."),
    ("amenazas", "Amenazas", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ que reportan haber sufrido amenazas (pregunta de «otros delitos»)."),
    ("extorsion", "Extorsión o intento de extorsión", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ a quienes extorsionaron o intentaron extorsionar."),
    ("secuestro", "Secuestro", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ que reportan secuestro (pregunta de «otros delitos»). Prevalencia muy baja."),
    ("desplazamiento", "Desplazamiento forzado", "Agresiones y amenazas", "persona", "victimizacion",
     "Personas de 15+ que reportan desplazamiento forzado (pregunta de «otros delitos»)."),
    ("acoso_callejero", "Acoso sexual callejero", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que reportan acoso sexual en la calle o en espacios públicos por parte de personas "
     "desconocidas. Se pregunta así desde 2020."),
    ("acoso_sexual", "Acoso sexual (2019)", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que reportan acoso sexual. Formulación usada solo en 2019; no es comparable con "
     "el acoso callejero de 2020 en adelante."),
    ("violacion", "Violación sexual (2019)", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que reportan violación sexual. Formulación usada solo en 2019."),
    ("agresion_sexual", "Agresión sexual o violación", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que reportan agresión sexual o violación (otro acto sexual forzado o violento, acoso "
     "sexual por parte de personas conocidas). Formulación de 2020-2021; en 2023 no se preguntó."),
    ("situaciones_acoso_sexual", "Situaciones de acoso sexual", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que vivieron al menos una situación incómoda de naturaleza sexual: comentarios, "
     "seguimiento, tocamientos, propuestas, mensajes o exhibicionismo. Desde 2020."),
    ("acoso_mixto", "Acoso laboral, psicológico o sexual (2016-2018)", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 15+ que reportan acoso laboral, psicológico o sexual. Formulación de 2016-2018, que no "
     "separa los tipos de acoso."),
    ("agresion_familiar", "Agresión física por un familiar", "Hogar y pareja", "persona", "victimizacion",
     "Personas de 15+ que sufrieron agresión física y señalan como agresor a un familiar. Desde 2020."),
    ("agresion_pareja", "Agresión física por pareja o ex pareja", "Hogar y pareja", "persona", "victimizacion",
     "Personas de 15+ que sufrieron agresión física y señalan como agresor a su pareja o ex pareja. Desde 2020."),
    ("rina_familiar_pareja", "Riña con familiar o pareja", "Hogar y pareja", "persona", "victimizacion",
     "Personas de 15+ involucradas en riñas o peleas en las que el agresor fue un familiar o la pareja "
     "o ex pareja (último o único hecho)."),
    ("rina_residencia", "Riña en la residencia", "Hogar y pareja", "persona", "victimizacion",
     "Personas de 15+ involucradas en riñas o peleas ocurridas en su residencia o en las áreas comunes "
     "del conjunto (último o único hecho)."),
    ("prob_vif", "Violencia intrafamiliar (problema declarado)", "Hogar y pareja", "persona", "victimizacion",
     "Personas de 18+ que declaran un problema, desacuerdo o conflicto por violencia intrafamiliar en los dos "
     "años anteriores (módulo bienal de necesidades jurídicas; el año indica el final del periodo). Desde 2021. "
     "Muestra muy pequeña: casi todas las cifras tienen CVE alto."),
    ("prob_vsex", "Violencia o abuso sexual (problema declarado)", "Violencia sexual y acoso", "persona", "victimizacion",
     "Personas de 18+ que declaran un problema por violencia sexual (2019: «abuso sexual») en los dos años "
     "anteriores. Módulo bienal de necesidades jurídicas; muestra muy pequeña."),
    ("acoso_escolar", "Acoso escolar (matoneo)", "Entornos educativos", "persona", "victimizacion",
     "Personas de 15+ que reportan acoso escolar (matoneo o bullying). El denominador es toda la "
     "población de 15+, no solo quienes estudian."),
    ("prob_educ", "Ambiente educativo: matoneo, bullying o violencia (problema declarado)", "Entornos educativos",
     "persona", "victimizacion",
     "Personas de 18+ que declaran un problema con el servicio educativo por el ambiente (matoneo, bullying o "
     "violencia) en los dos años anteriores. Módulo bienal; muestra muy pequeña."),
    ("hurto_trabajo_estudio", "Hurto en el lugar de trabajo o estudio", "Entornos educativos", "persona", "victimizacion",
     "Personas de 15+ cuyo último o único hurto ocurrió donde trabajan o estudian. La encuesta no separa "
     "trabajo de estudio."),
    ("rina_trabajo_estudio", "Riña en el lugar de trabajo o estudio", "Entornos educativos", "persona", "victimizacion",
     "Personas de 15+ cuya última o única riña ocurrió donde trabajan o estudian. La encuesta no separa "
     "trabajo de estudio."),
    ("digital", "Incidentes de seguridad digital", "Digital y patrimonio", "persona", "victimizacion",
     "Personas de 15+ con al menos un incidente digital: virus, hackeo de correo o redes, suplantación, "
     "malware, ransomware, fraude bancario electrónico u otro. Desde 2020."),
    ("fraude", "Fraude o estafa", "Digital y patrimonio", "persona", "victimizacion",
     "Personas de 15+ que reportan fraude o estafa (pregunta de «otros delitos»)."),
    ("acoso_laboral", "Acoso laboral", "Digital y patrimonio", "persona", "victimizacion",
     "Personas de 15+ que reportan acoso laboral. Desde 2019."),
    # percepción
    ("p_ciudad", "Inseguridad en la ciudad o municipio", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras o muy inseguras en su ciudad o municipio. Es el indicador "
     "general de percepción del DANE."),
    ("p_barrio", "Inseguridad en el barrio o vereda", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras o muy inseguras en su barrio o vereda."),
    ("p_noche", "Inseguridad al caminar solo(a) de noche en el barrio", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras o muy inseguras caminando solas de noche en su barrio o vereda."),
    ("pl_actividad", "Inseguridad donde realiza su actividad principal", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras donde trabajan, estudian o realizan su actividad principal."),
    ("pl_parques", "Inseguridad en parques y espacios recreativos", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes frecuentan parques, espacios recreativos o deportivos."),
    ("pl_plazas", "Inseguridad en plazas de mercado y calles comerciales", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes frecuentan plazas de mercado o calles comerciales."),
    ("pl_transporte", "Inseguridad en el transporte público", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes usan transporte público (incluye paraderos y estaciones)."),
    ("pl_cajeros", "Inseguridad en cajeros en vía pública", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes usan cajeros automáticos en vía pública."),
    ("pl_via", "Inseguridad en la vía pública", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras en la vía pública."),
    ("pl_rural", "Inseguridad en vías rurales o carreteras", "Percepción de inseguridad", "persona", "percepcion",
     "Personas de 15+ que se sienten inseguras en vías rurales, trochas o carreteras. Desde 2019."),
    ("pl_puentes", "Inseguridad en puentes peatonales", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes usan puentes peatonales."),
    ("pl_bares", "Inseguridad en bares, discotecas y sitios de entretenimiento", "Percepción de inseguridad", "persona", "percepcion",
     "Porcentaje sobre quienes frecuentan bares, discotecas, tiendas o sitios de entretenimiento."),
]


# ---------------------------------------------------------------- calibración del CVE
def leer_anexo_2023():
    """CVE y % oficiales del anexo ECSC 2024 (referencia 2023): cuadro 1 y cuadro 5."""
    import openpyxl
    ruta = os.path.join(ANEXOS, "anex-ECSC-2024.xlsx")
    if not os.path.exists(ruta):
        print("!! falta:", ruta)
        return []
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    filas = []
    dom1 = ["COL", "CAB", "CPRD", "T28", "T13"]
    mapa1 = {"victimizacion": "VICTIMIZACI", "hurto_residencia": "Hurto Residencia",
             "hurto_personas": "Hurto personas", "rinas": "Riñas y peleas",
             "extorsion": "Extorsión", "digital": "Incidentes de seguridad digital"}
    en_tasas = False
    for r in wb["Cuadro 1"].iter_rows(values_only=True):
        r = [c for c in r if c not in (None, "")]
        if r and r[0] == "Tasas":
            en_tasas = True
        if not en_tasas or not r or not isinstance(r[0], str):
            continue
        if r[0].strip().startswith(("DENUNCIA", "Denuncia")):
            break
        for k, pat in mapa1.items():
            if r[0].strip().startswith(pat):
                for i, d in enumerate(dom1):
                    try:
                        filas.append((k, d, float(r[1 + 4 * i]), float(r[2 + 4 * i])))
                    except (IndexError, ValueError, TypeError):
                        pass
    nombres = {norm(v): CLAVE_CIUDAD[c] for c, v in CIUDADES.items()}
    nombres[norm("Bogotá D.C.")] = "11"
    for r in wb["Cuadro 5"].iter_rows(values_only=True):
        r = [c for c in r if c not in (None, "")]
        if r and isinstance(r[0], str) and norm(r[0]) in nombres:
            try:
                filas.append(("victimizacion", nombres[norm(r[0])], float(r[2]), float(r[3])))
            except (IndexError, ValueError, TypeError):
                pass
    return filas


def leer_victimizacion_anexos():
    """% nacional de victimización publicado en cada anexo histórico (cuadro 1)."""
    out = {}
    for ruta in sorted(glob(os.path.join(ANEXOS, "anexos_ecsc_*.xls*"))):
        ed = re.search(r"(\d{4})", os.path.basename(ruta)).group(1)
        try:
            if ruta.endswith(".xls"):
                import xlrd
                wb = xlrd.open_workbook(ruta)
                hojas = [[wb.sheet_by_index(i).row_values(j) for j in range(wb.sheet_by_index(i).nrows)]
                         for i in range(wb.nsheets) if norm(wb.sheet_by_index(i).name) == "cuadro 1"]
            else:
                import openpyxl
                wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
                hojas = [list(wb[s].iter_rows(values_only=True)) for s in wb.sheetnames if norm(s) == "cuadro 1"]
        except Exception as e:  # noqa: BLE001
            print(f"   anexo {ed}: no se pudo leer ({e})")
            continue
        for filas in hojas:
            vistos = 0
            for r in filas:
                r = [c for c in r if c not in (None, "")]
                if r and isinstance(r[0], str) and r[0].strip().upper().startswith("VICTIMIZACI"):
                    vistos += 1
                    # la segunda aparición es la tabla de tasas (%)
                    if vistos >= 2 and len(r) > 2 and isinstance(r[1], (int, float)) and r[1] < 100:
                        out.setdefault(ed, []).append((r[0].strip(), float(r[1]), float(r[2])))
    return out


# ---------------------------------------------------------------- principal
def main():
    if not os.path.isdir(DIR):
        raise SystemExit("!! falta: " + DIR)
    bases = {}
    for a in ANIOS:
        print(f"-- {a}: leyendo microdatos")
        bases[a] = construir_base(a)

    # 1) estimaciones con deff = 1 (Kish) para 2023 y calibración contra el anexo
    calib = leer_anexo_2023()
    base23, res23, ddi23 = bases["2023"]
    ind23, _ = indicadores_anio(base23, res23, ddi23, "2023")
    dom23 = dominios(base23, "2023")
    w23 = base23["w"].to_numpy(float)
    razones = {"agregado": [], "ciudad": []}
    print("-- calibración del CVE con el anexo oficial 2023 (% propio / % DANE, CVE Kish / CVE DANE)")
    for k, d, p_of, cve_of in calib:
        if k not in ind23 or d not in dom23:
            continue
        ind, den = ind23[k]
        c = celda(w23, ind, den & dom23[d], 1.0)
        if not c or not c[2]:
            continue
        p = c[0] / c[1] * 100
        nivel = NIVEL.get(d, "ciudad")
        if cve_of > 0:
            razones[nivel].append((cve_of / c[2]) ** 2)
        marca = "  !! difiere:" if abs(p - p_of) > 0.5 else ""
        print(f"   {k:18} {d:5} {p:6.2f} / {p_of:6.2f}   {c[2]:5.1f} / {cve_of:5.1f}{marca}")
    deff = {nv: (round(float(np.median(v)), 2) if v else 2.0) for nv, v in razones.items()}
    print(f"   deff calibrado: {deff}")

    # 2) todas las celdas
    catalogo = {c[0]: c for c in CATALOGO}
    datos = {k: {} for k in catalogo}
    desg = {k: {} for k in catalogo}
    nobs = {k: {} for k in catalogo}
    for a in ANIOS:
        base, resol, ddi = bases[a]
        ind_a, desg_a = indicadores_anio(base, resol, ddi, a)
        dom = dominios(base, a)
        w = base["w"].to_numpy(float)
        sexo = base["sexo"].map({1: "Hombre", 2: "Mujer"}).fillna(SIN).to_numpy()
        edad = base["edad"].to_numpy(float)
        tramo = np.full(len(base), SIN, dtype=object)
        for (lo, hi), et in zip(TRAMOS, ETQ_TRAMO):
            tramo[(edad >= lo) & (edad <= hi)] = et
        for k, (ind, den) in ind_a.items():
            if k not in catalogo:
                print(f"   (sin catálogo: {k})")
                continue
            if ind is None or den is None or not den.any():
                continue
            tipo = catalogo[k][4]
            anio = str(int(a) + 1) if tipo == "percepcion" else a
            unidad = catalogo[k][3]
            for t, mt in dom.items():
                dd = den & mt
                if not dd.any():
                    continue
                c = celda(w, ind, dd, deff[NIVEL.get(t, "ciudad")])
                if c is None:
                    continue
                datos[k].setdefault(t, {})[anio] = c
                nobs[k].setdefault(t, {})[anio] = int(dd.sum())
                if unidad == "hogar":
                    continue
                # el cruce sexo × edad permite comparar, p. ej., juventud por sexo
                sexoedad = np.array([x + "|" + y for x, y in zip(sexo, tramo)], dtype=object)
                dims = {"sexo": (sexo, "categoria"), "edad": (tramo, "categoria"),
                        "sexoedad": (sexoedad, "categoria")}
                for dim in ("lugar", "agresor"):
                    s = desg_a[dim].get(k)
                    if s is not None:
                        dims[dim] = (s if isinstance(s, dict) else s.to_numpy(), "total")
                for dim, (vals, base_den) in dims.items():
                    cel = {}
                    if isinstance(vals, dict):
                        for cat, mk in vals.items():
                            cc = celda(w, ind & mk, dd, deff[NIVEL.get(t, "ciudad")])
                            if cc and cc[0] > 0:
                                cel[cat] = cc
                        if cel:
                            desg[k].setdefault(dim, {}).setdefault(t, {})[anio] = cel
                        continue
                    for cat in pd.unique(vals[dd]):
                        mc = vals == cat
                        if base_den == "categoria":
                            cc = celda(w, ind, dd & mc, deff[NIVEL.get(t, "ciudad")])
                        else:
                            cc = celda(w, ind & mc, dd, deff[NIVEL.get(t, "ciudad")])
                        # en sexo y edad la celda vale aunque no haya casos: su
                        # denominador hace falta para sumar categorías
                        if cc and (cc[0] > 0 or base_den == "categoria"):
                            cel[str(cat)] = cc
                    if cel:
                        desg[k].setdefault(dim, {}).setdefault(t, {})[anio] = cel
        print(f"-- {a}: {len(ind_a)} indicadores")

    # 3) validación contra los anexos históricos
    print("-- victimización nacional frente a los anexos históricos del DANE (el anexo de cada edición")
    print("   puede usar otra definición; se muestran para revisión):")
    hist = leer_victimizacion_anexos()
    for ed, filas in sorted(hist.items()):
        for et, p, cve in filas:
            print(f"   anexo {ed}: {et[:60]:60} {p:6.2f}  cve {cve}")
    for a in ANIOS:
        v = datos["victimizacion"].get("COL" if a != "2016" else "T28", {}).get(a)
        if v:
            print(f"   propio {a} ({'COL' if a != '2016' else 'T28'}): {v[0] / v[1] * 100:6.2f}  cve≈{v[2]}")

    # 4) salida
    indicadores = []
    for k, nombre, grupo, unidad, tipo, defin in CATALOGO:
        if not datos[k]:
            print(f"   (sin datos: {k})")
            continue
        anios = sorted({a for t in datos[k].values() for a in t})
        indicadores.append({
            "id": k, "nombre": nombre, "grupo": grupo, "unidad": unidad, "tipo": tipo,
            "definicion": defin, "anios": anios,
            "datos": datos[k], "nobs": nobs[k], "desglose": desg[k],
        })
    salida = {
        "meta": {
            "fuente": "DANE, Encuesta de Convivencia y Seguridad Ciudadana (ECSC), microdatos.",
            "anios_victimizacion": ANIOS,
            "deff": deff,
            "umbral_cve": UMBRAL_CVE,
            "umbral_prevalencia": UMBRAL_PREV,
            "tramos_edad": ETQ_TRAMO,
            "nota_cve": "CVE aproximado: Kish con efecto de diseño calibrado contra el anexo oficial ECSC 2024.",
        },
        "territorios": TERRITORIOS,
        "indicadores": indicadores,
    }
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print(f"-> {SALIDA}  ({os.path.getsize(SALIDA) / 1e6:.1f} MB, {len(indicadores)} indicadores)")


if __name__ == "__main__":
    main()
