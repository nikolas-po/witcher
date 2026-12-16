-- q08_top_places: Топ населённых пунктов по числу привязанных записей.
-- Ожидаемая размерность: не более top.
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
