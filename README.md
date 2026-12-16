# Ведьмак × Республика Коми — пространственная БД (PostgreSQL + PostGIS)

Учебный проект: расширение исходного датасета «Ведьмак» (260 записей) до 50 000 записей
и сравнение двух вариантов хранения на PostgreSQL:

- `geo_db` — PostGIS, `geography(Point,4326)` + GiST (`ddl/geo_schema.sql`);
- `nogeo_db` — без PostGIS, `lat`/`lon` `DOUBLE PRECISION` + B-tree (`ddl/nogeo_schema.sql`).

Две **отдельные базы**, одинаковая логика 12 запросов. В каждой базе 3НФ-схема
(справочники + `record` + `record_equipment`), а также муниципалитеты Республики Коми:
в geo — таблица `municipality` с полигоном `geometry(MultiPolygon,4326)` и GiST-индексом,
в nogeo — `municipality` (bbox) + `municipality_edge` (рёбра границы, 28 514 строк) и ray
casting в SQL. Границы — OpenStreetMap (relation `boundary=administrative`, ODbL),
20 муниципальных образований, файл `data/municipality.csv`.

## Исходные данные

- **Выданный датасет:** № 5 «Ведьмак» — CSV, 260 записей, 14 колонок
  (`id, name, name_orig, type, category, faction, lat, lon, place, description,
  abilities, image_url, danger_level, first_appearance`), 26 населённых пунктов
  Республики Коми; координаты в границах lat 59.5767…67.5212, lon 47.9267…64.0467;
  файл `data/raw/witcher.csv`.
- **СУБД:** PostgreSQL 14.5 (Windows, OpenServer Panel; `SHOW server_version` = `14.5`);
  для geo-варианта — расширение PostGIS.
- **Seed генерации:** `20241214` (константа `SEED` в `generator/generate.py`,
  переопределяется флагом `--seed`).

## Настройки СУБД, влияющие на производительность

Обе базы (`geo_db` и `nogeo_db`) работают на одном сервере PostgreSQL 14.5 (Windows,
OpenServer) с **одинаковыми настройками** — значения по умолчанию, ничего не меняли
(вывод `pg_settings`, блоки 8 кБ):

| Параметр | Значение | Смысл |
|---|---|---|
| `shared_buffers` | 16384 × 8 кБ = 128 МБ | кэш страниц сервера |
| `work_mem` | 4096 кБ = 4 МБ | память на сортировку/хеш в одном узле плана |
| `maintenance_work_mem` | 65536 кБ = 64 МБ | память на VACUUM, CREATE INDEX |
| `effective_cache_size` | 524288 × 8 кБ = 4 ГБ | оценка планировщика о размере кэша ОС |
| `random_page_cost` | 4 | цена случайного чтения страницы |
| `effective_io_concurrency` | 0 | параллелизм дисковых запросов выключен |
| `wal_buffers` | 512 × 8 кБ = 4 МБ | буфер WAL |
| `max_connections` | 128 | лимит подключений |
| `checkpoint_completion_target` | 0.9 | растягивание checkpoint |

`max_parallel_workers_per_gather` и `jit` в выводе не запрашивались; по планам:
в `q02_knn` (nogeo) — `Workers Planned: 1`, в остальных запросах параллельного плана
нет; строк `JIT` в `EXPLAIN (ANALYZE, BUFFERS)` нет — JIT не включался.

Кроме параметров конфигурации на результаты влияют:

- `VACUUM ANALYZE` после загрузки (обновляет статистику планировщика);
- индексы: B-tree `idx_record_lat_lon` (nogeo) и GiST `sp_record_geom` / `sp_place_geom` (geo);
- методика замера: 1 холодный запуск + 2 прогрева + 5 замеров; в `results/measurements.csv`
  попадают все прогоны (`run`), для сравнения берётся медиана 5 замеров после прогрева;
  время — `\timing on` самого psql, т. е. выполнение оператора (без запуска psql и без
  разбора файла); холодный запуск — отдельный процесс psql, в его время входит и первое
  обращение к файлам/кэшу;
- один и тот же компьютер для обеих баз, одинаковые набор данных и запросы.

