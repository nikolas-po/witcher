-- q06_nearest_place_lateral: Ближайший населённый пункт для каждой записи.
-- Ожидаемая размерность: 50000.
SELECT r.id, r.name, p.id AS nearest_place_id, p.name AS nearest_place,
       round(p.dist_raw::numeric,3) AS distance_m
FROM record r
CROSS JOIN LATERAL (
    SELECT x.id,x.name,
      2*6371008.7714*asin(sqrt(least(1.0,greatest(0.0,
        power(sin(radians(x.lat-r.lat)/2),2) +
        cos(radians(r.lat))*cos(radians(x.lat))*power(sin(radians(x.lon-r.lon)/2),2)
      )))) AS dist_raw
    FROM place x
    ORDER BY dist_raw,x.id
    LIMIT 1
) p
ORDER BY r.id;
