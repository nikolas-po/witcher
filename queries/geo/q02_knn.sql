-- q02_knn: ближайшие k записей к точке.
-- Ожидается k строк. GiST получает ближайших кандидатов вместе с граничными
-- совпадениями расстояния; внешний ORDER BY разрешает совпадения по ID.
\if :{?lat}
\else
\set lat 61.6688
\endif
\if :{?lon}
\else
\set lon 50.8364
\endif
\if :{?k}
\else
\set k 10
\endif

WITH nearest AS MATERIALIZED (
 SELECT r.id,r.name,r.geom,
        r.geom <-> ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')') AS raw_distance
 FROM record r
 ORDER BY r.geom <-> ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')')
 FETCH FIRST :k ROWS WITH TIES
)
SELECT id,name,
       round(ST_Distance(geom,ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')'),false)::numeric,3) AS distance_m
FROM nearest
ORDER BY raw_distance,id
LIMIT :k;