> **Где сняты числа в `results/`:** на тестовом стенде — PostgreSQL 17.12 + PostGIS 3.5.2
> (Linux, значения параметров по умолчанию, `shared_buffers` 128 МБ, `work_mem` 4 МБ).
> На вашей машине (PostgreSQL 14.5, OpenServer) после дельта-DDL прогоните
> `tools/load_and_measure.py --skip-load` для обеих баз — файл `measurements.csv` и планы
> будут перезаписаны вашими числами; выводы (кто быстрее и почему) от версии не зависят.

## Что где лежит

```
data/raw/witcher.csv         исходный датасет (260 записей), вход генератора
data/reference.csv           справочники (576 строк)
data/records.csv             50 000 записей (WITCH-001…WITCH-50000), результат шага 1
data/records_equipment.csv   связи M:N запись–умение (149 737), результат шага 1
data/municipality.csv        20 муниципалитетов Республики Коми: id, name, osm_id,
                             wkt (WKT полигона), lat_min, lat_max, lon_min, lon_max
ddl/                         geo_schema.sql, nogeo_schema.sql
generator/                   generate.py, gigaChat_client.py, generate_reference.py,
                             requirements.txt
queries/geo, queries/nogeo   по 12 запросов с одинаковой логикой (q01…q12)
tools/load_and_measure.py    загрузка COPY + замеры + планы (создаёт results/)
tools/make_report.py         сборка report.pdf и графика из results/ + tools/er_chen.png
tools/er_chen.png            ER-диаграмма (нотация Чена) для отчёта
results/                     measurements.csv, load_*.txt, plans/, chart_geo_vs_nogeo.png
report.pdf                   отчёт (10 разделов)
DB_UPDATE.md                 пошагово: что сделать на вашей машине (PG 14.5, Windows)
```

## Развёртывание и запуск

### Шаг 1. Генерация 50 000 записей

Нужен Python 3.9+ и пакет `requests`. Тексты новых записей создаются **только через
GigaChat API**; шаблонных текстов нет.

```
pip install -r generator/requirements.txt
copy .env.example .env        # вписать GIGACHAT_AUTH_KEY (Authorization key, base64)
python generator\generate.py
```

Без ключа скрипт печатает ошибку и выходит с кодом 2, файлы не создаются.
Параметры: `--total N`, `--seed N` (по умолчанию 20241214), `--no-write`.

- ключ `GIGACHAT_AUTH_KEY` — Authorization key из developers.sber.ru → Настройки API →
  Получить ключ (одна base64-строка `client_id:client_secret`);
- запросы батчами по 20 записей (2 487 батчей на 49 740 новых записей), по умолчанию
  **1 поток** — у GigaChat лимит одновременных потоков на client_id: у физлиц
  (GIGACHAT_API_PERS) 1, у юрлиц (B2B/CORP) 10 → им можно `GIGACHAT_WORKERS=10` в `.env`;
- на `429` скрипт сам ждёт (2, 4, 8… до 60 с или `Retry-After`) и повторяет; прогресс
  печатается каждые 5 секунд;
- ответы кэшируются в `data/gigachat_cache.json`: прервать (Ctrl+C) и продолжить можно
  в любой момент — повторный запуск запросит только недостающее;
- в конце: `Записей: 50000, связей M:N: 149737, через GigaChat: 49740`,
  `Валидация: ОК, ошибок нет`, `Записано: data/records.csv, data/records_equipment.csv`.

Если в конце «Файлы не записаны» (не хватило текстов) — просто запустите ещё раз.

Результат шага 1 — `data/records.csv` (50 000 записей, 49 740 текстов через GigaChat) и
`data/records_equipment.csv` (149 737 связей M:N). `data/reference.csv` (576 строк)
собирается из `data/raw/witcher.csv` автоматически и лежит рядом.

#### Как устроен генератор (generator/generate.py + generator/gigaChat_client.py)

Генератор разделён на два файла, как требует ТЗ: `generator/generate.py` — логика
генерации и валидация; `generator/gigaChat_client.py` — клиент GigaChat API
(OAuth-токен по `GIGACHAT_AUTH_KEY`, `CHAT_URLS`, модель, пакетный запрос `batch(items)`,
исключения `GigaChatFatalError` / `GigaChatRateLimit`, `env_get`, `load_dotenv`).

