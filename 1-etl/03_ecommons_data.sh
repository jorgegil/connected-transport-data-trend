# Load data from the prototype with ecommons, namely raw data and linked data

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  test2.sqlite \
  crashes \
  -nln linked.crashes \
  -overwrite \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  test2.sqlite \
  roads \
  -nln linked.roads \
  -overwrite \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  test2.sqlite \
  weather_stations \
  -nln linked.weather_stations \
  -overwrite \
  -lco GEOMETRY_NAME=geom \
  -lco FID=id

ogr2ogr -f PostgreSQL \
  PG:"service=trend" \
  test2.sqlite \
  weather_measurements \
  -nln linked.weather_measurements \
  -overwrite \

