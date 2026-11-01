## connect to Chalmers server via SSH
ssh CID@cirrus.ita.chalmers.se

cd /database/files
# create a database called trend, owned by jorge (user previously defined)
psql -d postgres -c "CREATE DATABASE trend WITH TEMPLATE spatialdb OWNER jorge;"
# verify installed extensions
psql -d trend -c "\dx"
# add postGIS if missing
psql -d trend -c "CREATE EXTENSION postgis;"
psql -d trend -c "SELECT PostGIS_Full_Version();"
