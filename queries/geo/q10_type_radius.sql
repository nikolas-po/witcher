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

SELECT rt.name AS record_type,
       COUNT(*) AS records
FROM record r
JOIN category cat ON cat.id = r.category_id
JOIN record_type rt ON rt.id = cat.record_type_id
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE ST_DWithin(r.geom, p.geom, :radius_m, false)
GROUP BY rt.name
ORDER BY records DESC, rt.name;
