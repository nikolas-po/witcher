-- Q04. KNN с фильтром по типу и фракции: 10 ближайших записей типа «монстр»
-- фракции «Нежить» к точке (50.8364; 61.6688).
-- Вариант nogeo (без PostGIS): JOIN по справочникам отбирает тип и фракцию,
-- затем гаверсинус по оставшимся строкам, сортировка и LIMIT k.
-- Параметры: lat, lon — точка; rtype — тип записи; faction — фракция; k — сколько ближайших.
\if :{?lat}
\else
\set lat 61.6688
\endif
\if :{?lon}
\else
\set lon 50.8364
\endif
\if :{?rtype}
\else
\set rtype 'монстр'
\endif
\if :{?faction}
\else
\set faction 'Нежить'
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
           r.danger_level,
           f.name AS faction,
           2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - q.qlat) / 2), 2) +
           cos(radians(q.qlat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - q.qlon) / 2), 2))) AS dist_raw
    FROM record r
    JOIN record_type rt ON rt.id = r.record_type_id AND rt.name = :'rtype'
    JOIN faction f ON f.id = r.faction_id AND f.name = :'faction'
    CROSS JOIN q
)
SELECT id,
       name,
       danger_level,
       faction,
       ROUND(dist_raw::numeric, 3) AS distance_m
FROM d
ORDER BY dist_raw, id
LIMIT :k;
