-- Q09. Пространственный join записей с полигонами муниципалитетов:
-- сколько записей попадает в каждый муниципалитет Республики Коми.
-- Вариант geo: точка записи r.geom (geography) против полигона m.geom (geometry);
-- пересечение считается по планиметрической проекции r.geom::geometry
-- (индекс sp_record_geom_2d) и GiST-индексу sp_municipality_geom. Полигон хранится
-- как geometry, поэтому рёбра границы прямые в координатах lon/lat — так же, как
-- считает ray casting в nogeo-варианте; geography-рёбра (геодезические дуги)
-- на границе дали бы другой ответ на двух пограничных точках.
-- LEFT JOIN: муниципалитет без записей остаётся в ответе с нулём.
-- Параметров нет: обходятся все 20 муниципалитетов.

SELECT m.name AS municipality,
       COUNT(r.id) AS records
FROM municipality m
LEFT JOIN record r ON ST_Intersects(r.geom::geometry, m.geom)
GROUP BY m.name
ORDER BY records DESC, m.name;
