# -*- coding: utf-8 -*-
"""
Geometría municipal para el zoom del mapa: por cada departamento se arma un mapa
propio, con sus municipios ya proyectados y simplificados en su propio viewBox.
Así el tablero solo cambia de mapa al filtrar, sin hacer cuentas de proyección.

La fuente de geometría no trae códigos DANE, solo nombres, así que se cruzan contra
los nombres del anexo del DANE. El cruce se hace en cuatro pasadas: exacto, con la
Ñ corregida (el archivo viene con la codificación dañada), por similitud dentro del
mismo departamento, y una tabla explícita para los casos que usan nombre corto.

Salida: salida/geo_mpios.json
"""
import difflib
import json
import math
import os
import re
import sys
import unicodedata

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")
FUENTE = os.path.join(EXTRA, "GEO_colombia_municipios_topo.json")

ANCHO = 1000.0

# Nombre corto en la geometría -> nombre oficial DANE. Todos verificados uno a uno.
ALIAS = {
    ("bolivar", "cartagena"): "cartagenadeindias",
    ("cesar", "manaure"): "manaurebalcondelcesar",
    ("sucre", "since"): "sanluisdesince",
    ("bogotadc", "santafedebogotadc"): "bogotadc",
    # norm() ya quitó el artículo inicial: «EL TABLON» llega aquí como «tablon»
    ("narino", "tablon"): "tablondegomez",
    # Santa Catalina no es municipio: hace parte de Providencia
    ("archipielagodesanandres", "santacatalina"): "providencia",
    ("cordoba", "purisima"): "purisimadelaconcepcion",
    ("antioquia", "sanandres"): "sanandresdecuerquia",
    ("boyaca", "guican"): "guicandelasierra",
    ("antioquia", "sanpedro"): "sanpedrodelosmilagros",
    ("cundinamarca", "ubate"): "villadesandiegodeubate",
    ("valledelcauca", "darien"): "calima",
    ("valledelcauca", "buga"): "guadalajaradebuga",
    ("meta", "sanluisdecubarral"): "cubarral",
    ("cauca", "lopez"): "lopezdemicay",
    ("cauca", "sotara"): "sotarapaispamba",
    ("narino", "tumaco"): "sanandresdetumaco",
    ("narino", "eltablon"): "tablondegomez",
    ("narino", "cuaspud"): "cuaspudcarlosama",
    ("sucre", "tolu"): "santiagodetolu",
    # sin este alias, la similitud la cruzaba con Cucutilla (54223)
    ("nortedesantander", "cucuta"): "sanjosedecucuta",
}
# Casos donde también cambia el nombre del departamento
ALIAS_DPTO = {
    "santafedebogotadc": "bogotadc",
    "archipielagodesanandresprovidenciaysantacatalina": "archipielagodesanandres",
}


def norm(s):
    s = str(s).replace("¥", "N").replace("\xa5", "N")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().strip()
    for a in ("la ", "los ", "las ", "el "):
        if s.startswith(a):
            s = s[len(a):]
    return re.sub(r"[^a-z0-9]+", "", s)


# ------------------------------------------------------- TopoJSON -> anillos
def descuantizar(topo):
    t = topo.get("transform")
    if not t:
        return lambda arc: arc
    sx, sy = t["scale"]
    tx, ty = t["translate"]

    def conv(arc):
        x = y = 0
        out = []
        for dx, dy in arc:
            x += dx
            y += dy
            out.append((x * sx + tx, y * sy + ty))
        return out
    return conv


