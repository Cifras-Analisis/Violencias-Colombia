# -*- coding: utf-8 -*-
"""
Libro de Excel con tabla dinámica sobre los mismos cubos que alimentan el tablero.

Tres piezas:
  · «Datos»       tabla de hechos: fuente, tipo, año, departamento, sexo, edad -> casos
  · «Poblacion»   denominadores del DANE al mismo grano (sin tipo, que no aplica)
  · «Dinamica»    tabla dinámica de Excel sobre «Datos»
  · «Tasas»       calculadora: se eligen los filtros y sale casos, población y tasa

La tasa NO se puede calcular dentro de una tabla dinámica corriente sumando una
columna de población, porque la población se repite en cada tipo de violencia y se
contaría varias veces. Por eso la hoja «Tasas» la calcula con SUMIFS contra las dos
tablas por separado, que es la forma correcta.

El grano es departamental: a nivel municipio serían ~2 millones de filas y el libro
se volvería inmanejable. El detalle municipal está en el tablero y en su exportación
a CSV.

Salida: Tablero_violencias.xlsx
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "salida")

AZUL = "227C9D"
TEAL = "2A9D8F"
CORAL = "E76F51"
GRIS = "F4F5F2"

FUENTE_INMLCF = "INMLCF (peritajes)"
FUENTE_PONAL = "Policía Nacional (denuncias)"


def encabezar(ws, fila, titulos, color=AZUL):
    for j, t in enumerate(titulos, start=1):
        c = ws.cell(row=fila, column=j, value=t)
        c.font = Font(bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", fgColor=color)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = ws.cell(row=fila + 1, column=1)


def main():
    casos = json.load(open(os.path.join(OUT, "casos.json"), encoding="utf-8"))
    pob = json.load(open(os.path.join(OUT, "poblacion.json"), encoding="utf-8"))

    anios = casos["anios"]
    mpios_c = casos["municipios"]
    sexos = casos["sexos"]
    edades_inm = casos["inmlcf"]["edades"]
    etarios = casos["ponal"]["etarios"]
    tipos_inm = casos["inmlcf"]["tipos"]
    delitos_pon = casos["ponal"]["delitos"]

    # nombre de departamento por código, tomado del anexo del DANE
    dpto_nom = {}
    for c, d in zip(pob["municipios"], pob["departamentos"]):
        dpto_nom.setdefault(c[:2], d)

    import re
    re_art = re.compile(r"^art[íi]culo\s*\d+\.?\s*", re.I)

    def bonito(s):
        t = re_art.sub("", str(s)).strip()
        return (t[:1].upper() + t[1:]) if t else s

    delitos_pon = [bonito(d) for d in delitos_pon]

    # ---------------------------------------------------------- hechos
    hechos = {}
    for tp, ai, mi, sx, ed, ar, n in casos["inmlcf"]["filas"]:
        dp = mpios_c[mi][:2]
        k = (FUENTE_INMLCF, tipos_inm[tp], anios[ai], dpto_nom.get(dp, dp),
             sexos[sx], edades_inm[ed])
        hechos[k] = hechos.get(k, 0) + n
    for dl, ai, mi, sx, et, n in casos["ponal"]["filas"]:
        dp = mpios_c[mi][:2]
        k = (FUENTE_PONAL, delitos_pon[dl], anios[ai], dpto_nom.get(dp, dp),
             sexos[sx], etarios[et])
        hechos[k] = hechos.get(k, 0) + n
    print("filas de hechos:", len(hechos))

    # ---------------------------------------------------------- población
    NM = len(pob["municipios"])
    plano = pob["datos"]["judicial"]
    tramos = pob["esquemas"]["judicial"]
    pobla = {}
    for ai, anio in enumerate(pob["anios"]):
        for mi, cod in enumerate(pob["municipios"]):
            dp = cod[:2]
            base = ((ai * NM + mi) * 2) * 18 * 2
            for sx in (0, 1):
                for ei in range(18):
                    v = plano[base + (sx * 18 + ei) * 2] + plano[base + (sx * 18 + ei) * 2 + 1]
                    if not v:
                        continue
                    k = (anio, dpto_nom.get(dp, dp), sexos[sx], tramos[ei])
                    pobla[k] = pobla.get(k, 0) + v
    print("filas de población:", len(pobla))

    wb = Workbook()

    # ---------------------------------------------------------- hoja Datos
    ws = wb.active
    ws.title = "Datos"
    encabezar(ws, 1, ["Fuente", "Tipo", "Anio", "Departamento", "Sexo", "Edad", "Casos"])
    for (f, t, a, d, s, e), n in sorted(hechos.items()):
        ws.append([f, t, a, d, s, e, n])
    fin = ws.max_row
    ws.add_table(Table(displayName="tblDatos", ref="A1:G{}".format(fin),
                       tableStyleInfo=TableStyleInfo(name="TableStyleMedium2",
                                                     showRowStripes=True)))
    for col, w in zip("ABCDEFG", (26, 40, 8, 26, 16, 14, 11)):
        ws.column_dimensions[col].width = w

    # ---------------------------------------------------------- hoja Poblacion
    wp = wb.create_sheet("Poblacion")
    encabezar(wp, 1, ["Anio", "Departamento", "Sexo", "Edad", "Personas"], TEAL)
    for (a, d, s, e), v in sorted(pobla.items()):
        wp.append([a, d, s, e, v])
    finp = wp.max_row
    wp.add_table(Table(displayName="tblPoblacion", ref="A1:E{}".format(finp),
                       tableStyleInfo=TableStyleInfo(name="TableStyleMedium9",
                                                     showRowStripes=True)))
    for col, w in zip("ABCDE", (8, 26, 16, 14, 13)):
        wp.column_dimensions[col].width = w

    # ---------------------------------------------------------- hoja Tasas
    wt = wb.create_sheet("Tasas", 0)
    wt.sheet_view.showGridLines = False
    wt["B2"] = "Calculadora de tasas por 100.000 habitantes"
    wt["B2"].font = Font(bold=True, size=15, color=AZUL)
    wt["B3"] = ("Elige los filtros. Deja «(todos)» donde no quieras filtrar. "
                "La tasa se calcula con el denominador del mismo grupo.")
    wt["B3"].font = Font(size=10, color="6C757D")

    filtros = [
        ("Fuente", "B", [FUENTE_INMLCF, FUENTE_PONAL]),
        ("Tipo", "C", sorted(tipos_inm + delitos_pon)),
        ("Departamento", "D", sorted(set(dpto_nom.values()))),
        ("Sexo", "E", sexos),
        ("Edad", "F", sorted(set(edades_inm + etarios))),
    ]
    fila0 = 5
    for i, (nom, _, _) in enumerate(filtros):
        c = wt.cell(row=fila0 + i, column=2, value=nom)
        c.font = Font(bold=True, size=10)
        v = wt.cell(row=fila0 + i, column=3, value="(todos)")
        v.fill = PatternFill("solid", fgColor="FFF6E5")
        v.border = Border(*[Side(style="thin", color="ECD39A")] * 4)
    # años
    fa = fila0 + len(filtros)
    wt.cell(row=fa, column=2, value="Año desde").font = Font(bold=True, size=10)
    wt.cell(row=fa, column=3, value=anios[0]).fill = PatternFill("solid", fgColor="FFF6E5")
    wt.cell(row=fa + 1, column=2, value="Año hasta").font = Font(bold=True, size=10)
    wt.cell(row=fa + 1, column=3, value=anios[-1]).fill = PatternFill("solid", fgColor="FFF6E5")

    # listas desplegables
    from openpyxl.worksheet.datavalidation import DataValidation
    hojaL = wb.create_sheet("_listas")
    hojaL.sheet_state = "hidden"
    for j, (nom, _, opciones) in enumerate(filtros, start=1):
        col = get_column_letter(j)
        hojaL.cell(row=1, column=j, value=nom)
        for i, o in enumerate(opciones, start=2):
            hojaL.cell(row=i, column=j, value=o)
        hojaL.cell(row=len(opciones) + 2, column=j, value="(todos)")
        rango = "_listas!${0}$2:${0}${1}".format(col, len(opciones) + 2)
        dv = DataValidation(type="list", formula1=rango, allow_blank=True)
        wt.add_data_validation(dv)
        dv.add(wt.cell(row=fila0 + j - 1, column=3))

    # fórmulas: SUMIFS con comodín cuando el filtro está en «(todos)»
    R = {nom: fila0 + i for i, (nom, _, _) in enumerate(filtros)}
    # cada rango de criterios lleva su hoja: sin el prefijo, Excel los busca en la
    # hoja donde vive la fórmula y el resultado sale siempre en cero
    cond_datos = (
        'Datos!$A$2:$A${n},IF($C${f}="(todos)","*",$C${f}),'
        'Datos!$B$2:$B${n},IF($C${t}="(todos)","*",$C${t}),'
        'Datos!$D$2:$D${n},IF($C${d}="(todos)","*",$C${d}),'
        'Datos!$E$2:$E${n},IF($C${s}="(todos)","*",$C${s}),'
        'Datos!$F$2:$F${n},IF($C${e}="(todos)","*",$C${e}),'
        'Datos!$C$2:$C${n},">="&$C${a1},Datos!$C$2:$C${n},"<="&$C${a2}'
    ).format(n=fin, f=R["Fuente"], t=R["Tipo"], d=R["Departamento"],
             s=R["Sexo"], e=R["Edad"], a1=fa, a2=fa + 1)
    cond_pob = (
        'Poblacion!$B$2:$B${n},IF($C${d}="(todos)","*",$C${d}),'
        'Poblacion!$C$2:$C${n},IF($C${s}="(todos)","*",$C${s}),'
        'Poblacion!$D$2:$D${n},IF($C${e}="(todos)","*",$C${e}),'
        'Poblacion!$A$2:$A${n},">="&$C${a1},Poblacion!$A$2:$A${n},"<="&$C${a2}'
    ).format(n=finp, d=R["Departamento"], s=R["Sexo"], e=R["Edad"], a1=fa, a2=fa + 1)

    fr = fa + 3
    wt.cell(row=fr, column=2, value="Casos").font = Font(bold=True, size=11)
    wt.cell(row=fr, column=3, value="=SUMIFS(Datos!$G$2:$G${},{})".format(fin, cond_datos))
    wt.cell(row=fr + 1, column=2, value="Población (personas-año)").font = Font(bold=True, size=11)
    wt.cell(row=fr + 1, column=3,
            value="=SUMIFS(Poblacion!$E$2:$E${},{})".format(finp, cond_pob))
    wt.cell(row=fr + 2, column=2, value="Tasa × 100.000").font = Font(bold=True, size=12, color=CORAL)
    wt.cell(row=fr + 2, column=3,
            value="=IF($C${p}=0,\"\",$C${c}/$C${p}*100000)".format(p=fr + 1, c=fr))
    for r in (fr, fr + 1):
        wt.cell(row=r, column=3).number_format = "#,##0"
    wt.cell(row=fr + 2, column=3).number_format = "#,##0.00"
    wt.cell(row=fr + 2, column=3).font = Font(bold=True, size=13, color=CORAL)
    for r in range(fr, fr + 3):
        wt.cell(row=r, column=3).fill = PatternFill("solid", fgColor=GRIS)

    wt.cell(row=fr + 4, column=2, value=(
        "Nota: la población no depende del tipo de violencia, por eso el denominador "
        "ignora ese filtro. Si eliges un tipo del INMLCF con un tramo de edad de la "
        "Policía (o al revés) el resultado será cero: cada fuente usa sus propios tramos."
    )).font = Font(size=9, italic=True, color="6C757D")
    wt.column_dimensions["B"].width = 30
    wt.column_dimensions["C"].width = 34

    # ---------------------------------------------------------- resumen dinámico
    wr = wb.create_sheet("Resumen")
    encabezar(wr, 1, ["Anio", "Casos INMLCF", "Casos Policía"], AZUL)
    por_anio = {}
    for (f, t, a, d, s, e), n in hechos.items():
        k = por_anio.setdefault(a, [0, 0])
        k[0 if f == FUENTE_INMLCF else 1] += n
    for a in anios:
        v = por_anio.get(a, [0, 0])
        wr.append([a, v[0], v[1]])
    ch = BarChart()
    ch.title = "Casos por año y fuente"
    ch.y_axis.title = "Casos"
    ch.x_axis.title = "Año"
    ch.height, ch.width = 8, 18
    datos_ref = Reference(wr, min_col=2, max_col=3, min_row=1, max_row=wr.max_row)
    cats = Reference(wr, min_col=1, min_row=2, max_row=wr.max_row)
    ch.add_data(datos_ref, titles_from_data=True)
    ch.set_categories(cats)
    wr.add_chart(ch, "E2")
    for col, w in zip("ABC", (10, 16, 16)):
        wr.column_dimensions[col].width = w

    dest = os.path.join(BASE, "Tablero_violencias.xlsx")
    wb.save(dest)
    print("Tablero_violencias.xlsx -> {:.1f} MB".format(os.path.getsize(dest) / 1e6))


if __name__ == "__main__":
    sys.exit(main())
