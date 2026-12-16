-- Q02. 10 ближайших записей к точке (KNN).
-- Вариант geo: оператор <-> для geography (расстояние по сфере) идёт по
-- GiST-индексу sp_record_geom — Index Scan без полной сортировки таблицы.
-- Точка задаётся параметрами lat/lon (WKT: сначала долгота, потом широта).
-- Параметры: lat, lon — координаты точки, k — сколько ближайших вернуть.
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

SELECT r.id,
       r.name,
       ROUND(ST_Distance(r.geom, ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')'), false)::numeric, 3) AS distance_m
FROM record r
ORDER BY r.geom <-> ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')')
LIMIT :k;
