-- Q11. НП, чьи центры лежат в радиусе 80 км от Сыктывкара:
-- для каждого такого НП — число привязанных к нему записей.
-- Вариант nogeo (без PostGIS): расстояния считаются между центрами НП (26 строк)
-- гаверсинусом, ближайшие НП отбираются в CTE near_places, затем обычный JOIN с record.
-- Параметры: center — НП, radius_m — радиус в метрах.
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 80000
\endif

WITH c AS (
    SELECT lat AS clat, lon AS clon FROM place WHERE name = :'center'
),
near_places AS (
    SELECT p.id
    FROM place p CROSS JOIN c
    WHERE 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(p.lat - c.clat) / 2), 2) +
           cos(radians(c.clat)) * cos(radians(p.lat)) *
           power(sin(radians(p.lon - c.clon) / 2), 2))) <= :radius_m
)
SELECT p.name AS place,
       COUNT(*) AS records
FROM place p
JOIN record r ON r.place_id = p.id
WHERE p.id IN (SELECT id FROM near_places)
GROUP BY p.name
ORDER BY records DESC, p.name;
