#!/usr/bin/env bash
# Overture Maps POIs for a boundary stored in PostGIS, loaded back into PostGIS.
#
# Flow:
#   1. psql: get the bbox (EPSG:4326) of the boundary polygon(s) from PostGIS
#   2. overturemaps download: fetch places within that bbox (GeoParquet)
#   3. ogr2ogr: load into a staging table in PostGIS
#   (4. psql: keep only POIs that intersect the exact boundary -> final table) SKIPPED
#
# Connection: PostgreSQL service "trand" from your pg_service.conf
#   (if the file is not in ~/.pg_service.conf, export PGSERVICEFILE=/path/to/pg_service.conf)
#
# Requirements: psql, ogr2ogr (GDAL >= 3.5 with Parquet + PostgreSQL drivers),
#               `pip install overturemaps`
#
# Usage (settings via environment variables):
#   chmod +x 05_overture_places_pg.sh
#
#   PG_SERVICE=trend \
#   BOUNDARY_TABLE=boundaries.regso_2025 \
#   BOUNDARY_WHERE="lanskod = '14'" \
#   OUT_TABLE=raw.overture_places \
#   ./05_overture_places_pg.sh
set -euo pipefail

PG_SERVICE="${PG_SERVICE:-trend}"
BOUNDARY_TABLE="${BOUNDARY_TABLE:?Set BOUNDARY_TABLE, e.g. public.my_boundaries}"
BOUNDARY_GEOM="${BOUNDARY_GEOM:-geom}"      # geometry column of the boundary table
BOUNDARY_WHERE="${BOUNDARY_WHERE:-true}"    # SQL filter selecting the boundary polygon(s)
OUT_TABLE="${OUT_TABLE:-public.overture_places}"  # schema.table for the result
OUT_SCHEMA="${OUT_TABLE%%.*}"
OUT_NAME="${OUT_TABLE##*.}"
RAW_TABLE="${OUT_SCHEMA}.${OUT_NAME}_raw"

PSQL=(psql -X -v ON_ERROR_STOP=1 "service=${PG_SERVICE}")
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

# 0. Fail early if the service cannot connect
if ! "${PSQL[@]}" -Atc "SELECT 1" >/dev/null; then
  echo "Cannot connect with service '${PG_SERVICE}'. Check pg_service.conf" \
       "(set PGSERVICEFILE=/path/to/pg_service.conf if it is not ~/.pg_service.conf)" >&2
  exit 1
fi

# 1. Bounding box in lon/lat -> xmin,ymin,xmax,ymax
BBOX=$("${PSQL[@]}" -At -F, -c "
  SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)
  FROM (SELECT ST_Extent(ST_Transform(${BOUNDARY_GEOM}, 4326)) AS e
        FROM ${BOUNDARY_TABLE} WHERE ${BOUNDARY_WHERE}) s;")
if [ -z "$BBOX" ] || [[ "$BBOX" == *,,* ]]; then
  echo "No boundary found (check BOUNDARY_TABLE / BOUNDARY_WHERE / SRID)" >&2
  exit 1
fi
echo "Bounding box: $BBOX"

# 2. Download POIs in the bbox (latest Overture release)
overturemaps download --bbox="$BBOX" -f geoparquet --type=place -o "$WORKDIR/places.parquet"

# 3. Load everything in the bbox into a staging table
ogr2ogr -f PostgreSQL "PG:service=${PG_SERVICE}" "$WORKDIR/places.parquet" \
  -nln "$OUT_TABLE" \
  -nlt POINT \
  -overwrite \
  -lco GEOMETRY_NAME=geom \
  -lco FID=ogc_fid \
  -lco SPATIAL_INDEX=GIST \
  -progress

# 4. Keep only POIs inside the real boundary (the bbox includes extra area)
# "${PSQL[@]}" <<SQL
# DROP TABLE IF EXISTS ${OUT_TABLE};
# CREATE TABLE ${OUT_TABLE} AS
# SELECT p.*
# FROM ${RAW_TABLE} p
# WHERE EXISTS (
#   SELECT 1 FROM ${BOUNDARY_TABLE} b
#   WHERE ${BOUNDARY_WHERE}
#     AND ST_Intersects(p.geom, ST_Transform(b.${BOUNDARY_GEOM}, 4326))
# );
# ALTER TABLE ${OUT_TABLE} ADD PRIMARY KEY (ogc_fid);
# CREATE INDEX ON ${OUT_TABLE} USING gist (geom);
# DROP TABLE ${RAW_TABLE};
# ANALYZE ${OUT_TABLE};
# SELECT count(*) AS pois_loaded FROM ${OUT_TABLE};
# SQL
