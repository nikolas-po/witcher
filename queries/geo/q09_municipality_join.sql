-- q09_municipality_join: Число записей в каждом муниципалитете.
-- Ожидаемая размерность: 20.
SELECT m.name AS municipality,
       COUNT(r.id) AS records
FROM municipality m
LEFT JOIN record r ON ST_Intersects(r.geom::geometry, m.geom)
GROUP BY m.name
ORDER BY records DESC, m.name;
