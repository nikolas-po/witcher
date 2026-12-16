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
WHERE r.lat BETWEEN :b_lat_min AND :b_lat_max
  AND r.lon BETWEEN :b_lon_min AND :b_lon_max
ORDER BY r.id;
