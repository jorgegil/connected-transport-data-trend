#!/usr/bin/env bash
set -euo pipefail

# Pigaiani, Cristian;  Freire, Sergio;  Batista, Filipe (2024): JRC-ESTAT Census Population Grid 2021. European Commission, Joint Research Centre [Dataset] doi: 10.2905/JRC.VP18KXG; 10.2905/98336641-fd1c-4992-8c7b-c470dd5eb81e PID: http://data.europa.eu/89h/98336641-fd1c-4992-8c7b-c470dd5eb81e
# https://data.jrc.ec.europa.eu/dataset/98336641-fd1c-4992-8c7b-c470dd5eb81e
# https://doi.org/10.2905/JRC.VP18KXG


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Copy the direct .tif/.tiff or .zip URL from the JRC dataset's download list.
DOWNLOAD_URL="${DOWNLOAD_URL:?Set DOWNLOAD_URL to the direct JRC raster resource URL}"
# https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/MAPS/JRC-ESTAT_Census_Population_2021_100m/JRC-ESTAT_Census_Population_2021_100m.zip

TMP_DIR="$(mktemp -d)"
ZIP_FILE="${TMP_DIR}/raster.zip"

trap 'rm -rf "$TMP_DIR"' EXIT

# PostgreSQL connection from ~/.pg_service.conf
PGSERVICE="${PGSERVICE:-trend}"

# Output PostGIS table
TARGET_SCHEMA="${TARGET_SCHEMA:-raw}"
TARGET_TABLE="${TARGET_TABLE:-estat_population_raster}"

# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

echo "Downloading JRC population raster..."
curl \
    --fail \
    --location \
    --retry 3 \
    --retry-delay 5 \
    --continue-at - \
    --output $ZIP_FILE \
    "${DOWNLOAD_URL}"

echo "Extracting ZIP..."
unzip -q "$ZIP_FILE" -d "$TMP_DIR"

# Find the GeoTIFF in the archive.
TIF_FILE="$(find "$TMP_DIR" -type f \( -iname '*.tif' -o -iname '*.tiff' \) | head -n 1)"

if [ -z "$TIF_FILE" ]; then
    echo "ERROR: No GeoTIFF found in downloaded ZIP." >&2
    exit 1
fi

echo "GeoTIFF: $TIF_FILE"

gdalinfo "$TIF_FILE"

# ------------------------------------------------------------
# Load GeoTIFF directly into PostGIS
# ------------------------------------------------------------

echo "Loading raster into ${TARGET_SCHEMA}.${TARGET_TABLE}..."

raster2pgsql \
    -d \
    -t 512x512 \
    "$TIF_FILE" \
    "${TARGET_SCHEMA}.${TARGET_TABLE}" \
| psql \
    "service=trend" \
    -v ON_ERROR_STOP=1

echo "Done: ${TARGET_SCHEMA}.${TARGET_TABLE}"