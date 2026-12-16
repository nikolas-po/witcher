-- Q06. Для каждого населённого пункта — ближайшая к его центру запись.
-- Вариант nogeo (без PostGIS): LATERAL-подзапрос выполняется 26 раз,
-- внутри каждого — полный перебор 50 000 строк с гаверсинусом и LIMIT 1.
-- Это самый тяжёлый запрос без GiST: 26 × 50 000 расчётов расстояния.
-- Параметров нет: обходятся все 26 НП.

SELECT p.name AS place,
       r.id,
       r.name,
       ROUND(d.distance_m::numeric, 3) AS distance_m
FROM place p
CROSS JOIN LATERAL (
    SELECT x.id,
           x.name,
           2 * 6371008.7714 * asin(sqrt(
           power(sin(radians(x.lat - p.lat) / 2), 2) +
           cos(radians(p.lat)) * cos(radians(x.lat)) *
           power(sin(radians(x.lon - p.lon) / 2), 2))) AS distance_m
    FROM record x
    ORDER BY distance_m
    LIMIT 1
) d
JOIN record r ON r.id = d.id
ORDER BY p.name;
