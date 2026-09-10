# Revisión de la estructura de los datos

Carpeta `C:\ClaudeVault\Datos OBJUN`. Última revisión: 27 de agosto de 2026.

## 1. Archivos originales: 10 archivos, 7 datasets únicos

Tres pares son **binariamente idénticos** (mismo tamaño, mismas filas, mismo hash de cola):

| Dataset único | Archivo que se usa | Filas | Años |
|---|---|---|---|
| Presuntos homicidios | `Presuntos_Homicidios..._Nacional_20260827.csv` | 125.284 | 2015–2024 |
| Violencia interpersonal | `Violencia_interpersonal..._Nacional_20260827.csv` | 981.611 | 2015–2024 |
| Violencia intrafamiliar | `Violencia_intrafamiliar..._Nacional_...csv` | 236.840 | 2015–2024 |
| Violencia de pareja | `Lesiones_por_Violencia_de_Pareja...csv` | 438.786 | 2015–2024 |
| Lesiones no fatales (preliminar) | `Lesiones_no_fatales_de_causa_externa...csv` | 274.518 | ene 2025 – jun 2026 |
| DANE 2008: causas de defunción | `causas_defuncion_2008_DANE_Dptos.xls` | tabla dinámica | 2008 |
| DANE 2008: causa externa | `Defunciones_causa_externa_2008_DANE_Dptos.xls` | 34 hojas por departamento | 2008 |

**Duplicados** (no se borran, simplemente no se usan):
`Homicidios 2014 - 2024 Colombia Medicina Legal.csv` = Presuntos Homicidios ·
`..._Nal_20260827.csv` = interpersonal Nacional ·
`..._BTA_..._INMLCF.csv` = intrafamiliar Nacional (pese al sufijo «BTA» **no** está filtrado a Bogotá).

## 2. Esquema

Los cinco CSV forenses comparten un esquema de 33 a 42 columnas, **todas categóricas**. Una fila es
una víctima peritada; no hay ninguna medida numérica, así que todo se cuenta con `COUNT`.

Ejes comunes: año / mes / día de la semana / franja de 3 horas · sexo · ciclo vital · grupo de edad
quinquenal y judicial · escolaridad · estado civil · pertenencia étnica · departamento y municipio
DANE · **localidad del hecho** · zona · escenario · circunstancia · presunto agresor · mecanismo
causal · diagnóstico topográfico.

`Grupo de Edad judicial` separa exactamente los tramos `(14 a 17)`, `(18 a 19)`, `(20 a 24)` y
`(25 a 28)`: la definición legal de juventud (14 a 28 años, Ley 1622 de 2013) se reconstruye sin
recodificar edades.

## 3. Problemas encontrados y cómo se resuelven

1. **Nombres de columna distintos para el mismo concepto**: `Mecanismo Causal de la Lesión Fatal` /
   `... no Fatal` / `Mecanismo Causal`; `Grupo de Edad Quinquenal` / `Grupo de edad quinquenal`;
   `Presunto Agresor Detallado` / `Presunto Agresor`. → diccionario de alias en `scripts/build_cube.py`.
2. **Separador de miles dentro del CSV**: en Violencia de Pareja el año viene como `"2,015"` y el
   código DANE como `"11,001"`. → se limpia antes de convertir.
3. **Categorías equivalentes con distinta grafía**: `Soltero(a)` / `Soltero (a)`, `Cortopunzante` /
   `Corto punzante`, meses con y sin mayúscula, horas con y sin paréntesis. → se unifican por clave
   sin tildes ni espacios en `scripts/finalizar_datos.py`.
4. **Dos codificaciones de escolaridad** conviven (una antigua y una alineada a la CINE). → se funden
   en una sola escala.
5. **Nulos escritos como texto**: `Sin información`, `No Sabe / No Informa`, `No había sido
   implementada`, `Por determinar`. → se agrupan en «Sin información» y se muestran siempre, nunca
   se reparten entre las demás categorías.
