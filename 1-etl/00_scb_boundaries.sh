# identify available layers
ogrinfo -ro -so \
  "WFS:https://geodata.scb.se/geoserver/stat/wfs?service=WFS&version=1.1.0&request=GetCapabilities"

ogr2ogr \
  -f PostgreSQL \
  "PG:service=trend" \
  "WFS:https://geodata.scb.se/geoserver/stat/wfs?service=WFS&version=1.1.0&request=GetCapabilities" \
  "stat:RegSO_2025" \
  -nln boundaries.regso_2025 \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id \
  -lco SPATIAL_INDEX=GIST \
  -nlt PROMOTE_TO_MULTI \
  -t_srs EPSG:3006 \
  -overwrite
