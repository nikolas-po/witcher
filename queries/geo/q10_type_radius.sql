-- Q10. Сколько записей каждого типа находится в радиусе 150 км от Воркуты.
-- Вариант geo: ST_DWithin(r.geom, p.geom, 150000, false) по GiST-индексу,
-- затем GROUP BY по названию типа записи (record_type.name).
-- Параметры: center — НП, radius_m — радиус в метрах.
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
JOIN record_type rt ON rt.id = r.record_type_id
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE ST_DWithin(r.geom, p.geom, :radius_m, false)
GROUP BY rt.name
ORDER BY records DESC, rt.name;
