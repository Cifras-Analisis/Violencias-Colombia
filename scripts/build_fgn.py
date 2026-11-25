# -*- coding: utf-8 -*-
"""Procesados por delito — Fiscalía General de la Nación (datos.gov.co, id piva-db2c).

Usa SOLO la API SoQL/SODA (JSON), sin descargar el CSV. Por cada año 2015–2025 hace
CUATRO agregaciones $group y las suma en local:
  - delito x departamento (serie de tiempo territorial)
  - delito x sexo
  - delito x grupo etario
  - delito x categoria_procesado (etapa procesal)

Decisiones:
- VINCULACION INTERVINIENTE == VINCULACION_ORIGEN: evita contar dos veces a un
  procesado ya vinculado en otro proceso (advertencia de la propia FGN).
- El delito se agrupa en categorías estables. Lo que no encaja va a «Otros delitos».
- Departamento = nombre del hecho, mapeado a código DANE de 2 dígitos.
- Cada fila = 1 procesado; el conteo es contar filas (no hay columna de cantidad).

Salida: salida/fgn.json
  {meta, delitos, anios, nacional, dpto, sexo, edad, etapa}
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "salida")
os.makedirs(OUT, exist_ok=True)

API = "https://www.datos.gov.co/resource/piva-db2c.json"
ANIOS = list(range(2015, 2026))  # 2015–2025, alineado con INMLCF
TRABAJADORES = 4

DEPTOS = {
    "05": "Antioquia", "08": "Atlántico", "11": "Bogotá", "13": "Bolívar",
    "15": "Boyacá", "17": "Caldas", "18": "Caquetá", "19": "Cauca",
    "20": "Cesar", "23": "Córdoba", "25": "Cundinamarca", "27": "Chocó",
    "41": "Huila", "44": "La Guajira", "47": "Magdalena", "50": "Meta",
    "52": "Nariño", "54": "Norte de Santander", "63": "Quindío",
    "66": "Risaralda", "68": "Santander", "70": "Sucre", "73": "Tolima",
    "76": "Valle del Cauca", "81": "Arauca", "85": "Casanare", "86": "Putumayo",
    "88": "San Andrés", "91": "Amazonas", "94": "Guainía", "95": "Guaviare",
    "97": "Vaupés", "99": "Vichada",
}


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace(",", " ").replace(".", " ").replace("-", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def dpto_de(nombre):
    n = _norm(nombre)
    if not n or "sin inform" in n:
        return "00"
    if n.startswith("bogot") or n in ("distrito capital", "cundinamarca bogota"):
        return "11"
    if "san andres" in n or "archipielago" in n or "providencia" in n:
        return "88"
    for cod, nom in DEPTOS.items():
        if n == _norm(nom):
            return cod
    for cod, nom in DEPTOS.items():
        nn = _norm(nom)
        if n.startswith(nn) or nn.startswith(n):
            return cod
    return "00"


def limpiar_dim(v):
    s = re.sub(r"\s+", " ", str(v)).strip()
    if not s:
        return "Sin información"
    n = s.lower()
    if "sin inform" in n or "no sabe" in n or "no reporta" in n:
        return "Sin información"
    return s


def clasificar(delito):
    d = _norm(delito)
    if not d or "sin inform" in d:
        return None
    if "feminicidio" in d:
        return "Feminicidio"
    if "homicidio" in d:
        return "Homicidio culposo" if "culpos" in d else "Homicidio"
    if "intrafamiliar" in d:
        return "Violencia intrafamiliar"
    if any(k in d for k in (
            "acceso carnal", "acto sexual", "actos sexuales", "delito sexual",
            "pornograf", "explotacion sexual", "proxenetismo", "trata de personas",
            "acoso sexual", "prostitucion", "turismo sexual")):
        return "Delitos sexuales"
    # «Lesiones Art. 111» y «Lesiones Culposas Art. 120» no dicen «personales»
    if "lesiones personales" in d or (re.search(r"\blesiones\b", d)
                                      and not any(x in d for x in ("feto", "protegida", "animal"))):
        return "Lesiones personales"
    if "hurto" in d:
        return "Hurto"
    if "secuestro" in d:
        return "Secuestro"
    if "extorsion" in d:
        return "Extorsión"
    if "amenaza" in d:
        return "Amenazas"
    if "terrorismo" in d:
        return "Terrorismo"
    if "receptacion" in d:
        return "Receptación"
    if "estafa" in d:
        return "Estafa"
    if "abuso de confianza" in d:
        return "Abuso de confianza"
    # _norm() quita tildes, la ñ y las comas: los patrones van sin ellas
    if "dano en bien" in d:
        return "Daño en bien ajeno"
    if any(k in d for k in (
            "estupefaciente", "trafico fabricacion o porte", "narcotico",
            "plantaciones", "destinacion ilicita de muebles", "suministro a menor",
            "estimulo al uso ilicito", "porte de sustancias",
            "suministro o formulacion ilegal", "semisumergible")):
        return "Estupefacientes"
    if any(k in d for k in ("armas de fuego", "trafico porte o tenencia de armas",
                            "armas de uso privativo", "armas municiones de uso restringido")):
        return "Armas de fuego"
    if "violencia contra servidor publico" in d:
        return "Violencia contra servidor público"
    if "inasistencia alimentaria" in d:
        return "Inasistencia alimentaria"
    if "concierto para delinquir" in d:
        return "Concierto para delinquir"
    return "Otros delitos"


def fetch(params, timeout=400):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "objun/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def consultar(anio, campo):
    """$group por (delito, campo) de un año. Devuelve lista de (cat, valor_crudo, n)."""
    params = {
        "$select": f"delito, {campo}, count(id_procesado_anonimizado)",
        "$where": f"a_o_hecho_origen='{anio}' and vinculacion_interviniente='VINCULACION_ORIGEN'",
        "$group": f"delito, {campo}",
        "$limit": "50000",
    }
    for intento in range(3):
        try:
            data = fetch(params)
            out = []
            for r in data:
                cat = clasificar(r.get("delito"))
                if cat is None:
                    continue
                n = int(r.get("count_id_procesado_anonimizado") or 0)
                out.append((cat, r.get(campo), n))
            return anio, campo, out
        except Exception as e:
            print(f"  {anio}/{campo} intento {intento+1}: {e!r}", flush=True)
            time.sleep(5 * (intento + 1))
    return anio, campo, []


CAMPOS = {
    "dpto": "departamento_hecho_origen",
    "sexo": "sexo",
    "edad": "grupo_etario",
    "etapa": "categoria_procesado",
}


def main():
    t0 = time.time()
    nacional = Counter()      # (delito, anio) -> n
    dpto = Counter()          # (delito, anio, cod) -> n
    sexo = Counter()          # (delito, valor, anio) -> n
    edad = Counter()          # (delito, valor, anio) -> n
    etapa = Counter()         # (delito, valor, anio) -> n
    total = 0

    tareas = [(a, c) for a in ANIOS for c in CAMPOS]
    print(f"consultando API: {len(tareas)} consultas ({TRABAJADORES} hilos)…", flush=True)
    with ThreadPoolExecutor(max_workers=TRABAJADORES) as ex:
        futuros = {ex.submit(consultar, a, CAMPOS[c]): (a, c) for (a, c) in tareas}
        for fut in as_completed(futuros):
            anio, campo, filas = fut.result()
            if campo == CAMPOS["dpto"]:
                for cat, raw, n in filas:
                    dp = dpto_de(raw)
                    nacional[(cat, anio)] += n
                    dpto[(cat, anio, dp)] += n
                    total += n
                print(f"  {anio} dpto: {len(filas):,} grupos", flush=True)
            else:
                for cat, raw, n in filas:
                    dv = limpiar_dim(raw)
                    (sexo if campo == CAMPOS["sexo"]
                     else edad if campo == CAMPOS["edad"]
                     else etapa)[(cat, dv, anio)] += n
                print(f"  {anio} {campo}: {len(filas):,} grupos", flush=True)

    dt = time.time() - t0
    print(f"total {total:,} procesados (origen) en {dt:.0f}s", flush=True)

    delitos = sorted({c for (c, _) in nacional})
    anios = sorted({a for (_, a) in nacional})

    def dim_dict(counter):
        result = {}
        for c in delitos:
            anios_vals = {}
            for (cc, dv, a), n in sorted(counter.items()):
                if cc != c:
                    continue
                a_str = str(a)
                if a_str not in anios_vals:
                    anios_vals[a_str] = {}
                anios_vals[a_str][dv] = n
            if anios_vals:
                result[c] = anios_vals
        return result

    out = {
        "meta": {
            "generado": time.strftime("%Y-%m-%d"),
            "fuente": "Fiscalía General de la Nación — Procesados Fiscalía - V3 (datos.gov.co, piva-db2c)",
            "unidad": "Registros de procesado (vinculación origen). Una persona puede tener varios registros/delitos.",
            "corte": "Dataset actualizado mensualmente; consulta vía API SoQL.",
            "total_procesados": total,
            "nota": "Cifras 2015–2025. Se excluye 'Sin información' de delito. Cada fila es un procesado-delito.",
        },
        "delitos": delitos,
        "anios": anios,
        "nacional": {c: {str(a): nacional[(c, a)] for a in anios if (c, a) in nacional}
                     for c in delitos},
        "dpto": {c: {d: {str(a): dpto[(c, a, d)] for a in anios if (c, a, d) in dpto}
                     for d in sorted({dd for (cc, _, dd) in dpto if cc == c})}
                 for c in delitos},
        "sexo": dim_dict(sexo),
        "edad": dim_dict(edad),
        "etapa": dim_dict(etapa),
    }
    dest = os.path.join(OUT, "fgn.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("fgn.json -> {:.1f} KB".format(os.path.getsize(dest) / 1e3))
    print("\n=== por delito (2015-2025) ===")
    for c in delitos:
        print(f"  {c:<34} {sum(nacional[(c, a)] for a in anios):>13,}")


if __name__ == "__main__":
    sys.exit(main())
