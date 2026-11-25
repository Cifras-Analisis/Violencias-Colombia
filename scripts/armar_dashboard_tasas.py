# -*- coding: utf-8 -*-
"""
Une casos.json + poblacion.json + geo.json en un solo payload y lo inyecta en la
plantilla para producir dashboard_tasas.html.

Los dos cubos se construyeron por separado y no comparten la lista de municipios
(el DANE publica 1.041 y los casos aparecen en 1.127 códigos, incluidos los
"sin información" y códigos viejos). Aquí se unifican en una sola lista para que
numerador y denominador queden alineados.
"""
import io
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "salida")

# El nombre del delito viene del propio dato de la Policía, con el artículo del
# Código Penal por delante («Artículo 239. hurto automotores»). Se recorta aquí y no
# en el build para no rehacer el cubo entero solo por una etiqueta.
RE_ART = re.compile(r"^art[íi]culo\s*\d+\.?\s*", re.I)


def bonito(nombre):
    t = RE_ART.sub("", str(nombre)).strip()
    if not t:
        return nombre
    return t[:1].upper() + t[1:]

DEFINICIONES = {
    "inmlcf": {
        "Homicidio":
            "Definición del INMLCF: homicidio es, desde el punto de vista médico-legal, "
            "«el que mata a otro», de forma intencional o no intencional. Desde 2018 existe "
            "la categoría feminicidio dentro de «circunstancia del hecho», cuando el perito "
            "observa signos en la necropsia que permiten clasificarlo así.",
        "Suicidio":
            "Casos de presunto suicidio conocidos y registrados por el INMLCF a partir de la "
            "valoración forense y de reportes del sector salud al sistema médico-legal.",
        "Violencia interpersonal":
            "Lesiones no fatales por agresión entre personas sin relación familiar ni de pareja, "
            "peritadas por el INMLCF. Se clasifica con fines estadísticos, no jurídicos.",
        "Violencia intrafamiliar":
            "Lesiones no fatales ocurridas en el contexto familiar. El INMLCF la desagrega en "
            "violencia contra niños, niñas y adolescentes; entre otros familiares; y contra la "
            "persona mayor.",
        "Violencia de pareja":
            "Definición textual del INMLCF: «cualquier comportamiento, dentro de una relación "
            "íntima, que cause o pueda causar daño físico a los miembros de la relación. La "
            "pareja puede ser un cónyuge actual o anterior, un novio o enamorado».",
        "Violencia sexual":
            "Exámenes médico-legales por presunto delito sexual. El INMLCF advierte que la cifra "
            "refleja una presunción, no un hecho jurídicamente establecido, y que no todos los "
            "casos investigados por la justicia llegan al sistema médico-legal.",
    },
    "ponal": {
        "Violencia intrafamiliar":
            "Denuncias registradas en SIEDCO por el delito de violencia intrafamiliar "
            "(Código Penal, art. 229). Mide denuncia ante la policía, no peritaje forense.",
        "Delitos sexuales":
            "Denuncias registradas en SIEDCO por delitos contra la libertad, integridad y "
            "formación sexuales (acceso carnal, actos sexuales y conexos).",
        "Lesiones personales":
            "Denuncias por lesiones personales, dolosas y culposas (incluidas las causadas en "
            "accidente de tránsito, art. 120).",
        "Amenazas":
            "Denuncias por el delito de amenazas (Código Penal, art. 347).",
        "Terrorismo":
            "Denuncias por el delito de terrorismo. Este archivo no publica sexo ni edad "
            "de la víctima, solo territorio y fecha.",
        "Hurto automotores":
            "Hurto de vehículos automotores (Código Penal, art. 239). Delito de alto impacto.",
        "Hurto motocicletas":
            "Hurto de motocicletas (art. 239). Delito de alto impacto.",
        "Hurto residencias":
            "Hurto en residencias (art. 239). Delito de alto impacto.",
        "Hurto entidades comerciales":
            "Hurto a establecimientos de comercio (art. 239). Delito de alto impacto.",
        "Hurto entidades financieras":
            "Hurto a entidades financieras (art. 239). Delito de alto impacto.",
        "Hurto abigeato":
            "Hurto de semovientes (ganado). Delito de alto impacto en zonas rurales.",
        "Hurto piratería terrestre":
            "Hurto de mercancía en tránsito por vía terrestre. Delito de alto impacto.",
        "Homicidio culposo (en accidente de tránsito)":
            "Homicidio culposo ocurrido en accidente de tránsito (art. 109). Es una muerte "
            "no intencional: no debe confundirse con el homicidio doloso del INMLCF.",
        "Homicidio culposo (circunstancias de agravación)":
            "Homicidio culposo con circunstancias de agravación punitiva (art. 110).",
    },
    "dai": {
        "Homicidio":
            "Delito de alto impacto reportado por la Secretaría Distrital de Seguridad, "
            "Convivencia y Justicia a partir de SIEDCO, georreferenciado por localidad.",
        "Lesiones personales":
            "Lesiones personales registradas en Bogotá, por localidad del hecho.",
        "Hurto a personas":
            "Hurto a personas (atraco, cosquilleo, raponazo y demás modalidades).",
        "Delitos sexuales":
            "Denuncias por delitos sexuales registradas en Bogotá, por localidad.",
        "Violencia intrafamiliar":
            "Denuncias por violencia intrafamiliar registradas en Bogotá, por localidad.",
    },
}

