-- q04_knn_filter: Ближайшие k записей выбранных типа и фракции.
-- Ожидаемая размерность: не более k.
\if :{?lat}
\else
\set lat 61.6688
\endif
\if :{?lon}
\else
\set lon 50.8364
\endif
\if :{?rtype}
\else
\set rtype 'монстр'
\endif
\if :{?faction}
\else
\set faction 'Нежить'
\endif
\if :{?k}
\else
\set k 20
\endif

SELECT r.id,
       r.name,
       r.danger_level,
       f.name AS faction,
       ROUND(ST_Distance(r.geom, ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')'), false)::numeric, 3) AS distance_m
FROM record r
JOIN category cat ON cat.id = r.category_id
JOIN record_type rt ON rt.id = cat.record_type_id AND rt.name = :'rtype'
JOIN faction f ON f.id = r.faction_id AND f.name = :'faction'
ORDER BY r.geom <-> ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')'), r.id
LIMIT :k;
