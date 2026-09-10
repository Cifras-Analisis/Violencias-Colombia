# Metadata oficial de los datasets

Definiciones y descripciones tal como las publica la entidad (INMLCF, vía datos.gov.co / Datos
Abiertos Colombia), condensadas. Se va ampliando a medida que se agregan o revisan datasets.
Fuente de cada campo `description`: API de Socrata `https://www.datos.gov.co/api/views/{id}.json`.

## Instituto Nacional de Medicina Legal y Ciencias Forenses (INMLCF)

Todos estos datasets son de **naturaleza forense**: la entidad aclara en cada uno que las
clasificaciones (homicidio, feminicidio, violencia sexual, etc.) son para fines estadísticos y
**no constituyen determinación legal ni tipificación penal** — eso corresponde a las autoridades
judiciales competentes. Las cifras cubren solo los casos que llegan al sistema médico-legal (no
necesariamente todos los que investiga la justicia).

### Presuntos Homicidios
- **id datos.gov.co**: `vtub-3de2` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Presuntos-Homicidios-Colombia-2015-a-2024-Cifras-d/vtub-3de2)
- **Definición (INMLCF)**: homicidio, desde el punto de vista médico-legal, es *"el que mata a
  otro"*, de forma intencional o no intencional.
- Desde 2018 existe la categoría **feminicidio** dentro de la variable "circunstancia del hecho",
  para hacer visible el fenómeno cuando el perito observa signos físicos en la necropsia que
  permiten clasificarlo así (sujeto a confirmación investigativa posterior).

### Violencia interpersonal
- **id**: `e3xi-4zq5` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Violencia-interpersonal-Colombia-a-os-2015-a-2024-/e3xi-4zq5)
- **Descripción**: casos de violencia interpersonal ocurridos en Colombia, documentados por el
  INMLCF a partir de reportes de víctimas, hallazgos de necropsia/valoración y variables de
  contexto. Se incluyen solo casos cuya fecha del hecho cae dentro del periodo y fueron reportados
  formalmente al sistema médico-legal.

### Violencia intrafamiliar
- **id**: `ers2-kerr` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Violencia-intrafamiliar-Colombia-a-os-2015-a-2024-/ers2-kerr)
- **Descripción**: casos de violencia intrafamiliar conocidos y registrados por el INMLCF.
  Cubre tres categorías de víctima: **niños, niñas y adolescentes**; **violencia entre otros
  miembros de la familia**; y **persona mayor** — todas dentro del contexto de violencia
  intrafamiliar.

### Lesiones por Violencia de Pareja (histórico)
- **id**: `9fs6-37ea` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Lesiones-por-Violencia-de-Pareja-en-Colombia-Hist-/9fs6-37ea)
- **Definición (INMLCF, textual)**: *"La violencia en la pareja se refiere a cualquier
  comportamiento, dentro de una relación íntima, que cause o pueda causar daño físico a los
  miembros de la relación. La pareja puede ser un cónyuge actual o anterior, un novio o
  enamorado."*

### Exámenes médico-legales por presunto delito sexual
- **id**: `hyqu-diue` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Ex-menes-m-dico-legales-por-presunto-delito-sexual/hyqu-diue)
- **Descripción**: exámenes médico-legales realizados por presunto delito sexual, conocidos y
  registrados por el INMLCF. La entidad aclara que la cifra refleja **"presunción"** —no un hecho
  jurídicamente establecido—, y que no todos los casos investigados por la justicia llegan
  necesariamente al sistema médico-legal (SICLICO).

### Presuntos Suicidios
- **id**: `f75u-mirk` · **Periodo**: 2015–2024 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Presuntos-Suicidios-Colombia-2015-a-2024-Cifras-de/f75u-mirk)
- **Descripción**: casos de presunto suicidio ocurridos en Colombia, conocidos y registrados por
  el INMLCF a partir de la valoración forense y de reportes del sector salud al sistema
  médico-legal.

