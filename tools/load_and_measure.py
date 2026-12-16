#!/usr/bin/env python3
"""Загрузка PostgreSQL через COPY, измерения 12 запросов и JSON-планы."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HEADER = ['query_id', 'variant', 'run', 'time_ms', 'rows', 'plan_file']
TIME_RE = re.compile(r'(?:Time|Время)\s*:\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:ms|мс)', re.I)
RECORD_COLUMNS = ['id', 'category_id', 'place_id', 'faction_id', 'race_id', 'rank_id',
                  'image_id', 'work_id', 'name', 'name_orig', 'description', 'danger_level', 'lat', 'lon']
REFERENCE_COLUMNS = {
    'record_type': ['id', 'name'], 'category': ['id', 'record_type_id', 'name'],
    'faction': ['id', 'name', 'parent_id'], 'race': ['id', 'name'], 'rank': ['id', 'name'],
    'equipment': ['id', 'name'], 'image': ['id', 'filename', 'source_url'],
    'work': ['id', 'title'], 'place': ['id', 'name', 'lat', 'lon'],
}


def dotenv():
    result = {}
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def find_psql(env):
    forced = os.environ.get('PSQL_PATH') or env.get('PSQL_PATH')
    if forced:
        if not Path(forced).is_file():
            raise SystemExit('PSQL_PATH указывает на несуществующий файл')
        return forced
    executable = shutil.which('psql')
    if executable:
        return executable
    if os.name == 'nt':
        for base in [Path('C:/OSPanel/modules/database'), Path('C:/OSPanel/modules'),
                     Path('C:/OpenServer/modules/database'), Path('C:/OpenServer/modules'),
                     Path('C:/Program Files/PostgreSQL')]:
            for path in sorted(base.glob('*/bin/psql.exe'), reverse=True):
                return str(path)
    raise SystemExit('Не найден psql: укажите PSQL_PATH в .env')


def temporary_dir():
    path = Path(tempfile.mkdtemp(prefix='witcher_'))
    if os.name != 'nt' or str(path).isascii():
        return path
    shutil.rmtree(path)
    for base in [Path(os.environ.get('PUBLIC', 'C:/Users/Public')) / 'witcher_tmp', Path('C:/witcher_tmp')]:
        try:
            base.mkdir(parents=True, exist_ok=True)
            if str(base).isascii():
                return Path(tempfile.mkdtemp(prefix='run_', dir=str(base)))
        except OSError:
            continue
    raise SystemExit('Не удалось создать временную папку с ASCII-путём')


class Database:
    def __init__(self, executable, uri, env):
        self.executable, self.uri = executable, uri
        self.environment = dict(os.environ, PGCLIENTENCODING='UTF8', LC_ALL='C', LC_MESSAGES='C', LANGUAGE='C')
        if 'PGPASSWORD' not in self.environment:
            password = os.environ.get('PG_PASSWORD', env.get('PG_PASSWORD'))
            if password is not None:
                self.environment['PGPASSWORD'] = password

    def run(self, script, timeout=1800):
        result = subprocess.run(
            [self.executable, '-X', '-w', '-q', '-A', '-t', '-v', 'ON_ERROR_STOP=1', '-d', self.uri],
            input=script, capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=timeout, env=self.environment)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or 'psql завершился с ошибкой')
        return result.stdout

    def scalar(self, sql):
        return self.run(sql, timeout=120).strip()


def read_csv(path):
    csv.field_size_limit(10**9)
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    with Path(path).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def info(db, variant):
    result = {
        'variant': variant,
        'records': db.scalar('SELECT count(*) FROM record;'),
        'record_equipment': db.scalar('SELECT count(*) FROM record_equipment;'),
        'municipality': db.scalar('SELECT count(*) FROM municipality;'),
        'db_size_bytes': db.scalar('SELECT pg_database_size(current_database());'),
        'db_size_pretty': db.scalar('SELECT pg_size_pretty(pg_database_size(current_database()));'),
        'postgresql': db.scalar('SHOW server_version;'),
        'postgis': db.scalar("SELECT coalesce((SELECT extversion FROM pg_extension WHERE extname='postgis'),'none');"),
    }
    if variant == 'nogeo':
        result['municipality_edge'] = db.scalar('SELECT count(*) FROM municipality_edge;')
    return result


def load(db, variant):
    exists = db.scalar("SELECT to_regclass('public.record') IS NOT NULL;") == 't'
    if exists:
        count = int(db.scalar('SELECT count(*) FROM record;'))
        if count:
            print(f'[load] в базе {count} записей; загрузка пропущена')
            return None
        raise RuntimeError('Обнаружена существующая пустая схема. Для первоначальной загрузки используйте новую пустую базу.')
    # Никакого TRUNCATE и повторного применения DDL с игнорированием ошибок.
    extra = db.scalar("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename<>'spatial_ref_sys';")
    if int(extra):
        raise RuntimeError('Для загрузки нужна пустая база; существующие таблицы не изменены')
    if variant == 'nogeo' and db.scalar("SELECT count(*) FROM pg_extension WHERE extname='postgis';") != '0':
        raise RuntimeError('В nogeo не должно быть PostGIS')

    data = ROOT / 'data'
    refs = read_csv(data / 'reference.csv')
    records = read_csv(data / 'records.csv')
    links = read_csv(data / 'records_equipment.csv')
    if len(records) != 50000 or len({r['id'] for r in records}) != 50000:
        raise RuntimeError('Ожидается 50000 уникальных записей')
    categories = {r['id']: r['record_type_id'] for r in refs if r['table'] == 'category'}
    if any(categories.get(r['category_id']) != r['record_type_id'] for r in records):
        raise RuntimeError('В CSV расходятся типы записей и категории')
    mun = read_csv(data / 'municipality.csv')
    tmp = temporary_dir()
    try:
        for table, columns in REFERENCE_COLUMNS.items():
            write_csv(tmp / (table + '.csv'), [r for r in refs if r['table'] == table], columns)
        write_csv(tmp / 'record.csv', records, RECORD_COLUMNS)
        write_csv(tmp / 'record_equipment.csv', links, ['record_id', 'equipment_id'])
        if variant == 'geo':
            write_csv(tmp / 'municipality.csv', mun, ['id', 'name', 'osm_id', 'wkt'])
        else:
            from shapely import wkt
            boxes, edges = [], []
            for m in mun:
                geometry = wkt.loads(m['wkt'])
                if not geometry.is_valid or geometry.geom_type not in ('Polygon', 'MultiPolygon'):
                    raise RuntimeError('Невалидный полигон: ' + m['name'])
                xmin, ymin, xmax, ymax = geometry.bounds
                boxes.append(dict(id=m['id'], name=m['name'], osm_id=m['osm_id'],
                                  lon_min=xmin, lon_max=xmax, lat_min=ymin, lat_max=ymax))
                polygons = list(geometry.geoms) if geometry.geom_type == 'MultiPolygon' else [geometry]
                for pi, poly in enumerate(polygons):
                    for ri, ring in enumerate([poly.exterior, *poly.interiors]):
                        coords = list(ring.coords)
                        for seq, (a, b) in enumerate(zip(coords, coords[1:]), 1):
                            edges.append(dict(municipality_id=m['id'], polygon_no=pi, ring_no=ri, seq=seq,
                                              x1=a[0], y1=a[1], x2=b[0], y2=b[1]))
            write_csv(tmp / 'municipality.csv', boxes,
                      ['id', 'name', 'osm_id', 'lon_min', 'lon_max', 'lat_min', 'lat_max'])
            write_csv(tmp / 'municipality_edge.csv', edges,
                      ['municipality_id', 'polygon_no', 'ring_no', 'seq', 'x1', 'y1', 'x2', 'y2'])

        def copy(table, filename, columns):
            path = (tmp / filename).as_posix().replace("'", "''")
            return f"\\copy {table}({','.join(columns)}) FROM '{path}' WITH (FORMAT csv, HEADER true)"

        # Создание схемы также откатывается, если COPY или ограничения завершатся ошибкой.
        script = ['BEGIN;', (ROOT / 'ddl' / f'{variant}_schema.sql').read_text(encoding='utf-8')]
        for table, columns in REFERENCE_COLUMNS.items():
            script.append(copy(table, table + '.csv', columns))
        script.append(copy('record', 'record.csv', RECORD_COLUMNS))
        script.append(copy('record_equipment', 'record_equipment.csv', ['record_id', 'equipment_id']))
        if variant == 'geo':
            script += ['CREATE TEMP TABLE stage_mun(id smallint,name text,osm_id bigint,wkt text) ON COMMIT DROP;',
                       copy('stage_mun', 'municipality.csv', ['id', 'name', 'osm_id', 'wkt']),
                       'INSERT INTO municipality SELECT id,name,osm_id,ST_Multi(ST_GeomFromText(wkt,4326)) FROM stage_mun;']
        else:
            script += [copy('municipality', 'municipality.csv', ['id', 'name', 'osm_id', 'lon_min', 'lon_max', 'lat_min', 'lat_max']),
                       copy('municipality_edge', 'municipality_edge.csv', ['municipality_id', 'polygon_no', 'ring_no', 'seq', 'x1', 'y1', 'x2', 'y2'])]
        script += ['COMMIT;', 'VACUUM ANALYZE;']
        start = time.perf_counter()
        db.run('\n'.join(script))
        elapsed = time.perf_counter() - start
        result = info(db, variant)
        result['load_seconds'] = f'{elapsed:.6f}'
        result['load_scope'] = 'psql startup, DDL and indexes, COPY, geometry/edge insertion, COMMIT, VACUUM ANALYZE; excludes CSV preparation'
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def split_query(text):
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() and not line.strip().startswith(('--', '\\')))
    return '\n'.join(lines[:start]), '\n'.join(lines[start:]).strip()


def query_parts(path, prepared):
    meta, body = split_query(path.read_text(encoding='utf-8'))
    if prepared:
        return meta + '\nPREPARE bench AS\n' + body, 'EXECUTE bench;'
    return meta, body


def export_plan(db, path, variant, output, prepared):
    prefix, statement = query_parts(path, prepared)
    raw = db.run(prefix + '\nEXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)\n' + statement)
    plan = json.loads(raw)
    relative = f'plans/{variant}__{path.stem}.json'
    atomic_json(output / relative, plan)
    return relative


def measure(db, variant, output, runs, warmups, prepared):
    rows = []
    tmp = temporary_dir()
    try:
        for path in sorted((ROOT / 'queries' / variant).glob('q*.sql')):
            prefix, statement = query_parts(path, prepared)
            result_file = tmp / 'rows.csv'
            # CSV вместо подсчёта строк текста: переводы строк внутри полей допустимы.
            quoted_output = result_file.as_posix().replace("'", "\\'")
            script = '\n'.join([prefix, '\\pset format csv', f"\\o '{quoted_output}'",
                                '\\timing on', statement, '\\timing off', '\\o'])
            raw = db.run(script)
            times = [float(v.replace(',', '.')) for v in TIME_RE.findall(raw)]
            if len(times) != 1:
                raise RuntimeError(path.name + ': не распознано время первого запуска')
            with result_file.open(encoding='utf-8', newline='') as f:
                nrows = sum(1 for _ in csv.reader(f))
            if not nrows:
                raise RuntimeError(path.name + ': пустой результат')
            first = times[0]
            script = [prefix, '\\o ' + ('NUL' if os.name == 'nt' else '/dev/null')]
            script += [statement] * warmups
            for _ in range(runs):
                script += ['\\timing on', statement, '\\timing off']
            script.append('\\o')
            raw = db.run('\n'.join(script))
            times = [float(v.replace(',', '.')) for v in TIME_RE.findall(raw)]
            if len(times) != runs:
                raise RuntimeError(path.name + f': получено {len(times)} измерений вместо {runs}')
            plan_file = export_plan(db, path, variant, output, prepared)
            for run, value in [('cold', first)] + [(str(i), t) for i, t in enumerate(times, 1)]:
                rows.append(dict(query_id=path.stem, variant=variant, run=run,
                                 time_ms=f'{value:.3f}', rows=nrows, plan_file=plan_file))
            print(f'  {path.stem}: строк {nrows}, первый {first:.3f} мс, медиана {statistics.median(times):.3f} мс', flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--db', help='PostgreSQL URI; по умолчанию PG_URI из .env')
    ap.add_argument('--variant', choices=['geo', 'nogeo'], help='по умолчанию PG_VARIANT из .env или имя базы')
    ap.add_argument('--skip-load', action='store_true')
    ap.add_argument('--plans-only', action='store_true', help='сохранить JSON-планы без изменения времён измерений и без загрузки')
    ap.add_argument('--prepared', action='store_true', help='измерять EXECUTE после PREPARE вместо повторного исходного SELECT')
    ap.add_argument('--runs', type=int, default=5)
    ap.add_argument('--warmups', type=int, default=2)
    ap.add_argument('--results-dir', type=Path, default=ROOT / 'results')
    a = ap.parse_args()
    env = dotenv()
    uri = a.db or os.environ.get('PG_URI') or env.get('PG_URI')
    if not uri:
        raise SystemExit('Укажите --db или PG_URI в .env')
    name = uri.split('?', 1)[0].rstrip('/').rsplit('/', 1)[-1]
    variant = a.variant or os.environ.get('PG_VARIANT') or env.get('PG_VARIANT')
    if not variant:
        variant = 'nogeo' if 'nogeo' in name.lower() else ('geo' if 'geo' in name.lower() else None)
    if variant not in ('geo', 'nogeo'):
        raise SystemExit('Укажите --variant geo или --variant nogeo')
    if a.runs < 1 or a.warmups < 0:
        raise SystemExit('Некорректное число повторов')
    output = a.results_dir
    output.mkdir(parents=True, exist_ok=True)
    (output / 'plans').mkdir(exist_ok=True)
    executable = find_psql(env)
    db = Database(executable, uri, env)
    print('[load] psql:', executable)
    print('[load] подключение:', db.scalar("SELECT current_database() || ' | ' || current_setting('server_version') || ' | ' || current_setting('server_encoding');"))
    if not a.skip_load and not a.plans_only:
        loaded = load(db, variant)
        if loaded is not None:
            # Новый журнал только для фактической первоначальной загрузки.
            (output / f'load_{variant}.txt').write_text(''.join(f'{k}={v}\n' for k, v in loaded.items()), encoding='utf-8')
    if db.scalar("SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='record' AND column_name='record_type_id';") != '0':
        raise SystemExit('База имеет старую структуру с record.record_type_id; этот загрузчик не выполняет миграции')
    atomic_json(output / f'current_{variant}.json', info(db, variant))
    raw = db.run("SELECT json_agg(s ORDER BY name) FROM (SELECT name,setting,unit,source FROM pg_settings) s;")
    atomic_json(output / f'settings_{variant}.json', json.loads(raw))
    query_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / 'queries' / variant).glob('q*.sql'))}
    if a.plans_only:
        for path in sorted((ROOT / 'queries' / variant).glob('q*.sql')):
            print(export_plan(db, path, variant, output, a.prepared))
        atomic_json(output / f'plans_meta_{variant}.json', dict(prepared=a.prepared, query_sha256=query_hashes))
        print('JSON-планы сохранены; measurements.csv и журналы загрузки не изменены')
        return
    rows = measure(db, variant, output, a.runs, a.warmups, a.prepared)
    path = output / 'measurements.csv'
    previous = read_csv(path) if path.exists() else []
    if previous and set(previous[0]) != set(HEADER):
        raise RuntimeError('Неизвестный формат существующего measurements.csv; файл не перезаписан')
    previous = [r for r in previous if r['variant'] != variant]
    all_rows = previous + rows
    all_rows.sort(key=lambda r: (r['variant'], r['query_id'], 0 if r['run'] == 'cold' else int(r['run'])))
    temporary = output / 'measurements.csv.tmp'
    write_csv(temporary, all_rows, HEADER)
    temporary.replace(path)
    metadata = dict(prepared=a.prepared, method='psql timing', runs=a.runs, warmups=a.warmups,
                    cache_reset=False, query_sha256=query_hashes, database=name)
    atomic_json(output / f'measurements_meta_{variant}.json', metadata)
    other = output / f'measurements_meta_{"nogeo" if variant == "geo" else "geo"}.json'
    if previous:
        if not other.exists():
            print('ВНИМАНИЕ: у второго варианта нет метаданных серии; перед сравнением выполните его тем же способом.')
        else:
            m = json.loads(other.read_text(encoding='utf-8'))
            if any(m.get(k) != metadata[k] for k in ('prepared', 'method', 'runs', 'warmups')):
                print('ВНИМАНИЕ: методика измерений двух вариантов различается; серии нельзя объединять без пояснения.')
    print(f'OK: {path} — {len(rows)} строк {variant} (всего {len(all_rows)})')


if __name__ == '__main__':
    main()
