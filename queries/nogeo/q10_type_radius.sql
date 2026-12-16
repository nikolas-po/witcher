-- Q10. Сколько записей каждого типа находится в радиусе 150 км от Воркуты.
-- Вариант nogeo (без PostGIS): префильтр прямоугольником (dlat/dlon вычисляются
-- из радиуса и широты центра — раньше в запросе стояли «на глаз» ±1.4°/±2.9°,
-- и по долготе это давало ~124 км вместо 150), затем точная проверка
-- гаверсинусом <= радиуса и группировка по типу записи.
-- Параметры: center — НП, radius_m — радиус в метрах.
\if :{?center}
\else
\set center 'Воркута'
\endif
\if :{?radius_m}
\else
\set radius_m 150000
\endif

WITH p AS (
    SELECT lat AS plat, lon AS plon FROM place WHERE name = :'center'
),
box AS (
    SELECT plat, plon,
           degrees(:radius_m * 1.001 / 6371008.7714) AS dlat,
           degrees(asin(least(1.0, sin(:radius_m / 6371008.7714) / cos(radians(plat))))) * 1.001 AS dlon
    FROM p
)
SELECT rt.name AS record_type,
       COUNT(*) AS records
FROM record r
JOIN record_type rt ON rt.id = r.record_type_id
CROSS JOIN box b
WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
  AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
  AND 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - b.plat) / 2), 2) +
           cos(radians(b.plat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - b.plon) / 2), 2))) <= :radius_m
GROUP BY rt.name
ORDER BY records DESC, rt.name;