- исходные 260 записей (WITCH-001…WITCH-260) переносятся как есть;
- новые WITCH-261…WITCH-50000 добираются по профилю частот исходника: тип, категория
  (согласованы между собой), фракция, произведение, раса/титул; НП — один из 26
  (≥100 записей на каждый); координаты — центр НП + нормальный шум σ∈[0.03, 0.08]°
  (точка вне границ Республики Коми отбрасывается); danger_level 1–5;
- название и описание каждой новой записи пишет GigaChat API; запросы идут батчами
  по `GIGACHAT_BATCH` (по умолчанию 20) в `GIGACHAT_WORKERS` потоков (по умолчанию 1),
  на 429 — ожидание и повтор, ответы кэшируются в `data/gigachat_cache.json`;
- без текстов GigaChat записи не пишутся: если модель не вернула текст хотя бы для
  одной записи, скрипт выходит с кодом 1 и файлы не трогает;
- перед записью выполняется валидация: уникальность id; внешние ключи (включая
  составной: `category.record_type_id` совпадает с `record.record_type_id`);
  координаты в границах lat 59.5767…67.5212, lon 47.9267…64.0467; danger_level 1–5;
  на каждый НП не меньше 100 записей.
- справочник умений: названия приводятся к самому частому варианту в датасете
  (при равенстве — к варианту с заглавной буквы); WITCH-001 перечисляет знаки через
  пробел («Знаки Игни Аксий Ирден Квен Аард» → 5 отдельных умений), остальные — через
  запятую.

#### Справочники (data/reference.csv)

Выход — `data/reference.csv` с колонками
`table, id, record_type_id, name, parent_id, filename, source_url, title, lat, lon`
(незаполненные для таблицы поля пустые):

- `record_type` — 5 значений из колонки `type`;
- `category` — уникальные пары (тип, категория); `id` сквозной, `record_type_id` — тип-владелец;
- `place` — 26 НП, координаты — центроиды записей из профиля;
- `faction` — 33 значения, `parent_id` пустой (иерархия датасетом не задана);
- `race` — значения `category` у персонажа/монстра, кроме титулов
  (титулы — фиксированный список: король, королева, император, принцесса);
- `rank` — 4 титула;
- `equipment` — канонические названия умений (149);
- `image` — уникальные `image_url`, `filename` — последний сегмент URL (220);
- `work` — 13 значений `first_appearance`, id по частоте встречаемости.

### Шаг 2. Подготовка PostgreSQL

- PostgreSQL 14.5, для geo-базы — установленный компонент **PostGIS**
  (`CREATE EXTENSION postgis` скрипт выполнит сам при применении схемы);
- базы создаются один раз (например, `geo_db` с PostGIS и `nogeo_db` без него);
- все параметры подключения — в `.env` в корне проекта (в git не попадает):

```
PG_URI=postgresql://postgres@127.0.0.1:5432/geo_db
PG_VARIANT=geo
PG_PASSWORD=
PSQL_PATH=C:\OSPanel\modules\PostgreSQL-14\bin\psql.exe
```

`PG_PASSWORD=` с пустым значением — пароля нет (OpenServer по умолчанию); строка должна
присутствовать, иначе psql попытается спросить пароль. `PSQL_PATH` необязателен, если
`psql` в PATH — скрипт сам ищет `C:\Program Files\PostgreSQL\*`, `C:\OSPanel` и
`C:\OpenServer`. Вариант (`geo`/`nogeo`) определяется по имени базы (`geo_db` → geo),
если `PG_VARIANT` не задан. Кириллица в запросах: скрипт сам выставляет
`PGCLIENTENCODING=UTF8` (иначе psql на Windows читает SQL в cp1251 и запросы с
названиями НП молча возвращают 0 строк).

**Создание баз (один раз, из psql или pgAdmin):**

```sql
CREATE DATABASE geo_db;
CREATE DATABASE nogeo_db;
-- затем в geo_db:
CREATE EXTENSION postgis;
```

Для PostgreSQL 14.5 (OpenServer): если в панели нет PostGIS, поставьте компонент
PostGIS из комплекта OpenServer либо из Stack Builder; `CREATE EXTENSION postgis`
в `geo_db` обязателен — DDL geo-схемы его тоже выполнит (`CREATE EXTENSION IF NOT EXISTS`).

### Шаг 3. Загрузка + замеры (в каждую БД — своя команда)

