-- q09_municipality_join: Число записей в каждом муниципалитете.
-- Ожидаемая размерность: 20.
SELECT m.name AS municipality,c.records
FROM municipality m
CROSS JOIN LATERAL (
 SELECT count(*) AS records
 FROM record r
 WHERE r.lon BETWEEN m.lon_min AND m.lon_max
   AND r.lat BETWEEN m.lat_min AND m.lat_max
   AND EXISTS (
    SELECT e.polygon_no
    FROM municipality_edge e
    WHERE e.municipality_id=m.id AND e.ymin<=r.lat AND e.ymax>=r.lat
    GROUP BY e.polygon_no
    HAVING bool_or(
      r.lon BETWEEN least(e.x1,e.x2) AND greatest(e.x1,e.x2)
      AND (r.lon-e.x1)*(e.y2-e.y1)=(r.lat-e.y1)*(e.x2-e.x1)
    ) OR count(*) FILTER (WHERE
      (e.y1>r.lat)<>(e.y2>r.lat)
      AND r.lon < e.x1+(e.x2-e.x1)*(r.lat-e.y1)/nullif(e.y2-e.y1,0)
    ) % 2=1
   )
) c
ORDER BY records DESC,m.name;
