-- Q05. Агрегация по фракциям в радиусе 100 км от Сыктывкара:
-- для каждой фракции — число записей и средний уровень опасности.
-- Вариант nogeo (без PostGIS): префильтр прямоугольником (dlat/dlon вычисляются
-- из радиуса и широты центра, прямоугольник заведомо шире круга), затем
-- точная проверка гаверсинусом <= радиуса и агрегаты COUNT/AVG.
-- Параметры: center — НП, radius_m — радиус в метрах.
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 100000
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
    SELECT f.name AS faction, r.danger_level, r.lat, r.lon, b.plat, b.plon
    FROM record r
    JOIN faction f ON f.id = r.faction_id
    CROSS JOIN box b
    WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
)
SELECT faction,
       COUNT(*) AS records,
       ROUND(AVG(danger_level)::numeric, 3) AS avg_danger
FROM cand
WHERE 2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(lat - plat) / 2), 2) +
           cos(radians(plat)) * cos(radians(lat)) *
           power(sin(radians(lon - plon) / 2), 2))) <= :radius_m
GROUP BY faction
ORDER BY records DESC, faction;
