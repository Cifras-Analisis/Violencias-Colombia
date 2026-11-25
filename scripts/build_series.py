# -*- coding: utf-8 -*-
"""Construye salida/series.json: las «fuentes de series» que se integran al tablero
de tasas como pestañas adicionales (FGN, ICBF PARD, SIUCE y los informes PDF).

Modelo uniforme por fuente:
  { id, nombre, corto, descripcion, aviso, tasa (bool), tasaIcono/unidad,
    territorios: [{k,l}],            # "COL"=nacional, o código DANE 2 dígitos (Bogotá="11")
    pob: {territorio: {anio: n}},    # solo si tasa=True
    indicadores: [{nombre, definicion, series: {territorio: {anio: n}}}] }

Denominadores:
  - Población general (DANE) para las tasas de FGN.
  - Población NNA 0-17 (DANE) para las tasas de ICBF PARD.
  - Matrícula de primaria, secundaria y media (MEN) para las tasas del SIUCE.
  El resto de las fuentes (SED, Procuraduría, INDEPAZ, Defensoría) va en cifras
  absolutas (sin denominador poblacional válido).

Entradas: salida/fgn.json, salida/poblacion.json, salida/matricula.json,
          salida/pard_motivos.json, test_outputs/datos_violencias.json,
          test_outputs/tablas_informes.json.
"""
import json
import os
import re
import unicodedata
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "salida")
TO = os.path.join(BASE, "test_outputs")


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace(",", " ").replace(".", " ").replace("-", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- nombres de dpto
COD2NAME = {
    "05": "Antioquia", "08": "Atlántico", "11": "Bogotá D.C.", "13": "Bolívar",
    "15": "Boyacá", "17": "Caldas", "18": "Caquetá", "19": "Cauca",
    "20": "Cesar", "23": "Córdoba", "25": "Cundinamarca", "27": "Chocó",
    "41": "Huila", "44": "La Guajira", "47": "Magdalena", "50": "Meta",
    "52": "Nariño", "54": "Norte de Santander", "63": "Quindío",
    "66": "Risaralda", "68": "Santander", "70": "Sucre", "73": "Tolima",
    "76": "Valle del Cauca", "81": "Arauca", "85": "Casanare", "86": "Putumayo",
    "88": "San Andrés", "91": "Amazonas", "94": "Guainía", "95": "Guaviare",
    "97": "Vaupés", "99": "Vichada",
}
NAME2CODE = {_norm(v): k for k, v in COD2NAME.items()}


def name_a_codigo(nombre):
    n = _norm(nombre)
    if not n or "sin inform" in n or "sede nacional" in n:
        return None
    if n.startswith("bogot") or n == "distrito capital":
        return "11"
    if "san andres" in n or "archipielago" in n or "providencia" in n:
        return "88"
    if n in NAME2CODE:
        return NAME2CODE[n]
    for nom, cod in NAME2CODE.items():
        if n.startswith(nom) or nom.startswith(n):
            return cod
    return None


# ---------------------------------------------------------------- población DANE
def leer_poblacion():
    p = load(os.path.join(OUT, "poblacion.json"))
    anios = p["anios"]
    municipios = p["municipios"]
    deptos = p["departamentos"]  # nombre del dpto alineado con municipios
    plano = p["datos"]["judicial"]
    NM = len(municipios)
    # general: {cod: {anio: n}}  y  nna (0-17): idem
    gen = defaultdict(lambda: defaultdict(int))
    nna = defaultdict(lambda: defaultdict(int))
    N_S, N_E, N_A = 2, 18, 2
    for ai, anio in enumerate(anios):
        for mi in range(NM):
            cod = name_a_codigo(deptos[mi])
            if cod is None:
                continue
            base = (ai * NM + mi) * (N_S * N_E * N_A)
            for sx in range(N_S):
                for ei in range(N_E):
                    idx = base + sx * (N_E * N_A) + ei * N_A
                    tot = plano[idx] + plano[idx + 1]
                    gen[cod][anio] += tot
                    if ei <= 3:  # 0-4, 5-9, 10-13, 14-17
                        nna[cod][anio] += tot
    # nacional
    gen_nac = defaultdict(int)
    nna_nac = defaultdict(int)
    for cod, serie in gen.items():
        for anio, n in serie.items():
            gen_nac[anio] += n
    for cod, serie in nna.items():
        for anio, n in serie.items():
            nna_nac[anio] += n
    return {"gen": gen, "nna": nna, "gen_nac": gen_nac, "nna_nac": nna_nac, "anios": anios}


# ---------------------------------------------------------------- FGN
DEFS_FGN = {
    "Homicidio": "Procesados por homicidio doloso (Código Penal, Título I).",
    "Homicidio culposo": "Procesados por homicidio culposo (incluye el de accidente de tránsito).",
    "Feminicidio": "Procesados por feminicidio (agravante del homicidio por razón de género).",
    "Violencia intrafamiliar": "Procesados por violencia intrafamiliar (art. 229).",
    "Delitos sexuales": "Procesados por delitos contra la libertad, integridad y formación sexuales.",
    "Lesiones personales": "Procesados por lesiones personales (dolosas y culposas).",
    "Hurto": "Procesados por hurto en todas sus modalidades.",
    "Secuestro": "Procesados por secuestro.",
    "Extorsión": "Procesados por extorsión.",
    "Amenazas": "Procesados por amenazas (art. 347).",
    "Terrorismo": "Procesados por terrorismo.",
    "Receptación": "Procesados por receptación.",
    "Estafa": "Procesados por estafa.",
    "Abuso de confianza": "Procesados por abuso de confianza.",
    "Daño en bien ajeno": "Procesados por daño en bien ajeno.",
    "Estupefacientes": "Procesados por fabricación, tráfico o porte de estupefacientes.",
    "Armas de fuego": "Procesados por fabricación, tráfico o porte de armas de fuego.",
    "Violencia contra servidor público": "Procesados por violencia contra servidor público.",
    "Inasistencia alimentaria": "Procesados por inasistencia alimentaria.",
    "Concierto para delinquir": "Procesados por concierto para delinquir.",
    "Otros delitos": "Procesados por delitos no clasificados en las categorías anteriores.",
}


def fuente_fgn(pob):
    f = load(os.path.join(OUT, "fgn.json"))
    delitos = f["delitos"]
    cods = sorted({d for c in f["dpto"] for d in f["dpto"][c]})
    territorios = [{"k": "COL", "l": "Colombia"}] + \
        [{"k": c, "l": COD2NAME.get(c, c)} for c in cods if c in COD2NAME]
    indicadores = []
    for d in delitos:
        series = {"COL": f["nacional"].get(d, {})}
        for cod in cods:
            s = f["dpto"].get(d, {}).get(cod)
            if s:
                series[cod] = s
        indicadores.append({"nombre": d,
                            "definicion": DEFS_FGN.get(d, "Procesados por este delito."),
                            "series": series})
    # denominador: población general
    pobf = {"COL": {str(a): pob["gen_nac"].get(a, 0) for a in f["anios"]}}
    for cod in cods:
        if cod in pob["gen"]:
            pobf[cod] = {str(a): pob["gen"][cod].get(a, 0) for a in f["anios"]}
    # desglose por sexo / edad / etapa (totales y por año)
    def _limpia_dim(s):
        return str(s).rstrip(".").strip()
    desglose = {}
    for k in ("sexo", "edad", "etapa"):
        raw = f.get(k, {})
        total = {}
        por_anio = {}
        for d in delitos:
            tot = defaultdict(int)
            anios = {}
            for anio, vals in raw.get(d, {}).items():
                anios[anio] = {_limpia_dim(v): n for v, n in vals.items()}
                for v, n in vals.items():
                    tot[_limpia_dim(v)] += n
            if tot:
                total[d] = dict(tot)
            if anios:
                por_anio[d] = anios
        desglose[k] = total
        desglose[k + "_anios"] = por_anio
    return {
        "id": "fgn", "nombre": "Fiscalía General de la Nación — procesados por delito",
        "corto": "FGN", "tasa": True,
        "tasaNota": "Tasa por 100.000 habitantes (población general del DANE).",
        "descripcion": "Registros de personas procesadas por la Fiscalía (SPOA), desagregados por "
                       "delito, año del hecho y departamento. Cada fila es un procesado-delito: una "
                       "persona con varias conductas aparece varias veces.",
        "aviso": "Cifras estadísticas de la FGN, no afirmación de responsabilidad (presunción de "
                 "inocencia). 2015–2025. Se excluye «Sin información» de delito.",
        "territorios": territorios, "pob": pobf,
        "indicadores": indicadores,
        "desglose": desglose,
    }


# ---------------------------------------------------------------- ICBF PARD
MOTIVOS_ICBF = ["Violencia Sexual", "Violencia física", "Violencia psicológica",
                "Violencia Intrafamiliar", "Omisión o negligencia"]
DEFS_ICBF = {
    "Violencia Sexual": "Ingresos al Proceso Administrativo de Restablecimiento de Derechos "
                        "por violencia sexual (categoría literal del ICBF).",
    "Violencia física": "Ingresos al PARD por violencia física.",
    "Violencia psicológica": "Ingresos al PARD por violencia psicológica (valores consistentes desde 2015).",
    "Violencia Intrafamiliar": "Ingresos al PARD por violencia intrafamiliar (el ICBF dejó de usar "
                               "este motivo después de 2018).",
    "Omisión o negligencia": "Ingresos al PARD por omisión o negligencia en el cuidado.",
}


def fuente_icbf(pob):
    ruta_motivos = os.path.join(OUT, "pard_motivos.json")
    if os.path.exists(ruta_motivos):
        pard = load(ruta_motivos)
        motivos = list(pard["anios"])
        defs = pard.get("definiciones", DEFS_ICBF)
        cobertura = pard.get("cobertura", {})
        aviso = pard.get("meta", {}).get("nota", "")
    else:
        pard = load(os.path.join(TO, "datos_violencias.json"))["pard"]
        motivos = MOTIVOS_ICBF
        defs = DEFS_ICBF
        cobertura = {}
        aviso = ("El ICBF reclasificó sus motivos en 2019: los ceros en «Violencia Intrafamiliar» "
                 "después de 2018 son cambio de categoría, no del fenómeno.")
    # dpto: regional del ICBF -> código
    dptos = {}
    for regional, val in pard.get("por_departamento", {}).items():
        cod = name_a_codigo(regional)
        if cod:
            dptos[cod] = val
    cods = sorted(set(dptos) | {"11"})
    territorios = [{"k": "COL", "l": "Colombia"}, {"k": "11", "l": "Bogotá D.C."}] + \
        [{"k": c, "l": COD2NAME.get(c, c)} for c in cods if c != "11"]
    indicadores = []
    for m in motivos:
        series = {"COL": pard["anios"].get(m, {}),
                  "11": pard["anios_bog"].get(m, {})}
        for cod, val in dptos.items():
            s = val.get("anios", {}).get(m)
            if s:
                series[cod] = s
        ind = {"nombre": m, "definicion": defs.get(m, ""), "series": series}
        if m in cobertura:
            ind["cobertura"] = cobertura[m]
        indicadores.append(ind)
    anios = sorted(pard.get("anios_disponibles", []))
    pobf = {"COL": {str(a): pob["nna_nac"].get(a, 0) for a in anios}}
    for cod in cods:
        if cod in pob["nna"]:
            pobf[cod] = {str(a): pob["nna"][cod].get(a, 0) for a in anios}
    # desglose por edad y sexo (con detalle por año para series temporales)
    desglose = {}
    de = pard.get("desglose_edad", {})
    ds = pard.get("desglose_sexo", {})
    if de:
        desglose["edad"] = {}
        desglose["edad_anios"] = {}
        for m in motivos:
            total_edad = defaultdict(int)
            edad_anios = {}
            for anio, edad_vals in de.get(m, {}).items():
                for edad, n in edad_vals.items():
                    total_edad[edad] += n
                edad_anios[anio] = dict(edad_vals)
            desglose["edad"][m] = dict(total_edad)
            desglose["edad_anios"][m] = edad_anios
    if ds:
        desglose["sexo"] = {}
        desglose["sexo_anios"] = {}
        for m in motivos:
            total_sexo = defaultdict(int)
            sexo_anios = {}
            for anio, sexo_vals in ds.get(m, {}).items():
                for sexo, n in sexo_vals.items():
                    total_sexo[sexo] += n
                sexo_anios[anio] = dict(sexo_vals)
            desglose["sexo"][m] = dict(total_sexo)
            desglose["sexo_anios"][m] = sexo_anios
    return {
        "id": "icbf", "nombre": "ICBF — ingresos al PARD por motivo",
        "corto": "ICBF PARD", "tasa": True,
        "tasaNota": "Tasa por 100.000 niñas, niños y adolescentes (0-17) del DANE.",
        "pobEtiqueta": "NNA 0-17",
        "pobEtiquetaTitulo": "NNA (0-17)",
        "descripcion": "Ingresos al Proceso Administrativo de Restablecimiento de Derechos del ICBF "
                       "por motivo de ingreso. La unidad es el proceso, no la persona: un mismo NNA "
                       "puede tener más de un ingreso.",
        "aviso": aviso,
        "territorios": territorios, "pob": pobf,
        "indicadores": indicadores,
        "desglose": desglose,
    }


# ---------------------------------------------------------------- SIUCE
def fuente_siuce():
    dv = load(os.path.join(TO, "datos_violencias.json"))
    mat = load(os.path.join(OUT, "matricula.json"))
    si = dv["siuce"]
    cit = dv["citadas"]
    indicadores = [
        {"nombre": "Situaciones de convivencia (Tipo II + III)",
         "definicion": "Situaciones de convivencia escolar tipo II y III registradas en el SIUCE "
                       "(MinEducación), serie 2020-2025.",
         "series": {"COL": cit["siuce_convivencia_anio"]}},
        {"nombre": "Situaciones Tipo II",
         "definicion": "Situaciones de convivencia tipo II (reiteradas, sin delito).",
         "series": {"COL": cit["siuce_t2_anio"]}},
        {"nombre": "Situaciones Tipo III",
         "definicion": "Situaciones tipo III (presunto delito, en especial contra la libertad, "
                       "integridad y formación sexuales).",
         "series": {"COL": cit["siuce_t3_anio"]}},
        {"nombre": "Violencia basada en género (VBG)",
         "definicion": "Registros del módulo de violencias basadas en género del SIUCE.",
         "series": {"COL": si["vbg_anio"], "11": si["vbg_anio_bog"]}},
    ]
    pob = {
        "COL": {str(a): mat["nacional"][str(a)] for a in range(2020, 2026)},
        "11": {str(a): mat["bogota"][str(a)] for a in range(2020, 2026)},
    }
    return {
        "id": "siuce", "nombre": "SIUCE — convivencia escolar (MinEducación)",
        "corto": "SIUCE", "tasa": True,
        "tasaNota": "Tasa por 100.000 estudiantes matriculados en primaria, secundaria y media "
                    "(MEN). El SIUCE no desagrega los casos por grado: el numerador puede incluir "
                    "preescolar.",
        "pobEtiqueta": "Estudiantes matriculados",
        "descripcion": "Situaciones de convivencia escolar y violencias basadas en género del Sistema "
                       "de Información Unificado de Convivencia Escolar (Ley 1620 de 2013). Las tasas "
                       "usan como denominador la matrícula del MEN en los grados 1 a 11.",
        "aviso": "Tasas por 100.000 estudiantes matriculados (MEN) y cifras absolutas. Serie "
                 "2020-2025. El SIUCE no desagrega por grado: el denominador cubre primaria, "
                 "secundaria y media (1-11).",
        "territorios": [{"k": "COL", "l": "Colombia"}, {"k": "11", "l": "Bogotá D.C."}],
        "pob": pob,
        "indicadores": indicadores,
    }


# ---------------------------------------------------------------- informes PDF
def fuente_sed():
    tf = load(os.path.join(TO, "tablas_informes.json"))
    sa = tf.get("SistemaAlertas_Bogota", {})
    mods = sa.get("modulos_2024", {})
    indicadores = [{"nombre": k, "definicion": "Módulo del Sistema de Alertas de la SED Bogotá (2024).",
                    "series": {"11": {"2024": v}}} for k, v in mods.items()]
    return {
        "id": "sed", "nombre": "SED Bogotá — Sistema de Alertas",
        "corto": "SED Bogotá", "tasa": False,
        "descripcion": "Reportes del Sistema de Alertas de la Secretaría de Educación de Bogotá "
                       "(Observatorio de Convivencia Escolar), por módulo, 2024.",
        "aviso": "Cifras absolutas (Bogotá), corte 2024.",
        "territorios": [{"k": "11", "l": "Bogotá D.C."}],
        "indicadores": indicadores,
    }


def fuente_procuraduria():
    tf = load(os.path.join(TO, "tablas_informes.json"))
    pc = tf.get("Procuraduria_Colombia", {})
    pb = tf.get("Procuraduria_Bogota", {})
    vs = pb.get("bogota_violencia_sexual_2024", {})
    vf = pb.get("bogota_violencia_fisica_psicologica_2024", {})
    indicadores = [
        {"nombre": "Violencia sexual en IED (Bogotá)",
         "definicion": "Casos de violencia sexual en instituciones educativas distritales (2024).",
         "series": {"11": {"2024": vs.get("total", 0)}}},
        {"nombre": "Violencia física/psicológica en IED (Bogotá)",
         "definicion": "Casos de violencia física y psicológica en IED (2024).",
         "series": {"11": {"2024": vf.get("total", 0)}}},
    ]
    # visitas a nivel nacional (dos jornadas)
    for k, v in pc.items():
        if isinstance(v, dict) and "total" in v:
            indicadores.append({"nombre": f"Visitas a IED — {k}",
                                "definicion": "Visitas de la Procuraduría a instituciones educativas.",
                                "series": {"COL": {"2024": v["total"]}}})
    return {
        "id": "procuraduria", "nombre": "Procuraduría — violencia escolar",
        "corto": "Procuraduría", "tasa": False,
        "descripcion": "Cifras del informe «Procurando la Prevención» (2024): visitas a IED y casos "
                       "de violencia escolar reportados.",
        "aviso": "Cifras absolutas, corte 2024.",
        "territorios": [{"k": "COL", "l": "Colombia"}, {"k": "11", "l": "Bogotá D.C."}],
        "indicadores": indicadores,
    }


def fuente_indepaz():
    tf = load(os.path.join(TO, "tablas_informes.json"))
    res = tf.get("INDEPAZ_Colombia", {}).get("resumen", {})
    indicadores = [{"nombre": k, "definicion": "Cifra del Paro Nacional 2021 (INDEPAZ/Temblores).",
                    "series": {"COL": {"2021": v}}} for k, v in res.items()]
    return {
        "id": "indepaz", "nombre": "INDEPAZ / Temblores — Paro Nacional 2021",
        "corto": "INDEPAZ", "tasa": False,
        "descripcion": "Cifras de la violencia en el Paro Nacional (28-abr a 28-jun 2021), "
                       "documentadas por INDEPAZ y Temblores ONG.",
        "aviso": "Cifras absolutas, Paro Nacional 2021. No incluye el SIAP de "
                 "Defender la Libertad (28-30 abril), que no se suma.",
        "territorios": [{"k": "COL", "l": "Colombia"}],
        "indicadores": indicadores,
    }


def fuente_defensoria():
    tf = load(os.path.join(TO, "tablas_informes.json"))
    dc = tf.get("Defensoria_Colombia", {})
    db = tf.get("Defensoria_Bogota", {})
    indicadores = [{
        "nombre": "Eventos de conflictividad social",
        "definicion": "Eventos de conflictividad social registrados por la Defensoría del Pueblo.",
        "series": {"COL": {"2024": dc.get("eventos_2024", 0), "2025": dc.get("eventos_2025", 0)}},
    }]
    if "tematicas" in db:
        indicadores.append({"nombre": "Eventos en Bogotá",
                            "definicion": "Eventos de conflictividad social en Bogotá.",
                            "series": {"11": {"2025": sum(db["tematicas"].values())
                                             if isinstance(db["tematicas"], dict) else 0}}})
    return {
        "id": "defensoria", "nombre": "Defensoría del Pueblo — conflictividad social",
        "corto": "Defensoría", "tasa": False,
        "descripcion": "Eventos de conflictividad social monitoreados por la Defensoría del Pueblo.",
        "aviso": "Cifras absolutas, 2024-2025.",
        "territorios": [{"k": "COL", "l": "Colombia"}, {"k": "11", "l": "Bogotá D.C."}],
        "indicadores": indicadores,
    }


# ---------------------------------------------------------------- Traslados por protección (RNMC)
RANGOS_RNMC = [  # (rango en traslados.json, nombre del indicador, índice del tramo DANE "rnmc")
    ("14 a 18", "Adolescentes y jóvenes de 14 a 18 años", 1),
    ("19 a 29", "Jóvenes de 19 a 29 años", 2),
    ("30 a 59", "Adultos de 30 a 59 años", 3),
    ("60 y más", "Personas de 60 años y más", 4),
]


def fuente_traslados():
    """Traslados por protección (art. 155, Ley 1801) del RNMC. Viene de build_traslados.py.

    Cada rango de edad es un indicador con su propio denominador (población DANE del mismo
    rango, tramos «rnmc» de build_poblacion.py), así la tasa de los jóvenes de 19 a 29 se
    calcula sobre los jóvenes de 19 a 29 y la suma de rangos sobre la suma de sus poblaciones.
    «Sin información» va sin denominador: no tiene tasa.
    """
    ruta = os.path.join(OUT, "traslados.json")
    if not os.path.exists(ruta):
        print("!! falta:", ruta, "-> se omite la fuente de traslados (correr scripts/build_traslados.py)")
        return None
    t = load(ruta)
    p = load(os.path.join(OUT, "poblacion.json"))
    if "rnmc" not in p["datos"]:
        print("!! falta: tramos «rnmc» en poblacion.json (correr scripts/build_poblacion.py)")
        return None
    # El RNMC casi no registró el art. 155 en 2017 (754 traslados en el país; 7.387 solo en el primer
    # trimestre de 2018): 2017 no es comparable y la serie empieza en 2018.
    anios_t = [a for a in t["meta"]["anios"] if int(a) >= 2018]
    # población DANE por territorio, año y tramo rnmc (sexo y área sumados)
    forma = p["formas"]["rnmc"]                  # [anios, mpios, sexo, edad, area]
    NA, NM, NS, NE, NAR = forma
    plano = p["datos"]["rnmc"]
    pob = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))   # terr -> anio -> tramo -> n
    for ai, anio in enumerate(p["anios"]):
        if str(anio) not in anios_t:
            continue
        for mi, cod in enumerate(p["municipios"]):
            dp = str(cod).zfill(5)[:2]
            for sx in range(NS):
                for ei in range(NE):
                    idx = (((ai * NM + mi) * NS + sx) * NE + ei) * NAR
                    n = plano[idx] + plano[idx + 1]
                    pob[dp][str(anio)][ei] += n
                    pob["COL"][str(anio)][ei] += n
    # casos por territorio (COL y departamento), año y rango
    casos = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for cod, s in t["mpio"].items():
        dp = cod[:2]
        for a, es in s.items():
            for e, n in es.items():
                casos[dp][a][e] += n
                casos["COL"][a][e] += n
    cods = sorted(c for c in casos if c != "COL" and c in COD2NAME)
    territorios = [{"k": "COL", "l": "Colombia"}, {"k": "11", "l": "Bogotá D.C."}] + \
        [{"k": c, "l": COD2NAME[c]} for c in cods if c != "11"]
    terrs = ["COL"] + cods
    indicadores = []
    for rango, nombre, ti in RANGOS_RNMC:
        indicadores.append({
            "nombre": nombre,
            "definicion": f"Traslados por protección (art. 155 de la Ley 1801 de 2016) de personas de "
                          f"{rango} años, según el rango de edad del RNMC. Tasa por 100.000 personas "
                          f"de {rango} años (DANE).",
            "series": {k: {a: casos[k][a][rango] for a in anios_t} for k in terrs},   # 0 es dato, no ausencia
            "den": {k: {a: pob[k][a][ti] for a in anios_t if pob[k][a][ti]} for k in terrs},
        })
    if any(casos[k][a]["Sin información"] for k in terrs for a in anios_t):
        indicadores.append({
            "nombre": "Sin información de edad",
            "definicion": "Traslados sin rango de edad reconocible en el RNMC. Se conserva como categoría "
                          "propia y no tiene tasa.",
            "series": {k: {a: casos[k][a]["Sin información"] for a in anios_t} for k in terrs},
        })
    corte = t["meta"]["corte"]
    return {
        "id": "traslados", "nombre": "Policía Nacional — traslados por protección (art. 155, RNMC)",
        "corto": "Traslados", "tasa": True, "denPorIndicador": True,
        "tasaNota": "Tasa por 100.000 personas del mismo rango de edad (DANE). Con varios rangos "
                    "elegidos, la tasa usa la suma de sus poblaciones.",
        "pobEtiqueta": "Población del rango de edad",
        "pobEtiquetaTitulo": "personas del rango de edad",
        "descripcion": "Traslados por protección registrados por la Policía en el Registro Nacional de "
                       "Medidas Correctivas (RNMC). El traslado es un medio de policía (art. 155 de la Ley "
                       "1801 de 2016), no una medida correctiva ni una captura: la persona se lleva a un "
                       "familiar, a un centro asistencial o a un Centro de Traslado por Protección. La "
                       "unidad es el traslado, no la persona.",
        "aviso": "El RNMC no publica el sexo, la causal (numeral del art. 155) ni la duración del "
                 "traslado; la permanencia en los Centros de Traslado por Protección la registran las "
                 "alcaldías. Los rangos de edad son los del RNMC (14-18, 19-29, 30-59, 60+) y no coinciden "
                 f"con los de las demás fuentes. Desde 2018: en 2017 el RNMC casi no registraba el art. 155. "
                 f"2026 llega al {corte}: no es un año completo. Los cambios bruscos entre años (Bogotá cae "
                 "de 2020 a 2024 y vuelve a subir) pueden reflejar cambios en el uso y el registro de la "
                 "medida, no solo en los hechos. Las cifras no se suman con capturas ni con denuncias.",
        "territorios": territorios,
        "indicadores": indicadores,
    }


