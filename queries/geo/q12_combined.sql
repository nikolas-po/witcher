-- Q12. Комбинированный запрос: монстры с danger_level >= 4 в радиусе 120 км
-- от Печоры; топ-15 по расстоянию.
-- Вариант geo: ST_DWithin по GiST-индексу sp_record_geom даёт круг, JOIN'ы
-- отбирают тип «монстр» и подтягивают фракцию; сортировка по расстоянию, LIMIT.
-- Параметры: center — НП, radius_m — радиус, rtype — тип, danger_min — порог
-- опасности, top — сколько строк вернуть.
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
JOIN record_type rt ON rt.id = r.record_type_id AND rt.name = :'rtype'
JOIN faction f ON f.id = r.faction_id
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE r.danger_level >= :danger_min
  AND ST_DWithin(r.geom, p.geom, :radius_m, false)
ORDER BY distance_km, r.id
LIMIT :top;
