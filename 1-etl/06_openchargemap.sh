#!/usr/bin/env bash
set -euo pipefail

# ===========================================================================
# CONFIGURATION
# ===========================================================================

# PostgreSQL service defined in ~/.pg_service.conf
export PGSERVICE=trend
PG="PG:service=trend"           # explicit form for ogr2ogr

# Boundary used to determine download extent
BOUNDARY_TABLE="boundaries.regso_2025"
BOUNDARY_GEOM="geom"
BOUNDARY_WHERE="lanskod = '14'"

# Open Charge Map destination
TARGET_TABLE="raw.ocm_poi_charging_stations"

# Open Charge Map API
OCM_API_URL="https://api.openchargemap.io/v3/poi/"
OCM_MAX_RESULTS=10000
OCM_API_KEY="${OCM_API_KEY:?OCM_API_KEY is not set}"
# 1ac6ac1d-f1e0-4430-a976-43f6157fc002

# Temporary workspace, removed automatically.
# WORK_DIR="$(mktemp -d)"
GEOJSON_FILE="openchargemap.geojson"
# trap 'rm -rf "$WORK_DIR"' EXIT

# ---------------------------------------------------------------------------
# Check dependencies
# ---------------------------------------------------------------------------

for command_name in psql curl jq ogr2ogr; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "Required command not found: $command_name" >&2
        exit 1
    fi
done

# ---------------------------------------------------------------------------
# Obtain the boundary bounding box in EPSG:4326
#
# ST_Extent returns:
#   xmin = western longitude
#   ymin = southern latitude
#   xmax = eastern longitude
#   ymax = northern latitude
#
# Open Charge Map expects:
#   (south latitude, west longitude),(north latitude, east longitude)
# ---------------------------------------------------------------------------

read -r WEST SOUTH EAST NORTH < <(
  psql -At -F' ' -c "
  SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)
  FROM (SELECT ST_Extent(ST_Transform($BOUNDARY_GEOM, 4326)) AS e
        FROM $BOUNDARY_TABLE
        WHERE $BOUNDARY_WHERE AND $BOUNDARY_GEOM IS NOT NULL) s")

echo "Boundary extent in EPSG:4326:"
echo "  West:  $WEST"
echo "  South: $SOUTH"
echo "  East:  $EAST"
echo "  North: $NORTH"

OCM_BOUNDING_BOX="(${SOUTH},${WEST}),(${NORTH},${EAST})"

echo "Open Charge Map bounding box:"
echo "  $OCM_BOUNDING_BOX"

# ---------------------------------------------------------------------------
# Download GeoJSON
#
# The API key is sent as an HTTP header rather than being placed in the URL.
# This prevents the key from appearing in command history, logs, and process
# listings.
# ---------------------------------------------------------------------------

curl \
  --silent \
  --show-error \
  --location \
  --retry 3 \
  --retry-all-errors \
  --connect-timeout 30 \
  --max-time 300 \
  --get \
  --header 'Accept: application/json' \
  --header "X-API-Key: $OCM_API_KEY" \
  --data-urlencode "output=geojson" \
  --data-urlencode "boundingbox=$OCM_BOUNDING_BOX" \
  --data-urlencode "maxresults=$OCM_MAX_RESULTS" \
  --data-urlencode "compact=false" \
  --data-urlencode "includecomments=true" \
  --data-urlencode "verbose=true" \
  --output "$GEOJSON_FILE" \
  --write-out '%{http_code}' \
  "$OCM_API_URL"

ogrinfo -so -al "$GEOJSON_FILE"

# ---------------------------------------------------------------------------
# Import with ogr2ogr
# ---------------------------------------------------------------------------

ogr2ogr \
  -f PostgreSQL \
  "$PG" \
  "$GEOJSON_FILE" \
  -nln "$TARGET_TABLE" \
  -overwrite \
  -lco GEOMETRY_NAME=geom \
  -lco FID=ogc_fid \
  -lco SPATIAL_INDEX=GIST \
  -nlt POINT \
  -a_srs EPSG:4326 \
  -progress