```
python tools\load_and_measure.py --variant geo      # PG_URI=.../geo_db
python tools\load_and_measure.py --variant nogeo    # PG_URI=.../nogeo_db
```

Скрипт сам: применит `ddl/<variant>_schema.sql`, если таблицы `record` ещё нет → порежет
CSV на таблицы → `COPY` (+ вычисление `geom` для geo; муниципалитеты: geo — WKT→geometry,
nogeo — `municipality.csv` раскладывается на `municipality` и `municipality_edge`) →
`VACUUM ANALYZE` → запишет `results/load_<variant>.txt` → прогонит каждый
`queries/<variant>/q*.sql` как psql-скрипт с параметрами по умолчанию: 1 холодный запуск
(отдельный процесс psql, вывод строк — в файл для подсчёта `rows`), 2 прогрева и 5 замеров
в одном сеансе с `\timing on` (время самого оператора) → допишет `results/measurements.csv`
в формате ТЗ `query_id, variant, run, time_ms, rows, plan_file` (`run` = `cold`, `1`…`5`;
строки прежнего прогона этого варианта заменяются) → сохранит планы
`EXPLAIN (ANALYZE, BUFFERS)` в `results/plans/<variant>__<q>.txt`.

Если БД уже заполнена (в `record` 50 000 записей) — загрузка пропускается, выполняются
только замеры (то же самое — явно `--skip-load`). Если таблицы пустые, они очищаются
через `TRUNCATE ... RESTART IDENTITY CASCADE` и заливаются заново.

**В Windows есть подвох:** `\copy` читает файлы на стороне клиента psql (не сервера),
поэтому путь к временным CSV временной папки ОС передаётся с прямыми слешами —
скрипт это уже делает, ничего править не нужно.

### Шаг 4. Что проверить после загрузки (контрольные запросы)

```sql
-- обе БД: 50000, 149737, 260 исходных записей на месте
SELECT count(*) FROM record;
SELECT count(*) FROM record_equipment;
SELECT count(*) FROM record WHERE id <= 'WITCH-260';
SELECT min(lat), max(lat), min(lon), max(lon) FROM record;
-- ≥100 записей на каждый НП
SELECT min(c) FROM (SELECT count(*) c FROM record GROUP BY place_id) t;
-- geo: geom согласован с lat/lon
SELECT count(*) FROM record
WHERE ST_Distance(geom, ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography) > 0.001;
-- муниципалитеты: 20 в обеих базах; в nogeo — ещё 28514 рёбер
SELECT count(*) FROM municipality;
SELECT count(*) FROM municipality_edge;   -- только nogeo, ожидается 28514
-- q09 в обеих базах должен дать одинаковые суммы по муниципалитетам
SELECT sum(records) FROM (SELECT count(*) records FROM municipality m
  LEFT JOIN record r ON ST_Intersects(r.geom::geometry, m.geom) GROUP BY m.name) t;
```

### Шаг 5. Если базы уже созданы по прежней схеме (без муниципалитетов)

Перезаливать 50 000 записей не нужно. Есть два равнозначных набора скриптов (результат
одинаков — проверено по md5 содержимого таблиц):

- `ddl/insert_geo_municipality.sql` и `ddl/insert_nogeo_municipality.sql` — чистый SQL без
  COPY и без файлов (данные WKT вписаны внутрь; в nogeo bbox и рёбра считаются из WKT
  запросом) — можно целиком вставить в pgAdmin → Query Tool → F5;
- короткие `ddl/update_geo_db.sql` и `ddl/update_nogeo_db.sql` — читают
  `data/municipality.csv` через `\copy` (запускать из корня проекта, где лежит `data/`);
- самодостаточные `ddl/delta_geo_municipality.sql` и `ddl/delta_nogeo_municipality.sql` —
  DDL новых таблиц + INSERT со всеми данными внутри (без `\copy` и без путей, можно открыть
  в pgAdmin и выполнить как скрипт).

Короткие скрипты:

```
psql -d geo_db   -v ON_ERROR_STOP=1 -f ddl\update_geo_db.sql
psql -d nogeo_db -v ON_ERROR_STOP=1 -f ddl\update_nogeo_db.sql
```

Самодостаточные (альтернатива, например для pgAdmin):