6. **No hay fecha exacta**: solo año, mes, día de la semana y franja de tres horas. No existe serie
   diaria; el cruce día × hora se usa como mapa de calor.
7. **Bogotá tiene un nivel extra**: `Localidad del Hecho` trae las 20 localidades, pero **20,7 % de
   los casos de Bogotá no tienen localidad registrada**.
8. Los dos `.xls` del DANE 2008 son tablas dinámicas con encabezados en varias filas y codificación
   latin-1: no son comparables con los microdatos y quedan fuera del tablero.

## 4. Qué se agregó

Ver `fuentes_adicionales/FUENTES.md`. Lo esencial: faltaban **suicidio** y **violencia sexual**, que
son centrales para un análisis de juventudes, y faltaban las **muertes de 2025–2026**.

Los dos archivos preliminares (fatales y no fatales) traen una columna que clasifica cada caso por
tipo de violencia, así que se reparten entre las mismas seis categorías: por eso **todas las series
llegan hasta junio de 2026** y no se cortan en 2024.

## 5. Resultado

| Tipo de violencia | Casos 2015 – jun 2026 |
|---|---|
| Violencia interpersonal | 1.096.587 |
| Violencia de pareja | 495.437 |
| Violencia intrafamiliar | 267.508 |
| Violencia sexual | 263.842 |
| Homicidio | 147.453 |
| Suicidio | 30.707 |
| **Total** | **2.301.534** |

## 6. Cómo se reproduce

```bash
python scripts/build_cube.py        # agrega los microdatos -> salida/cubo.json
python scripts/build_geo.py         # geometría de mapas    -> salida/geo.json
python scripts/finalizar_datos.py   # unifica y añade población -> salida/datos.json
python scripts/armar_html.py        # incrusta los datos    -> dashboard_juventudes.html
```

## 7. Segundo tablero: tasas por 100.000 (`dashboard_tasas.html`)

Tablero independiente del anterior, con tres fuentes seleccionables (INMLCF, Policía Nacional y
delito de alto impacto de Bogotá), tasas por 100.000 habitantes o cifras absolutas, filtros de
año/edad/sexo/área/territorio, mapa coroplético con zoom a municipios y tabla descargable.

```bash
python scripts/build_casos.py           # casos INMLCF + PONAL     -> salida/casos.json
python scripts/build_poblacion.py       # denominadores del DANE   -> salida/poblacion.json
python scripts/build_dai.py             # capa Bogotá por localidad-> salida/dai.json
python scripts/build_geo_municipios.py  # mapas municipales        -> salida/geo_mpios.json
python scripts/armar_dashboard_tasas.py # arma el HTML             -> dashboard_tasas.html
```

Decisiones que conviene recordar:

- **Un solo esquema de edad**, el «judicial» del INMLCF, que corta en 14-17 y 25-28. Es el único
  que permite armar exactas tanto la juventud legal (14 a 28, Ley 1622) como la ampliada hasta 34.
  El quinquenal corta en 15-17 y 25-29 y no reproduce ninguna de las dos.
- **La tasa se calcula con el denominador del mismo grupo**: la población del DANE se recorta por
  año, municipio, sexo, tramo de edad y área, de modo que numerador y denominador siempre
  corresponden. En rangos de años agrupados el denominador son personas-año.
- **Los tres tramos de la Policía coinciden con los cortes judiciales** (menores 0-13,
  adolescentes 14-17, adultos 18+), así que sus tasas también se pueden calcular.
- **INMLCF y Policía no son comparables**: peritajes contra denuncias. El tablero las mantiene
  como fuentes separadas, nunca sumadas.
- La capa de Bogotá trae los años **acumulados enero–julio**, no años completos.

Los scripts abren los archivos originales **solo en lectura**. Comprobado antes y después: los diez
archivos de la carpeta raíz conservan tamaño y fecha de modificación
(`salida/_baseline_originales.txt` vs `salida/_final_originales.txt`).

Verificación cruzada: homicidios de personas de 14 a 28 años en Kennedy durante 2022 = **49** tanto
en el cubo agregado como contando directamente sobre el CSV crudo.
