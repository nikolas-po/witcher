-- q03_bbox: Записи в прямоугольнике карты.
-- Ожидаемая размерность: 0…50000; в измерениях результат непустой.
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
WHERE ST_Intersects(r.geom::geometry,
                    ST_MakeEnvelope(:b_lon_min, :b_lat_min, :b_lon_max, :b_lat_max, 4326))
ORDER BY r.id;
