# -*- coding: utf-8 -*-
"""
Convierte los GeoJSON (departamentos de Colombia y localidades de Bogotá) en
rutas SVG simplificadas y livianas para incrustar en el dashboard.

Salida: salida/geo.json  ->  {"co": {"05": "M..Z", ...}, "bog": {"Kennedy": "M..Z"}}
"""
import io
import json
import math
import os
import re
import unicodedata
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = os.path.join(BASE, "fuentes_adicionales")
OUT = os.path.join(BASE, "salida")

ANCHO = 1000.0


def sin_tildes(s):
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c))


def rdp(pts, eps):
    """Simplificación Douglas-Peucker."""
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


def anillos(geom):
    if not geom or not geom.get("coordinates"):
        return []
    t, c = geom["type"], geom["coordinates"]
    if t == "Polygon":
        return [c[0]]
    if t == "MultiPolygon":
        return [p[0] for p in c]
    return []


def construir(features, clave, eps=0.9, min_pts=8):
    """features -> dict clave: path SVG, en un viewBox común."""
    crudo = {}
    for f in features:
        k = clave(f)
        rs = anillos(f.get("geometry"))
        if not k or not rs:
            continue
        crudo.setdefault(k, []).extend(rs)

    lats = [p[1] for rs in crudo.values() for r in rs for p in r]
    lons = [p[0] for rs in crudo.values() for r in rs for p in r]
    lat0, lat1 = min(lats), max(lats)
    lon0, lon1 = min(lons), max(lons)
    kx = math.cos(math.radians((lat0 + lat1) / 2))
    w = (lon1 - lon0) * kx
    h = lat1 - lat0
    esc = ANCHO / max(w, h * 0.85)

    def proy(p):
        return ((p[0] - lon0) * kx * esc, (lat1 - p[1]) * esc)

    salida, total = {}, 0
    for k, rs in crudo.items():
        partes = []
        for r in sorted(rs, key=len, reverse=True)[:12]:
            pr = [proy(p) for p in r]
            pr = rdp(pr, eps)
            if len(pr) < min_pts:
                continue
            total += len(pr)
            d = "M" + " ".join("{:.1f},{:.1f}".format(x, y) for x, y in pr) + "Z"
            partes.append(d)
        if not partes:
            # territorios insulares: un cuadrado mínimo en su posición real
            pr = [proy(p) for p in max(rs, key=len)]
            cx = sum(x for x, _ in pr) / len(pr)
            cy = sum(y for _, y in pr) / len(pr)
            r = 9
            partes.append("M{:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}Z".format(
                cx - r, cy - r, cx + r, cy - r, cx + r, cy + r, cx - r, cy + r))
        salida[k] = "".join(partes)
    alto = round((lat1 - lat0) * esc, 1)
    return salida, ANCHO, alto, total


def main():
    geo = {}

    # --- Departamentos de Colombia -----------------------------------------
    ruta = os.path.join(EXTRA, "GEO_colombia_departamentos.geojson")
    with open(ruta, encoding="utf-8", errors="replace") as f:
        gj = json.load(f)
    d, w, h, n = construir(gj["features"], lambda f: f["properties"].get("DPTO"), eps=1.1)
    geo["co"] = {"paths": d, "w": w, "h": h}
    print("Colombia: {} departamentos, {} puntos, viewBox {}x{}".format(len(d), n, w, h))

    # --- Localidades de Bogotá ---------------------------------------------
    zp = os.path.join(EXTRA, "BOG_delito_alto_impacto_2018_jul2026.geojson.zip")
    feats = []
    campo = None
    if os.path.exists(zp):
        with zipfile.ZipFile(zp) as z:
            nombre = [n for n in z.namelist() if n.lower().endswith(("json", "geojson"))]
            if nombre:
                gj = json.loads(z.read(nombre[0]).decode("utf-8", "replace"))
                feats = gj["features"]
                props = feats[0]["properties"]
                print("Campos del DAI:", list(props)[:20])
                for c in props:
                    n = sin_tildes(c).lower()
                    if "nom" in n and "local" in n:
                        campo = c
                        break
    if feats and campo:
        d, w, h, n = construir(feats, lambda f: str(f["properties"].get(campo, "")).strip(), eps=0.6)
        geo["bog"] = {"paths": d, "w": w, "h": h}
        print("Bogotá: {} localidades, {} puntos".format(len(d), n))
    else:
        print("!! no se pudo construir el mapa de localidades")

    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, "geo.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(geo, f, ensure_ascii=False, separators=(",", ":"))
    print("geo.json -> {:.0f} KB".format(os.path.getsize(dest) / 1000))


if __name__ == "__main__":
    main()