FUENTES = [
    {
        "id": "inmlcf",
        "nombre": "INMLCF — Medicina Legal (peritajes forenses)",
        "corto": "INMLCF",
        "cubo": "inmlcf",
        "edades": "inmlcf",
        "sexo": True,
        "area": True,
        "poblacion": True,
        "anios": [2015, 2026],
        "descripcion":
            "Casos peritados por el Instituto Nacional de Medicina Legal y Ciencias Forenses. "
            "Una fila = una víctima valorada. Cobertura nacional, 2015 a junio de 2026 "
            "(2025–2026 son cifras preliminares).",
        "aviso":
            "Los años 2025 y 2026 son <b>preliminares</b> y 2026 solo llega hasta junio: "
            "no son comparables con un año completo.",
    },
    {
        "id": "ponal",
        "nombre": "Policía Nacional — denuncias (SIEDCO)",
        "corto": "PONAL",
        "cubo": "ponal",
        "edades": "ponal",
        "sexo": True,
        "area": False,
        "poblacion": True,
        "anios": [2010, 2026],
        "descripcion":
            "Denuncias registradas por la Policía Nacional en el sistema SIEDCO, incluidos los "
            "delitos de alto impacto (hurtos, homicidio en accidente de tránsito, terrorismo) "
            "con cobertura nacional por municipio. Miden algo distinto de las cifras forenses: "
            "una denuncia no implica peritaje, y un peritaje no implica denuncia. "
            "Cobertura nacional, 2010 a 2026 (el corte final varía por delito).",
        "aviso":
            "La PONAL solo publica tres tramos de edad (menores, adolescentes, adultos), así que "
            "el filtro de edad es mucho más grueso que en el INMLCF. El año 2026 está incompleto "
            "(llega a marzo).",
    },
    {
        "id": "dai",
        "nombre": "Delito de alto impacto — Bogotá (SDSCJ)",
        "corto": "DAI Bogotá",
        "cubo": "dai",
        "edades": "ninguno",
        "sexo": False,
        "area": False,
        "poblacion": True,
        "anios": [2018, 2026],
        "descripcion":
            "Delitos de alto impacto georreferenciados por localidad, publicados por la Secretaría "
            "Distrital de Seguridad, Convivencia y Justicia. Es la única fuente del tablero que no "
            "cubre todo el país: solo existe para Bogotá.",
        "aviso":
            "Dos límites de esta fuente: <b>solo cubre Bogotá</b> y sus conteos anuales son "
            "<b>acumulados enero–julio</b> de cada año, no años completos "
            "(corte declarado por la fuente: __CORTE__). No es comparable con las otras dos fuentes.",
    },
]

