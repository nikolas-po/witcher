-- Q04. KNN с фильтром по типу и фракции: 10 ближайших записей типа «монстр»
-- фракции «Нежить» к точке (50.8364; 61.6688).
-- Вариант geo: тот же оператор <-> (GiST-индекс sp_record_geom), но к результату
-- добавляются фильтры по типу и фракции (JOIN по справочникам).
-- Параметры: lat, lon — точка; rtype — тип записи; faction — фракция; k — сколько ближайших.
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
\set k 10
\endif

SELECT r.id,
       r.name,
       r.danger_level,
       f.name AS faction,
       ROUND(ST_Distance(r.geom, ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')'), false)::numeric, 3) AS distance_m
FROM record r
JOIN record_type rt ON rt.id = r.record_type_id AND rt.name = :'rtype'
JOIN faction f ON f.id = r.faction_id AND f.name = :'faction'
ORDER BY r.geom <-> ST_GeogFromText('SRID=4326;POINT(' || :lon || ' ' || :lat || ')')
LIMIT :k;
