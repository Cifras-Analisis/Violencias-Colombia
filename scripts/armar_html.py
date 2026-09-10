# -*- coding: utf-8 -*-
"""Inserta salida/datos.json dentro de la plantilla y escribe el HTML final."""
import io, os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plantilla = io.open(os.path.join(BASE, "scripts", "plantilla.html"), encoding="utf-8").read()
datos = io.open(os.path.join(BASE, "salida", "datos.json"), encoding="utf-8").read()
html = plantilla.replace("__DATOS__", datos.replace("</", "<" + chr(92) + "/"))
dest = os.path.join(BASE, "dashboard_juventudes.html")
io.open(dest, "w", encoding="utf-8").write(html)
print("dashboard_juventudes.html -> {:.2f} MB".format(os.path.getsize(dest) / 1e6))
