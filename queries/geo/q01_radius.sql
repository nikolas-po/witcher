-- Q01. Записи в радиусе 25 км от Сыктывкара (радиусный поиск).
-- Вариант geo: PostGIS geography, расстояние по сфере (use_spheroid=false) —
-- та же сфера R = 6 371 008.7714 м, что и в формуле гаверсинуса nogeo-варианта,
-- поэтому расстояния и состав выборки в двух вариантах совпадают.
-- Предикат ST_DWithin идёт по GiST-индексу sp_record_geom (Index Scan);
-- точка отсчёта берётся из place (центр НП), а не хардкодом.
-- Параметры: center — НП, radius_m — радиус в метрах (по умолчанию 25 км).
\if :{?center}
\else
\set center 'Сыктывкар'
\endif
\if :{?radius_m}
\else
\set radius_m 25000
\endif

SELECT r.id,
       r.name,
       r.danger_level,
       ROUND((ST_Distance(r.geom, p.geom, false) / 1000.0)::numeric, 3) AS distance_km
FROM record r
CROSS JOIN (SELECT geom FROM place WHERE name = :'center') p
WHERE ST_DWithin(r.geom, p.geom, :radius_m, false)
ORDER BY distance_km, r.id;
