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
SELECT g.j * :cell AS lat0, g.i * :cell AS lon0, count(*) AS records
FROM ST_SquareGrid(:cell, ST_MakeEnvelope(47.9267,59.5767,64.0467,67.5212,4326)) g
JOIN record r ON ST_Intersects(r.geom::geometry,g.geom)
 AND r.lon >= g.i * :cell AND r.lon < (g.i+1)*:cell
 AND r.lat >= g.j * :cell AND r.lat < (g.j+1)*:cell
GROUP BY g.i,g.j
ORDER BY records DESC,g.j,g.i
LIMIT :top;
