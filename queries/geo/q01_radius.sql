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

SELECT r.id,
       r.name,
       r.danger_level,
       ROUND((ST_Distance(r.geom, p.geom, false) / 1000.0)::numeric, 3) AS distance_km
FROM record r
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE ST_DWithin(r.geom, p.geom, :radius_m, false)
ORDER BY distance_km, r.id;
