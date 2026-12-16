-- Q01. Записи в радиусе 25 км от Сыктывкара (радиусный поиск).
-- Вариант nogeo (без PostGIS): точное расстояние — формула гаверсинуса
-- (радиус сферы 6 371 008.7714 м, как в PostGIS geography с use_spheroid=false).
-- Чтобы не считать гаверсинус для всех 50 000 строк, сначала отсекается
-- прямоугольник-префильтр по lat/lon (заведомо шире круга: dlat и dlon
-- вычисляются из радиуса и широты центра), затем — точная проверка <= радиуса.
-- Параметры: center — НП, radius_m — радиус в метрах (по умолчанию 25 км).
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 25000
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
