-- q07_grid: Топ ячеек пространственной сетки по числу записей.
-- Ожидаемая размерность: не более top.
\if :{?cell}
\else
\set cell 0.5
\endif
\if :{?top}
\else
\set top 20
\endif

SELECT floor(r.lat / :cell) * :cell AS lat0,
       floor(r.lon / :cell) * :cell AS lon0,
       COUNT(*) AS records
FROM record r
GROUP BY 1, 2
ORDER BY records DESC, lat0, lon0
LIMIT :top;
