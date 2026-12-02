ogrinfo SverigepaketTP.gpkg

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  SverigepaketTP.gpkg \
  SverigepaketTP \
  -nln raw.roads_tp \
  -nlt PROMOTE_TO_MULTI \
  -nlt MULTILINESTRING \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id \
  -lco SPATIAL_INDEX=GIST \
  -t_srs EPSG:3006 \
  -overwrite \
  -clipsrc PG:"service=trend" \
  -clipsrcsql \
  "SELECT ST_Union(geom) AS geom
   FROM boundaries.regso_2025
   WHERE lanskod = '14'"

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  SverigepaketTP.gpkg \
  TNE_FT_KORSNING_22_100001 \
  -nln raw.crossings_tp \
  -nlt PROMOTE_TO_MULTI \
  -nlt MULTIPOINT\
  -lco GEOMETRY_NAME=geom \
  -lco FID=id \
  -lco SPATIAL_INDEX=GIST \
  -t_srs EPSG:3006 \
  -overwrite \
  -clipsrc PG:"service=trend" \
  -clipsrcsql \
  "SELECT ST_Union(geom) AS geom
   FROM boundaries.regso_2025
   WHERE lanskod = '14'"
