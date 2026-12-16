-- q01_radius: Записи в радиусе заданной точки.
-- Ожидаемая размерность: 0…50000; в измерениях результат непустой.
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 10000
\endif

WITH p AS (
    SELECT lat AS plat, lon AS plon FROM place WHERE name = :'center'
),
box AS (
    SELECT plat, plon,
           degrees(:radius_m * 1.001 / 6371008.7714) AS dlat,
           degrees(asin(least(1.0, sin(:radius_m / 6371008.7714) / cos(radians(plat))))) * 1.001 AS dlon
    FROM p
),
cand AS (
    SELECT r.id, r.name, r.danger_level, r.lat, r.lon, b.plat, b.plon
    FROM record r CROSS JOIN box b
    WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
)
SELECT id,
       name,
       danger_level,
       ROUND((2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(lat - plat) / 2), 2) +
           cos(radians(plat)) * cos(radians(lat)) *
           power(sin(radians(lon - plon) / 2), 2))))::numeric / 1000.0, 3) AS distance_km
FROM cand
WHERE 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(lat - plat) / 2), 2) +
           cos(radians(plat)) * cos(radians(lat)) *
           power(sin(radians(lon - plon) / 2), 2))) <= :radius_m
ORDER BY distance_km, id;
