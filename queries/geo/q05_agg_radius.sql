-- q05_agg_radius: Число записей и средняя опасность по фракциям в радиусе.
-- Ожидаемая размерность: не более 33.
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 100000
\endif

SELECT f.name AS faction,
       COUNT(*) AS records,
       ROUND(AVG(r.danger_level)::numeric, 3) AS avg_danger
FROM record r
JOIN faction f ON f.id = r.faction_id
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE ST_DWithin(r.geom, p.geom, :radius_m, false)
GROUP BY f.name
ORDER BY records DESC, f.name;
