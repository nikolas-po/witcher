-- Q03. Записи в прямоугольнике (bbox) вокруг Ухты.
-- Вариант geo: точный предикат ST_Intersects по geography-полигону ST_MakeEnvelope.
-- ВАЖНО: оператор && для geography сравнивает 3D-боксы в геоцентрических
-- координатах и даёт ложные попадания (3504 строки вместо 2306), поэтому
-- используется ST_Intersects: он сам применяет && как индексное условие GiST
-- и затем проверяет точное вхождение точки в полигон.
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
WHERE ST_Intersects(r.geom,
                    ST_MakeEnvelope(:b_lon_min, :b_lat_min, :b_lon_max, :b_lat_max, 4326)::geography)
ORDER BY r.id;
