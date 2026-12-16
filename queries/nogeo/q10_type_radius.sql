-- q10_type_radius: Число записей каждого типа в радиусе.
-- Ожидаемая размерность: не более 5.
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
JOIN category cat ON cat.id = r.category_id
JOIN record_type rt ON rt.id = cat.record_type_id
CROSS JOIN box b
WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
  AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
  AND 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - b.plat) / 2), 2) +
           cos(radians(b.plat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - b.plon) / 2), 2))) <= :radius_m
GROUP BY rt.name
ORDER BY records DESC, rt.name;
