# Ведьмак × Республика Коми — PostgreSQL / PostGIS

Учебный проект: расширение датасета № 5 «Ведьмак» до 50 000 записей, нормализация и сравнение пространственных запросов с обычными SQL-запросами.

- Исходный датасет: `data/raw/witcher.csv`, 260 записей, 14 полей, 26 населённых пунктов.
- СУБД проекта: PostgreSQL 14.5, Windows / OpenServer Panel; для geo — PostGIS 3.6.1.
- Seed: `20241214`.
- Поставляемый набор: 50 000 записей и 149 737 связей запись–умение.
- `geo_db`: geography(Point,4326), муниципальные полигоны geometry(MultiPolygon,4326), GiST.
- `nogeo_db`: числовые lat/lon, B-tree, муниципальные bbox и рёбра, ray casting.

## Структура

```text
README.md
.env.example
ddl/geo_schema.sql
ddl/nogeo_schema.sql
generator/generate.py
generator/gigaChat_client.py
generator/generate_reference.py
generator/spatial_validation.py
generator/requirements.txt
data/raw/
data/records.csv
data/reference.csv
data/records_equipment.csv
data/municipality.csv
queries/geo/                 12 SQL-файлов
queries/nogeo/               12 SQL-файлов
tools/load_and_measure.py    загрузка, измерения, планы — один самостоятельный скрипт
docs/er.png
results/                    создаётся при запуске
report.pdf                  существующий итоговый отчёт (не включён в архив)
```

Архив содержит рабочие исходники и данные. Существующие `results/`, `report.pdf` и ваш `.env` нужно сохранить: они не включены и не заменяются. Старые вспомогательные файлы из предыдущих пакетов не входят в окончательную структуру.

В `tools` нет миграций, ремонта данных, сборщиков архива и редакторов отчёта. Генератор, клиент GigaChat, построение справочников и проверка территории — рабочие компоненты проекта.

## Установка

Нужны Python 3.9+, PostgreSQL 14.5 с клиентом psql и установленный компонент PostGIS.

```bash
python -m pip install -r generator/requirements.txt
```

Скопировать `.env.example` в `.env`, задать подключение и путь к psql. Пароль и ключ GigaChat в git не включать.

```text
PG_URI=postgresql://postgres@127.0.0.1:5432/geo_db
PG_VARIANT=geo
PG_PASSWORD=
PSQL_PATH=C:\OSPanel\modules\database\PostgreSQL-14-Win10\bin\psql.exe
```

Параметр `--db` переопределяет PG_URI, `--variant` — PG_VARIANT. Выбор варианта сам по себе не переключает адрес базы.

## Генерация данных

Для готовых CSV повторная генерация не требуется. Для генерации текстов с нуля нужно задать GIGACHAT_AUTH_KEY и выполнить:

```bash
python generator/generate.py --allow-original-outside
```

Названия и описания создаются через GigaChat API, ответы кэшируются локально в data/gigachat_cache.json. Координаты генерируются программно: центр НП плюс нормальный шум, σ∈[0.03,0.08]°. Тип, фракция, произведение и уровень опасности выбираются по частотному профилю исходника, категория — из категорий выбранного типа.

Основной seed фиксирует последовательность выбора атрибутов. Если координата вне контрольного региона, дополнительная выборка использует отдельный Random(f"{seed}:{id}"), не изменяя основной поток случайных чисел. Это позволяет воспроизводить структурные атрибуты и координаты. Seed не фиксирует ответы внешнего API; для воспроизведения текстов необходим сохранённый кэш или готовый CSV.

Контрольная территория — объединение 20 муниципальных полигонов из municipality.csv (OpenStreetMap, ODbL; OSM ID указаны в файле). Дополнительно проверяются bounds: lat 59.5767…67.5212, lon 47.9267…64.0467. Исходные WITCH-197 и WITCH-199 находятся вне контрольного полигона и сохраняются без изменения. Флаг --allow-original-outside явно разрешает это исключение; оно требует согласования с преподавателем. Для всех сгенерированных точек проверяются оба условия.

## Схема

Тип записи определяется через category.record_type_id; record.record_type_id отсутствует. Справочники отделены от основной таблицы, умения представлены M:N-связью record_equipment. Определены PK, FK, NOT NULL, UNIQUE и CHECK для координат и уровня опасности.

В geo столбцы geom таблиц record и place вычисляются из lat/lon автоматически. В nogeo рёбра муниципальных границ сохраняют номера компонентов polygon_no, колец ring_no и рёбер seq; ymin/ymax вычисляются из координат концов.

## Загрузка

Для первоначального развёртывания создать две пустые базы:

```sql
CREATE DATABASE geo_db;
CREATE DATABASE nogeo_db;
```

Загрузчик применяет DDL, выполняет клиентский COPY через psql, затем VACUUM ANALYZE. Файлы читает клиент psql, а не процесс сервера. Geo-расширение создаётся DDL автоматически. В nogeo PostGIS не нужен.

```bash
python tools/load_and_measure.py --variant geo --db postgresql://postgres@127.0.0.1:5432/geo_db
python tools/load_and_measure.py --variant nogeo --db postgresql://postgres@127.0.0.1:5432/nogeo_db
```

Заполненные базы не очищаются и не загружаются повторно. Скрипт не выполняет миграции. Для существующих баз с актуальной структурой:

```bash
python tools/load_and_measure.py --variant geo --db postgresql://postgres@127.0.0.1:5432/geo_db --skip-load
python tools/load_and_measure.py --variant nogeo --db postgresql://postgres@127.0.0.1:5432/nogeo_db --skip-load
```

