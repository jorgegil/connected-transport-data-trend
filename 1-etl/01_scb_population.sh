ogr2ogr \
  -f PostgreSQL \
  "PG:service=trend" \
  "WFS:https://geodata.scb.se/geoserver/stat/wfs?service=WFS&version=1.1.0&request=GetCapabilities" \
  "stat:befolkning_1km_2025" \
  -nln raw.scb_befolkning_1km_2025 \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id \
  -lco SPATIAL_INDEX=GIST \
  -nlt PROMOTE_TO_MULTI \
  -nlt MULTIPOLYGON \
  -t_srs EPSG:3006 \
  -overwrite \
  -clipsrc PG:"service=trend" \
  -clipsrcsql \
  "SELECT ST_Union(geom) AS geom
   FROM boundaries.regso_2025
   WHERE lanskod = '14'"