METODOLOGIA = """
<b>Cómo se calcula la tasa</b>
Tasa = (casos que cumplen los filtros ÷ población que cumple los mismos filtros) × 100.000.
El denominador se arma sumando la población del DANE por año, municipio, sexo, tramo de edad
y área, de modo que siempre corresponde exactamente al grupo seleccionado. Cuando se agrupa
un rango de años, el denominador son <i>personas-año</i> (la suma de la población de cada año
del rango), que es la forma correcta de promediar una tasa en varios años.

<b>Población</b>
Proyecciones del DANE por área, sexo y edades simples: serie municipal 2005–2017 y 2018–2042
(base CNPV 2018). Las edades simples se recortan en los mismos tramos que usa el INMLCF, así
que numerador y denominador quedan alineados sin aproximaciones.

<b>Qué revisión del DANE se usa</b>
Se usa la serie <b>PPED</b> (anexos municipales <i>DCD-area-sexo-edad-proypoblacion-Mun-2005-2017</i>
y <i>PPED-AreaSexoEdadMun-2018-2042</i>), que es la vigente y la única con detalle municipal.
El DANE también publica una <i>actualización post-COVID</i> departamental 2020–2050 con cifras
algo distintas: para Bogotá 2024 da 7.929.539 frente a los 7.918.660 de la serie PPED, un 0,14 %
de diferencia. Si comparas contra cifras publicadas y no cuadran por un margen pequeño, casi
siempre es por esto: son revisiones distintas, no un error de cálculo.

<b>Dos esquemas de edad</b>
El INMLCF publica cada caso en dos particiones distintas. La <b>quinquenal</b> corta en 15-17 y
18-19; la <b>judicial</b> corta en 14-17 y 25-28, que es la que reproduce exactamente la
definición legal de juventud (14 a 28 años, Ley 1622 de 2013). Ninguna de las dos se puede
derivar de la otra, por eso el tablero deja elegir.

<b>Denominadores: dos fuentes distintas</b>
El INMLCF y la Policía usan población del <b>DANE</b> (municipal, por sexo y edad simple). La
capa de Bogotá usa población de la <b>Secretaría Distrital de Planeación</b>, porque el DANE no
desagrega por localidad. Son metodologías distintas: no conviene comparar una tasa distrital
con una departamental como si fueran la misma medida.

<b>Área geográfica</b>
El tablero suma cabecera y resto (centros poblados y rural disperso) en un solo denominador.
La zona del hecho sigue en los datos de origen, pero no se usa como filtro: la zona dice
dónde ocurrió el hecho y el área del DANE dónde reside la población, y cruzarlas producía
tasas difíciles de interpretar.

<b>Casos sin información</b>
Los registros sin sexo, edad o zona conocida se conservan como categoría propia y nunca se
reparten entre las demás. Si se seleccionan solo esas categorías, la tasa no está definida
porque no existe un denominador poblacional correspondiente.

<b>Qué no es comparable</b>
Las cifras del INMLCF (peritajes) y de la Policía (denuncias) miden fenómenos distintos y no
deben sumarse ni compararse directamente.
"""