```
psql -d geo_db   -v ON_ERROR_STOP=1 -f ddl\delta_geo_municipality.sql
psql -d nogeo_db -v ON_ERROR_STOP=1 -f ddl\delta_nogeo_municipality.sql
```

Дельта идемпотентна (повторный запуск ничего не ломает и не дублирует строки): в geo
добавляются `municipality` (20 полигонов) + GiST `sp_municipality_geom` + GiST
`sp_record_geom_2d` по выражению `(geom::geometry)`; в nogeo — `municipality`,
`municipality_edge` (28 514 рёбер) + `idx_municipality_edge_y`. Оба скрипта заканчиваются
`ANALYZE`. Проверка: `SELECT count(*) FROM municipality;` → 20;
`SELECT count(*) FROM municipality_edge;` (nogeo) → 28514.

После дельты переснимите замеры без загрузки (только запросы q01–q12, обе базы):

```
python tools\load_and_measure.py --variant geo   --skip-load
python tools\load_and_measure.py --variant nogeo --skip-load
python tools\make_report.py          # пересобрать график и report.pdf
```

Проверить дельту на стенде: `geo_old`/`nogeo_old` — клоны баз, из которых удалили
муниципалитеты, затем применили дельту; q09 дал тот же md5 (`69747322…`), что и на
базах, созданных по новым DDL, и план geo пошёл по `sp_record_geom_2d`.

## Результаты (results/)

`results/` не заполняется вручную — все файлы создаёт `tools/load_and_measure.py`
при каждом прогоне из шага 3:

- `results/measurements.csv` — по строке на запрос, вариант и прогон:
  `query_id, variant, run, time_ms, rows, plan_file`; `run` = `cold` (первый запуск) и
  `1`…`5` (5 замеров после 2 прогревов; время — `\timing`, т. е. время самого оператора,
  без запуска psql);
- `results/plans/<variant>__<q>.txt` — план `EXPLAIN (ANALYZE, BUFFERS)` каждого запроса
  (по 12 файлов на вариант);
- `results/load_<variant>.txt` — записи, муниципалитеты, время загрузки, размер БД, версия;
- `results/chart_geo_vs_nogeo.png` — график медиан (строит `tools/make_report.py`).

В архиве лежат `measurements.csv` (обе базы, PostgreSQL 17.12 + PostGIS 3.5.2) и планы
всех 12 запросов обоих вариантов; `data/records.csv` и `data/records_equipment.csv`
создаются на своей машине командой из шага 1 (в архив они не входят). График и
`report.pdf` пересобираются командой `python tools/make_report.py` (нужны пакеты
`reportlab`, `matplotlib`, `Pillow`).

**Перегенерация `results/`** (обе базы уже залиты — загрузка пропускается):

```
python tools\load_and_measure.py --variant geo   --db postgresql://postgres@127.0.0.1:5432/geo_db   --skip-load
python tools\load_and_measure.py --variant nogeo --db postgresql://postgres@127.0.0.1:5432/nogeo_db --skip-load
```

Каждая команда заменяет строки своего варианта в `measurements.csv` и перезаписывает
свои 12 файлов планов `results/plans/<variant>__q*.txt`. `results/load_*.txt`
пишутся только при загрузке (без `--skip-load`), поэтому остаются как есть.
Чтобы переснять и их — очистите `record` (скрипт сам сделает `VACUUM ANALYZE`)
и запустите команду без `--skip-load`.

## Запросы (одинаковая логика в geo и nogeo)

Каждый запрос — psql-скрипт. Параметры заданы переменными psql с значениями по умолчанию
(`\if :{?имя} \else \set имя значение \endif`) и переопределяются при запуске:
`psql -d geo_db -f queries/geo/q01_radius.sql -v center='Ухта' -v radius_m=10000`.
Текстовые параметры подставляются как `:'center'`, числовые — как `:radius_m`.