### Lesiones no fatales de causa externa (preliminar)
- **id**: `79dd-d24f` · **Periodo del archivo local**: ene 2025 – jun 2026 (el id se reutiliza y se
  actualiza in situ conforme avanza el periodo preliminar) · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Lesiones-no-fatales-de-causa-externa-Informaci-n-p/79dd-d24f)
- **Descripción**: información preliminar de lesiones no fatales de causa externa. Abarca varios
  contextos de violencia: interpersonal, presunto delito sexual, intrafamiliar (desagregada por
  tipo de víctima), y eventos de transporte/accidentales.

### Lesiones fatales de causa externa (preliminar)
- **id**: `2kpj-cktv` · **Periodo del archivo local**: ene 2025 – jun 2026 · [Enlace](https://www.datos.gov.co/Justicia-y-Derecho/Lesiones-fatales-de-causa-externa-Informaci-n-prel/2kpj-cktv)
- **Descripción**: información preliminar de lesiones fatales de causa externa, recolectada por el
  INMLCF para consulta pública y apoyo a política pública de prevención.

## Policía Nacional — DIJIN (denuncias SIEDCO)

Los datasets de la Policía miden **denuncias** registradas en el Sistema de Información
Estadístico, Delincuencial, Contravencional y Operativo (SIEDCO), no peritajes. Una denuncia no
implica peritaje y un peritaje no implica denuncia: **no son comparables ni sumables** con las
cifras del INMLCF. Esquema común de 8 columnas, con fecha exacta del hecho y código DANE de
municipio, pero con solo tres tramos de edad (menores, adolescentes, adultos).

| Delito | id | Periodo |
|---|---|---|
| Violencia intrafamiliar | `vuyt-mqpw` | 2010 – mar 2026 |
| Delitos sexuales | `fpe5-yrmw` | 2010 – mar 2026 |
| Lesiones personales | `72sg-cybi` | 2010 – mar 2026 |
| Amenazas | `meew-mguv` | 2010 – mar 2026 |

### Delitos de alto impacto por departamento (no descargados)

No existe un dataset único nacional de «delito de alto impacto» — ese rótulo lo usa solo Bogotá.
A nivel nacional la DIJIN publica **un dataset por delito**, todos con departamento y municipio:

| Delito | id | Periodo |
|---|---|---|
| Hurto por modalidades (motocicletas / automotores) | `9vha-vh9n` | 2010 – jul 2026 |
| Hurto por modalidades (residencias / comercio) | `6sqw-8cg5` | 2010 – jul 2026 |
| Hurto por modalidades (abigeato / bancos / piratería) | `d4fr-sbn2` | 2010 – jul 2026 |
| Homicidios en accidente de tránsito | `ha6j-pa2r` | 2010 – jul 2026 |
| Terrorismo | `37p5-impc` | 2010 – jul 2026 |

No hay datasets DIJIN propios de **extorsión** ni **secuestro** en el portal; la Policía los
entrega por solicitud a `dijin.aicri-jef@policia.gov.co`.

## Secretaría Distrital de Seguridad, Convivencia y Justicia (Bogotá)

`Delito de Alto Impacto. Bogotá D.C.` (id `t26q-43fj`). Conteos por localidad de once delitos de
alto impacto. **Advertencia de uso**: en el archivo geojson que tenemos, los conteos anuales
2018–2026 son **acumulados enero–julio** de cada año (el campo `CMMES` declara el corte), no años
completos; y las columnas `...TOTAL` son totales de toda la ciudad, no de la localidad. Por eso en
el tablero esta fuente va como capa aparte, no comparable con INMLCF ni con la Policía.

## Notas de método

- Todas las cifras son **forenses/médico-legales**, no denuncias ni condenas — para eso están los
  datasets de PONAL (ver `fuentes_adicionales/FUENTES.md`), que miden otra cosa (denuncias SIEDCO).
- Licencia de los datasets de datos.gov.co: **Creative Commons Attribution — Share Alike 4.0**.
- La población usada como denominador son las proyecciones del DANE por área, sexo y edad simple
  (ver `fuentes_adicionales/FUENTES.md`, que documenta también dos trampas de formato de esos
  anexos).