def main():
    casos = json.load(io.open(os.path.join(OUT, "casos.json"), encoding="utf-8"))
    pob = json.load(io.open(os.path.join(OUT, "poblacion.json"), encoding="utf-8"))
    geo = json.load(io.open(os.path.join(OUT, "geo.json"), encoding="utf-8"))
    dai = json.load(io.open(os.path.join(OUT, "dai.json"), encoding="utf-8"))
    geo_mpios = json.load(io.open(os.path.join(OUT, "geo_mpios.json"), encoding="utf-8"))
    for f in FUENTES:
        f["aviso"] = f["aviso"].replace("__CORTE__", dai.get("corte", "sin declarar"))

    # Fuentes de series (FGN, ICBF, SIUCE, informes) construidas por build_series.py.
    # Si no existen, el tablero sigue funcionando solo con las fuentes de cubo.
    series_path = os.path.join(OUT, "series.json")
    if os.path.exists(series_path):
        series = json.load(io.open(series_path, encoding="utf-8"))
        print("series.json -> {} fuentes de series".format(len(series.get("fuentes", []))))
    else:
        series = {"fuentes": []}
        print("series.json no encontrado: solo fuentes de cubo")

    # ---- lista unificada de municipios
    todos = sorted(set(casos["municipios"]) | set(pob["municipios"]))
    ix = {c: i for i, c in enumerate(todos)}
    n_mpio = len(todos)
    print("municipios: casos {} | población {} | unificados {}".format(
        len(casos["municipios"]), len(pob["municipios"]), n_mpio))

    # nombres: los del DANE mandan; si falta, el que traiga el caso
    nombre = {}
    dpto_nom = {}
    for i, c in enumerate(pob["municipios"]):
        nombre[c] = pob["nombres"][i]
        dpto_nom[c[:2]] = pob["departamentos"][i]
    nombres_mpio = [nombre.get(c, "(" + c + ")") for c in todos]

    # ---- remapear índices de municipio en los cubos de casos
    for bloque, pos in (("inmlcf", 2), ("ponal", 2)):
        viejos = casos["municipios"]
        for fila in casos[bloque]["filas"]:
            fila[pos] = ix[viejos[fila[pos]]]

    # ---- re-densificar la población contra la lista unificada
    # Solo el esquema judicial: es el único que usa el tablero, porque es el que
    # parte en 14-17 y 25-28 y deja armar exactas la juventud legal y la ampliada.
    ANIOS = pob["anios"]
    N_S, N_E, N_A = 2, 18, 2
    viejo_n = len(pob["municipios"])
    remap = [ix[c] for c in pob["municipios"]]
    plano = pob["datos"]["judicial"]
    datos = [0] * (len(ANIOS) * n_mpio * N_S * N_E * N_A)
    for ai in range(len(ANIOS)):
        for mi_v, mi_n in enumerate(remap):
            base_v = ((ai * viejo_n + mi_v) * N_S) * N_E * N_A
            base_n = ((ai * n_mpio + mi_n) * N_S) * N_E * N_A
            bloque = plano[base_v: base_v + N_S * N_E * N_A]
            if any(bloque):
                datos[base_n: base_n + N_S * N_E * N_A] = bloque
    print("  población: {:,} celdas".format(len(datos)))

    # ---- etiquetas legibles para los delitos de la Policía
    casos["ponal"]["delitos"] = [bonito(d) for d in casos["ponal"]["delitos"]]

    payload = {
        "meta": {
            "subtitulo": "INMLCF · Policía · Bogotá · FGN · ICBF · SIUCE y otros · población DANE · "
                         "{} municipios · generado {}".format(n_mpio, casos["meta"]["generado"]),
            "metodologia": METODOLOGIA,
            "casos_por_tipo": casos["meta"]["casos_por_tipo"],
            "casos_ponal": casos["meta"]["casos_ponal"],
        },
        "anios": casos["anios"],
        "municipios": todos,
        "nombres_mpio": nombres_mpio,
        "nombres_dpto": dpto_nom,
        "sexos": casos["sexos"],
        "areas": casos["areas"],
        "inmlcf": casos["inmlcf"],
        "ponal": casos["ponal"],
        "dai": dai,
        "poblacion": {"anios": ANIOS, "datos": datos},
        "geo": geo,
        "geoMpios": geo_mpios,
        "fuentes": FUENTES,
        "definiciones": DEFINICIONES,
        "series": series,
    }

    plantilla = io.open(os.path.join(BASE, "scripts", "plantilla_tasas.html"),
                        encoding="utf-8").read()
    js = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    # --- versión de un solo archivo: se abre con doble clic, sin servidor
    unico = plantilla.replace("__ARRANQUE__",
                              "arrancar(" + js.replace("</", "<\\/") + ");")
    dest = os.path.join(BASE, "dashboard_tasas.html")
    io.open(dest, "w", encoding="utf-8").write(unico)
    print("dashboard_tasas.html -> {:.1f} MB".format(os.path.getsize(dest) / 1e6))

    # --- versión web para GitHub Pages: HTML liviano + datos aparte
    docs = os.path.join(BASE, "docs")
    os.makedirs(docs, exist_ok=True)
    cargador = (
        "document.body.insertAdjacentHTML('afterbegin',"
        "'<div id=\"cargando\" style=\"position:fixed;inset:0;display:flex;"
        "align-items:center;justify-content:center;background:#e9ecef;z-index:200;"
        "font:14px system-ui;color:#6c757d\">Cargando datos…</div>');\n"
        "fetch('datos.json').then(r=>{if(!r.ok)throw new Error(r.status);return r.json();})\n"
        "  .then(d=>{document.getElementById('cargando').remove();arrancar(d);})\n"
        "  .catch(e=>{document.getElementById('cargando').textContent="
        "'No se pudieron cargar los datos ('+e.message+'). "
        "Esta versión necesita abrirse por HTTP, no con doble clic.';});"
    )
    io.open(os.path.join(docs, "index.html"), "w", encoding="utf-8").write(
        plantilla.replace("__ARRANQUE__", cargador))
    io.open(os.path.join(docs, "datos.json"), "w", encoding="utf-8").write(js)
    print("docs/index.html -> {:.0f} KB | docs/datos.json -> {:.1f} MB".format(
        os.path.getsize(os.path.join(docs, "index.html")) / 1e3,
        os.path.getsize(os.path.join(docs, "datos.json")) / 1e6))


if __name__ == "__main__":
    main()
