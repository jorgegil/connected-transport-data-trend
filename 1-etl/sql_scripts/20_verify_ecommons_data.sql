
SELECT COUNT(*)
FROM linked.roads;

SELECT
    ST_SRID(geom),
    GeometryType(geom),
    COUNT(*)
FROM public.buildings
GROUP BY ST_SRID(geom), GeometryType(geom);