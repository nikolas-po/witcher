-- Q08. Топ-10 населённых пунктов по числу привязанных записей.
-- Геометрия здесь не нужна: связь record.place_id → place.id и обычный JOIN,
-- далее GROUP BY по названию и сортировка по убыванию количества.
-- Одинаково работает в обоих вариантах (geo и nogeo).
-- Параметры: top — сколько НП вернуть.
\if :{?top}
\else
\set top 10
\endif

SELECT p.name AS place,
       COUNT(*) AS records
FROM record r
JOIN place p ON p.id = r.place_id
GROUP BY p.name
ORDER BY records DESC, p.name
LIMIT :top;
