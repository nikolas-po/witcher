-- Q05. Агрегация по фракциям в радиусе 100 км от Сыктывкара:
-- для каждой фракции — число записей и средний уровень опасности.
-- Вариант geo: ST_DWithin по geography(Point,4326) с порогом 100 000 м
-- (use_spheroid=false) идёт по GiST-индексу sp_record_geom; агрегаты
-- COUNT/AVG считаются только по попавшим в круг строкам.
-- Параметры: center — НП, radius_m — радиус в метрах.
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
