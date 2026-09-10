# Violencias en Colombia — tablero de tasas y cifras

Tablero interactivo sobre violencias en Colombia, construido con microdatos abiertos del
**Instituto Nacional de Medicina Legal y Ciencias Forenses (INMLCF)**, la **Policía Nacional**
y la **Secretaría Distrital de Seguridad de Bogotá**, con denominadores poblacionales del
**DANE**.

👉 **[Ver el tablero](https://cifras-analisis.github.io/Violencias-Colombia/)**

## Qué permite hacer

- Alternar entre **tasas por 100.000 habitantes** y **cifras absolutas**.
- Filtrar por **periodo** (un año o un rango), **tipo de violencia**, **edad**, **sexo** y
  **territorio** (país, departamento o municipio).
- **Comparar varias selecciones** como series en la misma gráfica, con un globo que muestra
  el valor de todas ellas al señalar un año.
- **Mapa coroplético** que hace zoom a los municipios al elegir un departamento, con cortes
  naturales (Jenks), cuantiles, intervalos iguales o desviación estándar.
- Tabla desglosable y exportable a CSV.

También hay un libro de Excel (`Tablero_violencias.xlsx`) con una tabla dinámica y una
calculadora de tasas por filtros.

## Cobertura

| Fuente | Qué mide | Periodo | Desagregación |
|---|---|---|---|
| INMLCF | Peritajes forenses (6 tipos de violencia) | 2015 – jun 2026 | Municipio, sexo, 18 tramos de edad |
| Policía Nacional | Denuncias SIEDCO (14 delitos, incluidos los de alto impacto) | 2010 – 2026 | Municipio, sexo, 3 tramos de edad |
| Delito de alto impacto Bogotá | 11 delitos por localidad | 2018 – 2026 | Localidad |

**INMLCF y Policía no son comparables entre sí**: los primeros son peritajes, los segundos
denuncias. Una denuncia no implica peritaje y un peritaje no implica denuncia.

## Cómo se reproduce

Los microdatos **no están en este repositorio**: pesan cerca de 3 GB y son datos abiertos.
Se descargan y luego se construye todo:

```bash
bash scripts/descargar_fuentes.sh        # INMLCF y Policía desde datos.gov.co
# los anexos de población del DANE se descargan según fuentes_adicionales/FUENTES.md

python scripts/build_casos.py            # casos          -> salida/casos.json
python scripts/build_poblacion.py        # denominadores  -> salida/poblacion.json
python scripts/build_dai.py              # capa Bogotá    -> salida/dai.json
python scripts/build_geo.py              # mapa nacional  -> salida/geo.json
python scripts/build_geo_municipios.py   # mapas por dpto -> salida/geo_mpios.json
python scripts/armar_dashboard_tasas.py  # -> docs/ y dashboard_tasas.html

python scripts/build_excel.py            # -> Tablero_violencias.xlsx
python scripts/agregar_dinamica.py       # tabla dinámica (requiere Excel en Windows)
```

`armar_dashboard_tasas.py` produce dos versiones: `docs/` (HTML liviano + `datos.json`, la que
publica GitHub Pages) y `dashboard_tasas.html` (archivo único de 19,6 MB que funciona con doble
clic, sin servidor).

## Notas metodológicas

- **Las tasas usan el denominador del mismo grupo**: la población del DANE se recorta por año,
  municipio, sexo y tramo de edad, de modo que numerador y denominador siempre corresponden.
  En rangos de varios años el denominador son **personas-año** (la suma de la población de cada
  año), no el promedio de las tasas anuales.
- **Un solo esquema de edad**, con cortes en 14-17 y 25-28, que es el único que reproduce
  exacta la definición legal de juventud (14 a 28 años, Ley 1622 de 2013).
- **Revisión del DANE**: se usa la serie **PPED** (anexos municipales de 2025), no la
  actualización post-COVID. Dan cifras ligeramente distintas —para Bogotá 2024, 7.918.660
  frente a 7.929.539— así que conviene saber cuál se está comparando.
- Los casos sin sexo o edad conocidos se conservan como categoría propia y nunca se reparten
  entre las demás.

Documentación detallada de las fuentes en [`METADATA_DATASETS.md`](METADATA_DATASETS.md),
[`README_datos.md`](README_datos.md) y
[`fuentes_adicionales/FUENTES.md`](fuentes_adicionales/FUENTES.md).

## Licencia de los datos

Los conjuntos de datos.gov.co y Datos Abiertos Bogotá se publican bajo Creative Commons
Attribution — Share Alike 4.0. Los anexos del DANE son de uso público con cita de la fuente.
