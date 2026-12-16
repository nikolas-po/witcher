-- Q09. Пространственный join записей с полигонами муниципалитетов:
-- сколько записей попадает в каждый муниципалитет Республики Коми.
-- Вариант nogeo (без PostGIS): полигон хранится рёбрами границы
-- (municipality_edge: ring=0 — внешнее кольцо, ring=1 — дырка), принадлежность
-- точки считается лучом (ray casting): ребро пересекает горизонтальный луч
-- вправо от точки; нечётное число пересечений внешнего кольца и чётное
-- число пересечений дырок — точка внутри. Сначала отсечение по bbox
-- муниципалитета (lon_min/lon_max/lat_min/lat_max), затем по ymin/ymax ребра
-- (индекс idx_municipality_edge_y) — проверяются только рёбра на широте точки.
-- LEFT JOIN (CROSS JOIN LATERAL с count): муниципалитет без записей остаётся
-- в ответе с нулём.
-- Параметров нет: обходятся все 20 муниципалитетов.

SELECT m.name AS municipality,
       c.records
FROM municipality m
CROSS JOIN LATERAL (
    SELECT COUNT(*) AS records
    FROM record r
    CROSS JOIN LATERAL (
        SELECT count(*) FILTER (WHERE e.ring = 0) AS n_out,
               count(*) FILTER (WHERE e.ring = 1) AS n_in
        FROM municipality_edge e
        WHERE e.municipality_id = m.id
          AND e.ymin <= r.lat AND e.ymax >= r.lat
          AND (e.y1 > r.lat) <> (e.y2 > r.lat)
          AND r.lon < e.x1 + (e.x2 - e.x1) * (r.lat - e.y1) / (e.y2 - e.y1)
    ) h
    WHERE r.lon BETWEEN m.lon_min AND m.lon_max
      AND r.lat BETWEEN m.lat_min AND m.lat_max
      AND h.n_out % 2 = 1 AND h.n_in % 2 = 0
) c
ORDER BY c.records DESC, m.name;
