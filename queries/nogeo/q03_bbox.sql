-- Q03. Записи в прямоугольнике (bbox) вокруг Ухты.
-- Вариант nogeo (без PostGIS): обычные сравнения BETWEEN по lat и lon;
-- работает составной B-tree-индекс idx_record_lat_lon (Bitmap Index Scan).
-- Параметры: b_lon_min, b_lon_max, b_lat_min, b_lat_max — границы прямоугольника.
\if :{?b_lon_min}
\else
\set b_lon_min 53.55
\endif
\if :{?b_lon_max}
\else
\set b_lon_max 53.85
\endif
\if :{?b_lat_min}
\else
\set b_lat_min 63.45
\endif
\if :{?b_lat_max}
\else
\set b_lat_max 63.70
\endif

SELECT r.id,
       r.name,
       r.danger_level
FROM record r
WHERE r.lat BETWEEN :b_lat_min AND :b_lat_max
  AND r.lon BETWEEN :b_lon_min AND :b_lon_max
ORDER BY r.id;