def anillos_de(geom, arcos):
    def linea(idxs):
        pts = []
        for i in idxs:
            a = arcos[~i][::-1] if i < 0 else arcos[i]
            pts.extend(a[1:] if pts else a)
        return pts
    t = geom.get("type")
    if t == "Polygon":
        return [linea(r) for r in geom["arcs"]]
    if t == "MultiPolygon":
        return [linea(p[0]) for p in geom["arcs"] if p]
    return []


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    x0, y0 = pts[0]
    x1, y1 = pts[-1]
    dx, dy = x1 - x0, y1 - y0
    den = math.hypot(dx, dy)
    peor, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = (abs(dy * x - dx * y + x1 * y0 - y1 * x0) / den) if den else math.hypot(x - x0, y - y0)
        if d > peor:
            peor, idx = d, i
    if peor > eps:
        return rdp(pts[: idx + 1], eps)[:-1] + rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def emparejar(props_geo, dane_por_dpto, dane_exacto):
    """Devuelve {indice_en_geometria: codigo_dane}."""
    salida = {}
    pendientes = []
    for i, p in enumerate(props_geo):
        d = ALIAS_DPTO.get(norm(p["dpt"]), norm(p["dpt"]))
        n = norm(p["name"])
        c = dane_exacto.get((d, n))
        if c:
            salida[i] = c
        else:
            pendientes.append((i, d, n))

    resto = []
    for i, d, n in pendientes:
        alias = ALIAS.get((d, n))
        if alias:
            c = dane_exacto.get((d, alias))
            if c:
                salida[i] = c
                continue
        resto.append((i, d, n))

    sin = []
    for i, d, n in resto:
        cands = [x[0] for x in dane_por_dpto.get(d, [])]
        m = difflib.get_close_matches(n, cands, n=1, cutoff=0.75)
        if m:
            salida[i] = dict(dane_por_dpto[d])[m[0]]
        else:
            sin = sin + [(d, n)]
    return salida, sin


def main():
    if not os.path.exists(FUENTE):
        raise SystemExit("falta " + FUENTE)
    topo = json.load(open(FUENTE, encoding="utf-8"))
    conv = descuantizar(topo)
    arcos = [conv(a) for a in topo["arcs"]]
    geoms = topo["objects"]["mpios"]["geometries"]
    props = [g["properties"] for g in geoms]

    pob = json.load(open(os.path.join(OUT, "poblacion.json"), encoding="utf-8"))
    dane_exacto, por_dpto, nombre_of = {}, {}, {}
    for c, n, d in zip(pob["municipios"], pob["nombres"], pob["departamentos"]):
        dane_exacto[(norm(d), norm(n))] = c
        por_dpto.setdefault(norm(d), []).append((norm(n), c))
        nombre_of[c] = n

    mapa, sin = emparejar(props, por_dpto, dane_exacto)
    print("municipios con código: {} de {}".format(len(mapa), len(geoms)))
    if sin:
        print("  sin cruce (quedan fuera del mapa):", sin)

    # agrupar anillos por departamento
    por_departamento = {}
    for i, g in enumerate(geoms):
        cod = mapa.get(i)
        if not cod:
            continue
        rs = anillos_de(g, arcos)
        if not rs:
            continue
        por_departamento.setdefault(cod[:2], {}).setdefault(cod, []).extend(rs)

    salida = {}
    for dp, munis in sorted(por_departamento.items()):
        pts = [p for rs in munis.values() for r in rs for p in r]
        lons = [p[0] for p in pts]
        lats = [p[1] for p in pts]
        lon0, lon1 = min(lons), max(lons)
        lat0, lat1 = min(lats), max(lats)
        kx = math.cos(math.radians((lat0 + lat1) / 2))
        w = (lon1 - lon0) * kx
        h = lat1 - lat0
        esc = ANCHO / max(w, h * 0.9) if max(w, h) else 1

        paths, nombres = {}, {}
        for cod, rs in munis.items():
            partes = []
            for r in sorted(rs, key=len, reverse=True)[:8]:
                pr = [((p[0] - lon0) * kx * esc, (lat1 - p[1]) * esc) for p in r]
                pr = rdp(pr, 0.35)
                if len(pr) < 4:
                    continue
                partes.append("M" + " ".join("{:.1f},{:.1f}".format(x, y) for x, y in pr) + "Z")
            if partes:
                paths[cod] = "".join(partes)
                nombres[cod] = nombre_of.get(cod, cod)
        salida[dp] = {"w": round(ANCHO, 1), "h": round(h * esc, 1),
                      "paths": paths, "nombres": nombres}

    dest = os.path.join(OUT, "geo_mpios.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print("departamentos con mapa municipal:", len(salida))
    print("geo_mpios.json -> {:.1f} MB".format(os.path.getsize(dest) / 1e6))


if __name__ == "__main__":
    sys.exit(main())
