-- Q11. НП, чьи центры лежат в радиусе 80 км от Сыктывкара:
-- для каждого такого НП — число привязанных к нему записей.
-- Вариант geo: ST_DWithin(p.geom, c.geom, 80000, false) сравнивает geography-точки
-- центров НП (таблица place маленькая, 26 строк), затем JOIN с record по place_id.
-- Параметры: center — НП, radius_m — радиус в метрах.
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 80000
\endif

SELECT p.name AS place,
       COUNT(*) AS records
FROM place p
JOIN record r ON r.place_id = p.id
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') c
WHERE ST_DWithin(p.geom, c.geom, :radius_m, false)
GROUP BY p.name
ORDER BY records DESC, p.name;
