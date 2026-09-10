# -*- coding: utf-8 -*-
"""
Agrega una tabla dinámica de verdad al libro que produce build_excel.py.

openpyxl sabe conservar tablas dinámicas existentes pero no crearlas, así que este
paso se apoya en el propio Excel por COM. Requiere Excel instalado; si no lo está,
el libro sigue siendo utilizable (tiene tablas con filtros y la hoja de tasas) y
este script simplemente avisa.

Uso: python scripts/agregar_dinamica.py
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBRO = os.path.join(BASE, "Tablero_violencias.xlsx")

# constantes de Excel (no se importan para no depender de la caché de tipos)
xlDatabase = 1
xlRowField, xlColumnField, xlPageField, xlDataField = 1, 2, 3, 4
xlSum = -4157


def main():
    if not os.path.exists(LIBRO):
        raise SystemExit("falta " + LIBRO + " (corre antes build_excel.py)")
    try:
        import win32com.client as com
    except ImportError:
        print("pywin32 no está instalado: el libro queda sin tabla dinámica.")
        return 1

    excel = com.DispatchEx("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    try:
        wb = excel.Workbooks.Open(LIBRO)
        datos = wb.Worksheets("Datos")
        fin = datos.Cells(datos.Rows.Count, 1).End(-4162).Row  # xlUp

        # si ya existe la hoja, se rehace
        for ws in list(wb.Worksheets):
            if ws.Name == "Dinamica":
                ws.Delete()
        hoja = wb.Worksheets.Add()
        hoja.Name = "Dinamica"
        wb.Worksheets("Dinamica").Move(Before=wb.Worksheets("Datos"))
        hoja = wb.Worksheets("Dinamica")

        rango = datos.Range(datos.Cells(1, 1), datos.Cells(fin, 7))
        cache = wb.PivotCaches().Create(SourceType=xlDatabase, SourceData=rango)
        pt = cache.CreatePivotTable(TableDestination=hoja.Cells(4, 1),
                                    TableName="dinViolencias")

        pt.PivotFields("Fuente").Orientation = xlPageField
        pt.PivotFields("Departamento").Orientation = xlPageField
        pt.PivotFields("Sexo").Orientation = xlPageField
        pt.PivotFields("Edad").Orientation = xlPageField
        pt.PivotFields("Tipo").Orientation = xlRowField
        pt.PivotFields("Anio").Orientation = xlColumnField
        # el rótulo no puede repetir el nombre del campo de origen: Excel lo rechaza
        campo = pt.AddDataField(pt.PivotFields("Casos"), "Total de casos", xlSum)
        campo.NumberFormat = "#,##0"
        pt.RowAxisLayout(1)  # formato tabular

        hoja.Cells(1, 1).Value = "Tabla dinámica de casos"
        hoja.Cells(1, 1).Font.Size = 15
        hoja.Cells(1, 1).Font.Bold = True
        hoja.Cells(2, 1).Value = (
            "Arrastra los campos como en cualquier dinámica. Para tasas usa la hoja "
            "«Tasas»: la población no se puede sumar dentro de esta dinámica porque se "
            "repetiría en cada tipo de violencia.")
        hoja.Cells(2, 1).Font.Size = 9
        hoja.Columns("A:A").ColumnWidth = 42

        wb.Save()
        wb.Close(SaveChanges=True)
        print("tabla dinámica agregada a", os.path.basename(LIBRO))
    finally:
        excel.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
