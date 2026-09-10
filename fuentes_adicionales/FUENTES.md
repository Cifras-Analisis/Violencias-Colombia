# Fuentes adicionales descargadas

Descargadas el **27 de agosto de 2026** para el análisis de violencias de y sobre las juventudes
en Colombia y Bogotá. Ninguno de los archivos originales de la carpeta raíz fue modificado.

## Instituto Nacional de Medicina Legal y Ciencias Forenses (INMLCF)

Publicados en el portal de Datos Abiertos de Colombia. Mismo esquema que los archivos que ya
estaban en la carpeta, incluida la columna `Localidad del Hecho` para Bogotá.

| Archivo | Dataset | id | Periodo |
|---|---|---|---|
| `INMLCF_presuntos_suicidios_2015_2024.csv` | Presuntos suicidios. Colombia, cifras definitivas | `f75u-mirk` | 2015–2024 |
| `INMLCF_examenes_presunto_delito_sexual_2015_2024.csv` | Exámenes medicolegales por presunto delito sexual | `hyqu-diue` | 2015–2024 |
| `INMLCF_lesiones_fatales_preliminar_2025_jun2026.csv` | Lesiones fatales de causa externa, información preliminar | `2kpj-cktv` | ene 2025 – jun 2026 |

Descarga: `https://www.datos.gov.co/api/views/{id}/rows.csv?accessType=DOWNLOAD`

## Policía Nacional – DIJIN/DIPON

Estructura común de 8 columnas: `DEPARTAMENTO, MUNICIPIO, CODIGO DANE, ARMAS MEDIOS, FECHA HECHO,
GENERO, GRUPO ETARIO, CANTIDAD`. Aportan **fecha exacta** y **grupo etario**, a nivel de municipio.
Son denuncias (SIEDCO), no peritajes: miden algo distinto de las cifras forenses.

| Archivo | id | Periodo |
|---|---|---|
| `PONAL_violencia_intrafamiliar_2010_mar2026.csv` | `vuyt-mqpw` | 2010 – mar 2026 |
| `PONAL_delitos_sexuales_2010_mar2026.csv` | `fpe5-yrmw` | 2010 – mar 2026 |
| `PONAL_lesiones_personales_2010_mar2026.csv` | `72sg-cybi` | 2010 – mar 2026 |
| `PONAL_amenazas_2010_mar2026.csv` | `meew-mguv` | 2010 – mar 2026 |
| `PONAL_NNA_victimas_de_delitos.csv` | `8mcu-22np` | hasta jun 2026 |

## Bogotá y población

| Archivo | Fuente | Contenido |
|---|---|---|
| `BOG_delito_alto_impacto_2018_jul2026.geojson.zip` | Secretaría Distrital de Seguridad, Convivencia y Justicia | Polígonos de las 20 localidades + conteos mensuales de delitos de alto impacto, ene 2018 – jul 2026. En este proyecto se usa para la **geometría del mapa de localidades**. |
| `SDP_proyecciones_poblacion_localidad_2005_2035.ods` | Secretaría Distrital de Planeación | Población por localidad, año, sexo y edad simple, 2005–2035. Denominador de las tasas de Bogotá. |
| `DANE_DCD-area-sexo-edad-proyepoblacion-dep-2020-2050-ActPostCOVID-19.xlsx` | DANE | Población departamental por área, sexo y edad, 2020–2050. Único con desagregación departamental. |
| `PPED-AreaNac-1950-2017.xlsx` | DANE (PPED) | Población nacional por área geográfica, 1950–2017. |
| `PPED-AreaNac-2018-2070.xlsx` | DANE (PPED, actualizado 18 jul 2025) | Población nacional por área geográfica, sexo y edad simple, 2018–2070. |
| `DANE_DPTOS_PPED-AreaSexoEdadNac-2005-2017.xlsx` | DANE (PPED) | Población **departamental** por área, sexo y edad simple, 2005–2017. |
| `DANE_DPTOS_PPED-AreaSexoEdadNac-2018-2070.xlsx` | DANE (PPED) | Población **departamental** por área, sexo y edad simple, 2018–2070. |
| `DANE_MUN_AreaSexoEdad-2005-2017.xlsx` | DANE (`DCD-area-sexo-edad-proypoblacion-Mun-2005-2017_VP`) | Población **municipal** por área, sexo y edad simple, 2005–2017. Denominador de las tasas del tablero. |
| `DANE_MUN_AreaSexoEdad-2018-2042.xlsx` | DANE (`PPED-AreaSexoEdadMun-2018-2042_VP`) | Población **municipal** por área, sexo y edad simple, 2018–2042. |
| `GEO_colombia_departamentos.geojson` | GeoJSON público de los 33 departamentos con código DANE | Geometría del mapa nacional. |

Con los dos archivos PPED nacionales la serie de país queda continua **1950–2070**; con los
departamentales, **2005–2070**; y con los municipales, **2005–2042**. Eso cubre sin huecos el
periodo de todos los datasets forenses y de policía.

**Ojo: conviven dos revisiones del DANE con cifras distintas.** La serie **PPED** (los anexos
municipales y departamentales de 2025) y la **actualización post-COVID** departamental 2020–2050
no dan lo mismo: para Bogotá en 2024, PPED da **7.918.660** y la post-COVID **7.929.539**, un
0,14 % de diferencia. El proyecto usa **PPED**, porque es la vigente y la única que baja a
municipio; la post-COVID solo llega a departamento y arranca en 2020. Los anexos municipal y
departamental del PPED coinciden entre sí, lo que confirma que la serie es coherente. Si una
cifra publicada no cuadra por un margen pequeño, revisa primero de qué revisión viene.

**Dos trampas de los anexos municipales del DANE**, que costaron depurar y conviene recordar:
1. El código del municipio va en la columna `MPIO` y el **nombre** en `DPMP` — al revés de lo que
   sugieren los rótulos. Además el orden de esas dos columnas cambia entre los dos anexos, así que
   hay que identificar la columna del código **por contenido**, no por su nombre.
2. El anexo 2005–2017 tiene encabezado de una fila y rotula las edades `Hombres_0`; el de 2018–2042
   tiene encabezado de **dos filas** (con celdas combinadas) y las rotula `Hombres 0 años`. El grupo
   abierto final también difiere: `Hombres_85 y más` en uno y `Hombres 100 años y más` en el otro.
   `scripts/build_poblacion.py` admite las dos formas.

## Licencias

Los conjuntos de datos.gov.co y de Datos Abiertos Bogotá se publican bajo Creative Commons
Attribution Share-Alike 4.0. Los anexos del DANE son de uso público con cita de la fuente.
