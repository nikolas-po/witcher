-- Q02. 10 ближайших записей к точке (KNN).
-- Вариант nogeo (без PostGIS): точного индекса по расстоянию нет, поэтому
-- гаверсинус считается для всех 50 000 строк, затем сортировка и LIMIT k.
-- Это честная цена отсутствия GiST-индекса.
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

WITH q AS (
    SELECT :lat::double precision AS qlat, :lon::double precision AS qlon
),
d AS (
    SELECT r.id,
           r.name,
           2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - q.qlat) / 2), 2) +
           cos(radians(q.qlat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - q.qlon) / 2), 2))) AS dist_raw
    FROM record r CROSS JOIN q
)
SELECT id,
       name,
       ROUND(dist_raw::numeric, 3) AS distance_m
FROM d
ORDER BY dist_raw, id
LIMIT :k;
