-- q06_nearest_place_lateral: Ближайший населённый пункт для каждой записи.
-- Ожидаемая размерность: 50000.
SELECT r.id, r.name, p.id AS nearest_place_id, p.name AS nearest_place,
       round(ST_Distance(r.geom,p.geom,false)::numeric,3) AS distance_m
FROM record r
CROSS JOIN LATERAL (
    SELECT x.id,x.name,x.geom
    FROM place x
    ORDER BY x.geom <-> r.geom, x.id
    LIMIT 1
) p
ORDER BY r.id;