# ---------------------------------------------------------------- ECSC (DANE)
def fuente_ecsc():
    """Encuesta de Convivencia y Seguridad Ciudadana. Viene de build_ecsc.py.

    A diferencia de las demás series, cada indicador trae su propio universo
    (`den`: personas de 15+, hogares, propietarios de vehículo o usuarios de
    internet) y un CVE aproximado (`cve`). Las cifras son estimaciones de una
    encuesta: no se suman entre indicadores (una persona puede sufrir varios
    delitos) y se pueden ver en %, en tasa por 100.000 o en cifras expandidas.
    """
    ruta = os.path.join(OUT, "ecsc.json")
    if not os.path.exists(ruta):
        print("!! falta:", ruta, "-> se omite la fuente ECSC (correr scripts/build_ecsc.py)")
        return None
    e = load(ruta)
    meta = e["meta"]
    indicadores, grupos = [], {}
    desglose_terr, claves = {}, {}
    for ind in e["indicadores"]:
        datos = ind["datos"]
        indicadores.append({
            "id": ind["id"], "nombre": ind["nombre"], "grupo": ind["grupo"],
            "unidad": ind["unidad"], "tipo": ind["tipo"], "definicion": ind["definicion"],
            "series": {t: {a: c[0] for a, c in v.items()} for t, v in datos.items()},
            "den": {t: {a: c[1] for a, c in v.items()} for t, v in datos.items()},
            "cve": {t: {a: c[2] for a, c in v.items()} for t, v in datos.items()},
            "cobertura": ind["anios"],
        })
        grupos.setdefault(ind["grupo"], []).append(ind["nombre"])
        for dim, por_terr in ind.get("desglose", {}).items():
            desglose_terr.setdefault(dim, {})[ind["nombre"]] = por_terr
            cats = claves.setdefault(dim, {}).setdefault(ind["nombre"], {})
            for anios in por_terr.values():
                for celdas in anios.values():
                    for cat, c in celdas.items():
                        cats[cat] = cats.get(cat, 0) + c[0]
    # Atajos: los grupos temáticos más dos transversales que pidió el informe
    # (espacios privados y entornos educativos ya son grupos propios).
    lista_grupos = [{"nombre": g, "indicadores": n} for g, n in grupos.items()]
    perc = grupos.get("Percepción de inseguridad", [])
    lista_grupos.append({"nombre": "Percepción general (ciudad y barrio)",
                         "indicadores": [n for n in perc if n.startswith(("Inseguridad en la ciudad",
                                                                          "Inseguridad en el barrio"))]})
    lista_grupos.append({"nombre": "Todas las violencias (sin percepción)",
                         "indicadores": [i["nombre"] for i in indicadores if i["tipo"] == "victimizacion"]})
    anios_v = meta["anios_victimizacion"]
    ediciones = [{"victimizacion": a, "percepcion": str(int(a) + 1),
                  "nombre": f"ECSC {int(a) + 1}"} for a in anios_v]
    return {
        "id": "ecsc", "nombre": "ECSC — Encuesta de Convivencia y Seguridad Ciudadana (DANE)",
        "corto": "ECSC (DANE)", "tasa": True, "porcentaje": True, "encuesta": True, "noSumable": True,
        "tasaNota": "Estimaciones de encuesta con el factor de expansión del DANE. Tasa por 100.000 "
                    "personas de 15 años y más (hogares, propietarios de vehículo o usuarios de internet "
                    "en los indicadores que así lo indican); el porcentaje es la misma cifra ÷ 1.000.",
        "pobEtiqueta": "Universo estimado",
        "pobEtiquetaTitulo": "personas del universo",
        "descripcion": "Encuesta de hogares del DANE sobre victimización, denuncia y percepción de "
                       "seguridad de las personas de 15 años y más. Mide lo que la gente declara haber "
                       "vivido, incluidos los hechos que no denunció: no son registros administrativos.",
        "aviso": "<b>Encuesta, no registro:</b> son estimaciones con error muestral. Los puntos "
                 "con <b>CVE mayor a 15 %</b> (marcados con borde punteado y ⚠) solo sirven para ver "
                 "tendencias; los indicadores con <b>prevalencia menor a 1 %</b> se marcan con ◔. "
                 "El CVE es una <b>aproximación</b> (Kish con efecto de diseño calibrado contra el anexo "
                 "oficial 2024), no la cifra del DANE. <b>Años:</b> la victimización se refiere al año "
                 "anterior a la encuesta (2016, 2018-2021, 2023) y la percepción al año de recolección "
                 "(2017, 2019-2022, 2024). No hay ECSC con año de referencia 2017, 2022 ni 2024. "
                 "<b>2016</b> solo cubrió la zona urbana de 28 ciudades: no hay total nacional ni zonas "
                 "ese año, y la línea se corta. La escala de percepción pasó de seguro/inseguro a cuatro "
                 "niveles en 2019 (aquí «inseguro» = inseguro + muy inseguro). Las cifras no se suman "
                 "entre indicadores ni se comparan con el INMLCF o la Policía.",
        "territorios": e["territorios"],
        "indicadores": indicadores,
        "grupos": lista_grupos,
        "ediciones": ediciones,
        "umbralCve": meta["umbral_cve"],
        "umbralPrev": meta["umbral_prevalencia"],
        "deff": meta["deff"],
        # solo las claves de categoría (para pintar filtros); los valores por
        # territorio y año están en desgloseTerr
        "desglose": {dim: v for dim, v in claves.items()},
        "desgloseTerr": desglose_terr,
        "desgloseBase": {"sexo": "categoria", "edad": "categoria", "sexoedad": "categoria", "lugar": "total", "agresor": "total"},
    }


def main():
    pob = leer_poblacion()
    fuentes = [
        fuente_fgn(pob),
        fuente_icbf(pob),
        fuente_siuce(),
        fuente_sed(),
        fuente_procuraduria(),
        fuente_indepaz(),
        fuente_defensoria(),
    ]
    for extra in (fuente_traslados(), fuente_ecsc()):
        if extra:
            fuentes.append(extra)
    out = {"fuentes": fuentes}
    dest = os.path.join(OUT, "series.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("series.json -> {:.1f} KB".format(os.path.getsize(dest) / 1e3))
    for fu in fuentes:
        n = len(fu["indicadores"])
        terrs = len(fu["territorios"])
        print(f"  {fu['corto']:<14} indicadores {n:>2} | territorios {terrs:>2} | tasa={fu['tasa']}")


if __name__ == "__main__":
    main()