Если PG_URI и PG_VARIANT заданы в .env, допустим запуск без параметров:

```bash
python tools/load_and_measure.py
```

## Измерения

По умолчанию сохраняется методика psql `\timing`: первый запуск, два прогрева и пять измерений для каждого из 12 запросов. Время включает клиентское выполнение SQL-команды, но не запуск процесса psql. Повторный разбор исходного SELECT в этом режиме не исключается.

Для серии без повторного разбора исходного SELECT добавить `--prepared` к обеим командам. PREPARE выполняется до измерений, затем измеряется EXECUTE. Параметры исходных SQL задаются переменными psql и подставляются до PREPARE. Обработка EXECUTE и клиентские накладные расходы остаются.

```bash
python tools/load_and_measure.py --variant geo --db postgresql://postgres@127.0.0.1:5432/geo_db --skip-load --prepared --results-dir results/prepared
python tools/load_and_measure.py --variant nogeo --db postgresql://postgres@127.0.0.1:5432/nogeo_db --skip-load --prepared --results-dir results/prepared
```

В отчёте нужно описывать фактически выбранный режим. Нельзя смешивать geo с --prepared и nogeo без этого флага. Кэши PostgreSQL и ОС не сбрасываются; run=cold означает первый запуск, не гарантированно холодный кэш. Минимум, медиана и максимум рассчитываются по run=1…5.

Для каждого варианта сохраняется 72 строки: 12 запросов × (первый запуск + 5 измерений). Два прогрева в CSV не записываются. Все запросы должны возвращать непустой результат; иначе скрипт останавливается.

JSON-планы можно получить отдельно, не меняя времена уже выполненной серии:

```bash
python tools/load_and_measure.py --variant geo --db postgresql://postgres@127.0.0.1:5432/geo_db --plans-only
python tools/load_and_measure.py --variant nogeo --db postgresql://postgres@127.0.0.1:5432/nogeo_db --plans-only
```

--plans-only выполняет EXPLAIN ANALYZE, то есть сами запросы исполняются, но measurements.csv и журнал загрузки не изменяются. Планы — отдельные серверные измерения, не медианы клиентских времён. Если имеющийся CSV ссылается на старые .txt-планы, они сохраняются; JSON лежит рядом под тем же именем с расширением .json.

## Запросы

| № | Задача | Параметры по умолчанию / результат |
|---|---|---|
| q01 | Радиусный поиск | Сыктывкар, 10 км |
| q02 | Ближайшие k записей | k=10 |
| q03 | Прямоугольник карты | bbox около Ухты |
| q04 | KNN по типу и фракции | монстр, Нежить, k=20 |
| q05 | Агрегация по фракциям в радиусе | Сыктывкар, 100 км |
| q06 | Ближайший НП для каждой записи | 50 000 строк |
| q07 | Плотность по сетке | шаг 0.5°, top=20 |
| q08 | Топ НП по числу записей | top=10 |
| q09 | Число записей по муниципалитетам | 20 строк |
| q10 | Число записей каждого типа в радиусе | Воркута, 150 км |
| q11 | НП в радиусе и число записей | Сыктывкар, 80 км |
| q12 | Радиус + фракция + тип + опасность + сортировка + LIMIT | Печора, 120 км, Нежить, монстр, danger≥4, top=15 |

Параметры SQL-файлов переопределяются через psql -v, например:

```bash
psql -d geo_db -v radius_m=50000 -f queries/geo/q01_radius.sql
psql -d nogeo_db -v radius_m=50000 -f queries/nogeo/q01_radius.sql
```

Расстояния в обоих вариантах согласованы с моделью сферы. Для bbox используется плоский geometry-прямоугольник. В q07 ST_SquareGrid и floor задают одинаковые полуоткрытые ячейки. В q09 nogeo применяет bbox и ray casting с обработкой компонентов, отверстий и попадания на ребро. На почти граничных точках возможны эффекты численной точности.

## Настройки СУБД

Параметры, указанные для исходной среды проекта:

| Параметр | Значение |
|---|---|
| shared_buffers | 128 MB |
| work_mem | 4 MB |
| maintenance_work_mem | 64 MB |
| effective_cache_size | 4 GB |
| random_page_cost | 4 |
| effective_io_concurrency | 0 |
| wal_buffers | 4 MB |
| max_connections | 128 |
| checkpoint_completion_target | 0.9 |

Скрипт сохраняет фактические pg_settings каждого запуска в settings_geo.json и settings_nogeo.json, включая jit и настройки параллелизма. Для сравнения обе базы должны работать на одном сервере с одинаковой конфигурацией, а измерения следует выполнять последовательно без посторонней нагрузки. Отсутствие секции JIT в плане не означает, что параметр jit выключен.

## Выходные файлы

- measurements.csv: query_id, variant, run, time_ms, rows, plan_file.
- plans/<variant>__<query>.json: EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON).
- load_<variant>.txt: время и сведения о фактической первоначальной загрузке. При пропуске загрузки файл не перезаписывается.
- current_<variant>.json: текущие количества, версии и размеры базы.
- settings_<variant>.json: фактические настройки сервера.
- measurements_meta_<variant>.json: методика серии и контрольные суммы SQL.

При полной загрузке load_seconds включает запуск psql, DDL и создание индексов, COPY, вставку пространственных данных, COMMIT и VACUUM ANALYZE, но не предварительное чтение и подготовку CSV. Старые времена загрузки могут относиться к иной методике; сравнивать их без указания этапов нельзя.

При повторном измерении заменяются только строки выбранного варианта в measurements.csv; перед сравнением нужно выполнить оба варианта одной версии SQL и одинаковым способом. Для отдельной серии указывать --results-dir.
