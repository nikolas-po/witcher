-- q11_within_place: НП в радиусе и число привязанных записей.
-- Ожидаемая размерность: не более 26.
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
