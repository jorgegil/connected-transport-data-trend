#!/usr/bin/env bash
set -euo pipefail

# ===========================================================================
# CONFIGURATION
# ===========================================================================

export PGSERVICE=trend          # psql and ogr2ogr (libpq) both pick this up
PG="PG:service=trend"           # explicit form for ogr2ogr

URL="https://s3.eubucco.com/eubucco/v0.2/buildings/parquet/nuts_id=SE23/SE23.parquet"
# Västra Götaland region is NUTS2 SE232
WORK_DIR="$(mktemp -d)"
PARQUET_FILE="${WORK_DIR}/SE23.parquet"

BOUNDARY_TABLE="boundaries.regso_2025"
BOUNDARY_WHERE="lanskod = '14'"
GEOM_COL="geom"

TARGET_TABLE="raw.eubucco_buildings"

# ---------------------------------------------------------------------------
# Download parquet
# ---------------------------------------------------------------------------
curl -L -C - --progress-bar -o "$PARQUET_FILE" "$URL"
ogrinfo -so -al "$PARQUET_FILE"

# ---------------------------------------------------------------------------
# Obtain the boundary bounding box in EPSG:4326
# ---------------------------------------------------------------------------
read XMIN YMIN XMAX YMAX < <(psql -At -F' ' -c "
  SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)
  FROM (SELECT ST_Extent(ST_Transform($GEOM_COL, 3035)) AS e
        FROM $BOUNDARY_TABLE WHERE $BOUNDARY_WHERE) s")

# ---------------------------------------------------------------------------
# Import with ogr2ogr
# ---------------------------------------------------------------------------
ogr2ogr \
  -f PostgreSQL \
  "$PG" \
  "$PARQUET_FILE" \
  -nln "$TARGET_TABLE" \
  -overwrite \
  -nlt PROMOTE_TO_MULTI \
  -spat "$XMIN" "$YMIN" "$XMAX" "$YMAX" -spat_srs EPSG:3035 \
  -lco GEOMETRY_NAME=geom \
  -lco SPATIAL_INDEX=GIST \
  -progress
