-- Q06. Для каждого населённого пункта — ближайшая к его центру запись.
-- Вариант geo: LATERAL-подзапрос выполняется для каждой строки place (26 раз),
-- внутри — KNN по оператору <-> с GiST-индексом sp_record_geom и LIMIT 1,
-- затем JOIN подтягивает саму запись. В выборке — НП, запись и расстояние в метрах.
-- Параметров нет: обходятся все 26 НП.

SELECT p.name AS place,
       r.id,
       r.name,
       ROUND(d.distance_m::numeric, 3) AS distance_m
FROM place p
CROSS JOIN LATERAL (
    SELECT x.id,
           x.name,
           ST_Distance(x.geom, p.geom, false) AS distance_m
    FROM record x
    ORDER BY x.geom <-> p.geom
    LIMIT 1
) d
JOIN record r ON r.id = d.id
ORDER BY p.name;
