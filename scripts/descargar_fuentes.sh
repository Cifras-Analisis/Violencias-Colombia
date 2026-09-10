#!/usr/bin/env bash
# Descarga las fuentes adicionales. NO toca ningun archivo original.
cd "C:/ClaudeVault/Datos OBJUN/fuentes_adicionales" || exit 1
BASE="https://www.datos.gov.co/api/views"

dl () { # $1=id  $2=nombre_archivo
  if [ -s "$2" ]; then echo "[skip] $2 ya existe"; return; fi
  echo "[..] $2"
  code=$(curl -sSL --retry 3 --retry-delay 5 -o "$2.part" -w "%{http_code}" "$BASE/$1/rows.csv?accessType=DOWNLOAD")
  if [ "$code" = "200" ]; then mv "$2.part" "$2"; echo "[ok] $2 -> $(du -h "$2" | cut -f1)";
  else echo "[ERROR $code] $2"; rm -f "$2.part"; fi
}

# Nivel 1 - INMLCF (mismo esquema, con Localidad del Hecho)
dl hyqu-diue "INMLCF_examenes_presunto_delito_sexual_2015_2024.csv"
dl 2kpj-cktv "INMLCF_lesiones_fatales_preliminar_2025_jun2026.csv"

# Nivel 3 - Policia Nacional (fecha exacta + grupo etario)
dl vuyt-mqpw "PONAL_violencia_intrafamiliar_2010_mar2026.csv"
dl fpe5-yrmw "PONAL_delitos_sexuales_2010_mar2026.csv"
dl 72sg-cybi "PONAL_lesiones_personales_2010_mar2026.csv"
dl meew-mguv "PONAL_amenazas_2010_mar2026.csv"
dl 8mcu-22np "PONAL_NNA_victimas_de_delitos.csv"

# Nivel 2 - Bogota por localidad (GeoJSON, SDSCJ)
if [ ! -s "BOG_delito_alto_impacto_2018_jul2026.geojson.zip" ]; then
  echo "[..] Delito de Alto Impacto Bogota (GeoJSON)"
  curl -sSL --retry 3 -o "BOG_delito_alto_impacto_2018_jul2026.geojson.zip" \
    "https://datosabiertos.bogota.gov.co/dataset/7b270013-42ca-436b-9c1e-3bcb7d280c6b/resource/aba0e25d-d407-45f4-9a98-327493b538bd/download/dai_geojson.zip" \
    && echo "[ok] DAI geojson -> $(du -h BOG_delito_alto_impacto_2018_jul2026.geojson.zip | cut -f1)"
fi

# Nivel 4 - Poblacion por localidad (ODS, SDP)
if [ ! -s "SDP_proyecciones_poblacion_localidad_2005_2035.ods" ]; then
  echo "[..] Proyecciones de poblacion por localidad"
  curl -sSL --retry 3 -o "SDP_proyecciones_poblacion_localidad_2005_2035.ods" \
    "https://datosabiertos.bogota.gov.co/dataset/0f1fb76a-1595-43d5-9257-0abcc3db908a/resource/5669484f-dc1d-4457-b1d1-de0a3825b41c/download/202503_localidad_proyeccion_retroproyeccion_poblacion_2005_2035.ods" \
    && echo "[ok] poblacion -> $(du -h SDP_proyecciones_poblacion_localidad_2005_2035.ods | cut -f1)"
fi

echo "=== LISTADO FINAL ==="
ls -la
