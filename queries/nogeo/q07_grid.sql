-- Q07. Плотность записей по сетке 0.5° × 0.5°: топ-20 самых населённых ячеек.
-- Ячейка — левый нижний угол квадрата 0.5°: floor(координата / 0.5) * 0.5.
-- В обоих вариантах считается одинаково по колонкам lat/lon (ST_SnapToGrid
-- в PostGIS округляет к ближайшей узловой точке, а не вниз, и дал бы другую сетку).
-- Параметры: cell — размер ячейки в градусах, top — число ячеек.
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
