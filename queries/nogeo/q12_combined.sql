-- q12_combined: Радиус, фракция, тип, опасность, сортировка по расстоянию и LIMIT.
-- Ожидаемая размерность: не более top.
\if :{?faction}
\else
\set faction 'Нежить'
\endif
\if :{?center}
\else
\set center 'Печора'
\endif
\if :{?radius_m}
\else
\set radius_m 120000
\endif
\if :{?rtype}
\else
\set rtype 'монстр'
\endif
\if :{?danger_min}
\else
\set danger_min 4
\endif
\if :{?top}
\else
\set top 15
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
SELECT r.id,
       r.name,
       f.name AS faction,
       r.danger_level,
       ROUND((2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - b.plat) / 2), 2) +
           cos(radians(b.plat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - b.plon) / 2), 2))))::numeric / 1000.0, 3) AS distance_km
FROM record r
JOIN category cat ON cat.id = r.category_id
JOIN record_type rt ON rt.id = cat.record_type_id AND rt.name = :'rtype'
JOIN faction f ON f.id = r.faction_id AND f.name = :'faction'
CROSS JOIN box b
WHERE r.danger_level >= :danger_min
  AND r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
  AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
  AND 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(r.lat - b.plat) / 2), 2) +
           cos(radians(b.plat)) * cos(radians(r.lat)) *
           power(sin(radians(r.lon - b.plon) / 2), 2))) <= :radius_m
ORDER BY distance_km, r.id
LIMIT :top;
