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

SELECT r.id,
       r.name,
       f.name AS faction,
       r.danger_level,
       ROUND((ST_Distance(r.geom, p.geom, false) / 1000.0)::numeric, 3) AS distance_km
FROM record r
JOIN category cat ON cat.id = r.category_id
JOIN record_type rt ON rt.id = cat.record_type_id AND rt.name = :'rtype'
JOIN faction f ON f.id = r.faction_id AND f.name = :'faction'
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE r.danger_level >= :danger_min
  AND ST_DWithin(r.geom, p.geom, :radius_m, false)
ORDER BY distance_km, r.id
LIMIT :top;