| № | Файл | Тема | Параметры (по умолчанию) |
|---|---|---|---|
| q01 | `q01_radius.sql` | записи в радиусе 25 км от Сыктывкара (радиусный поиск) | `center='Сыктывкар'`, `radius_m=25000` |
| q02 | `q02_knn.sql` | 10 ближайших записей к точке (KNN) | `lat=61.6688`, `lon=50.8364`, `k=10` |
| q03 | `q03_bbox.sql` | bbox вокруг Ухты (geo: `ST_Intersects`; `&&` для geography даёт ложные попадания) | `b_lon_min=53.55`, `b_lon_max=53.85`, `b_lat_min=63.45`, `b_lat_max=63.70` |
| q04 | `q04_knn_filter.sql` | KNN с фильтром по типу и фракции: ближайшие «монстры» фракции «Нежить» | `lat`, `lon`, `rtype='монстр'`, `faction='Нежить'`, `k=10` |
| q05 | `q05_agg_radius.sql` | агрегация по фракциям в радиусе 100 км: COUNT, AVG(danger_level) | `center`, `radius_m=100000` |
| q06 | `q06_nearest_place_lateral.sql` | для каждого НП — ближайшая запись (LATERAL × 26) | — |
| q07 | `q07_grid.sql` | плотность по сетке 0.5° (floor в обоих вариантах), топ-20 | `cell=0.5`, `top=20` |
| q08 | `q08_top_places.sql` | топ-10 НП по числу записей | `top=10` |
| q09 | `q09_municipality_join.sql` | пространственный join с полигонами 20 муниципалитетов (geo: `ST_Intersects(r.geom::geometry, m.geom)`; nogeo: bbox + ray casting по `municipality_edge`) | — |
| q10 | `q10_type_radius.sql` | число записей каждого типа в радиусе 150 км от Воркуты | `center='Воркута'`, `radius_m=150000` |
| q11 | `q11_within_place.sql` | НП в радиусе 80 км от Сыктывкара + число их записей | `center='Сыктывкар'`, `radius_m=80000` |
| q12 | `q12_combined.sql` | монстры `danger_level >= 4` в радиусе 120 км от Печоры, топ-15 | `center='Печора'`, `radius_m=120000`, `rtype='монстр'`, `danger_min=4`, `top=15` |

Семантика, выровненная между вариантами (результаты всех 12 запросов в geo и nogeo
**побайтно совпадают**):

- расстояние в geo считается по сфере: `ST_DWithin(..., false)` / `ST_Distance(..., false)`
  (use_spheroid=false), радиус R = 6 371 008.7714 м — та же формула гаверсинуса, что в nogeo;
- префильтр-прямоугольник в nogeo (`dlat`, `dlon`) вычисляется из радиуса и широты центра:
  `dlat = degrees(R·1.001/6371008.7714)`, `dlon = degrees(asin(sin(R/6371008.7714)/cos(lat)))·1.001`;
- q07 в обоих вариантах — `floor(lat/0.5)*0.5`, `floor(lon/0.5)*0.5` (ST_SnapToGrid округляет
  к ближайшему узлу и дал бы другую сетку);
- q09: полигон в geo хранится как `geometry` (плоские рёбра lon/lat) — как и ray casting
  в nogeo; geography-рёбра (геодезические дуги) на границе дали бы другой ответ;
- встроенный тип `polygon @>` в PostgreSQL для «точка в полигоне» не используется: на
  9 пограничных точках он расходится с PostGIS и ray casting.

## Особенности данных (важно для защиты)

- все координаты — в bounds исходного датасета (lat 59.5767…67.5212, lon 47.9267…64.0467),
  как требует ТЗ; прямоугольник шире контура Республики Коми: по границе РК из OSM
  (relation 115136) 874 записи Койгородка (и 2 из исходных 260) лежат вне контура —
  центр Койгородка стоит почти на границе (60.0015; 51.0015), шум σ=0.03–0.08° разбрасывает
  точки по обе стороны;
- в исходных данных НП «Усть-Цильма» имеет координаты 65.99893; 56.70388 (реальная
  Усть-Цильма — на ~53.7° в. д.), поэтому в q09 все её записи попадают в полигон
  Усинского муниципального округа, а Усть-Цилемский район получает 0;
- полигоны муниципалитетов — настоящие границы OSM (не ячейки Вороного): 20 муниципальных
  образований, 28 536 вершин, сумма площадей ≈ площади контура РК, перекрытий нет.

## Сборка отчёта

```
pip install reportlab matplotlib Pillow
python tools/make_report.py
```

Читает `results/measurements.csv`, `results/load_*.txt`, `results/plans/`, рисует
`results/chart_geo_vs_nogeo.png` и собирает `report.pdf`. ER-диаграмма — `tools/er_chen.png`.
