#!/usr/bin/env python3
"""Загрузка CSV в PostgreSQL (COPY) и замеры запросов q01–q12; методика и команды — в README.md."""
import argparse
import csv
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DDL = ROOT / "ddl"
QUERIES = ROOT / "queries"
RESULTS = ROOT / "results"
PLANS = RESULTS / "plans"

# psql печатает время по локали: "Time: 12.3 ms" (en) или "Время: 12,3 мс" (ru, десятичная запятая)
TIME_RE = re.compile(r"(?:Time|Время)\s*:\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:ms|мс)", re.IGNORECASE)


def parse_times(text):
    """Времена из вывода psql: запятая -> точка, cp1251-вывод тоже читаем."""
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            text = text.decode("cp1251", errors="replace")
    return [float(x.replace(",", ".")) for x in TIME_RE.findall(text)]
MEASURE_HEADER = ["query_id", "variant", "run", "time_ms", "rows", "plan_file"]


# На Windows %TEMP% может содержать кириллицу, а \copy и \o открывают файл через ANSI-кодировку
def make_tmpdir():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="witcher_load_"))
    if os.name != "nt" or str(tmp).isascii():
        return tmp
    shutil.rmtree(tmp, ignore_errors=True)
    cands = []
    pub = os.environ.get("PUBLIC")
    if pub:
        cands.append(pathlib.Path(pub) / "witcher_load_tmp")
    drive = os.environ.get("SystemDrive", "C:")
    cands.append(pathlib.Path(drive + "\\") / "witcher_load_tmp")
    for base in cands:
        try:
            base.mkdir(parents=True, exist_ok=True)
            sub = pathlib.Path(tempfile.mkdtemp(prefix="wl_", dir=str(base)))
            if str(sub).isascii():
                return sub
            shutil.rmtree(sub, ignore_errors=True)
        except OSError:
            continue
    return tmp


def load_dotenv(path=None):
    path = pathlib.Path(path) if path else (ROOT / ".env")
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v and v != "вставьте_ключ_сюда":
            out[k.strip()] = v
    return out


def env_get(name):
    v = os.environ.get(name)
    if v:
        return v
    return load_dotenv().get(name)


def dotenv_has_key(name):
    path = ROOT / ".env"
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            if line.split("=", 1)[0].strip() == name:
                return True
    return False


def find_psql():
    forced = env_get("PSQL_PATH")
    if forced and pathlib.Path(forced).exists():
        return forced
    exe = shutil.which("psql")
    if exe:
        return exe
    if os.name == "nt":
        cands = []
        base = pathlib.Path(r"C:\Program Files\PostgreSQL")
        if base.exists():
            for d in sorted(base.glob("*"), reverse=True):
                cands.append(d / "bin" / "psql.exe")
        for root in (pathlib.Path(r"C:\OSPanel"), pathlib.Path(r"C:\OpenServer"),
                     pathlib.Path(os.environ.get("SystemDrive", "C:") + "\\OSPanel")):
            mods = root / "modules"
            if mods.exists():
                for d in sorted(mods.glob("PostgreSQL*"), reverse=True):
                    cands.append(d / "bin" / "psql.exe")
        for p in cands:
            if p.exists():
                return str(p)
    for cand in ("/usr/lib/postgresql/*/bin/psql", "/opt/homebrew/opt/postgresql*/bin/psql"):
        hits = sorted(pathlib.Path("/").glob(cand.lstrip("/")))
        if hits:
            return str(hits[-1])
    raise SystemExit(
        "Не найден psql: укажите путь в .env (PSQL_PATH=...\\modules\\PostgreSQL-14\\bin\\psql.exe) "
        "или добавьте папку bin PostgreSQL в PATH")


PSQL = None
NULL_DEV = "NUL" if os.name == "nt" else "/dev/null"


# Все ключи psql идут до -d: на Windows разбор аргументов обрывается на первом позиционном
# аргументе, и вызов вида "psql <uri> -c ..." молча игнорирует ключи и ждёт ввод.
def psql(db, sql, *, stdin=None, capture=True, timeout=120):
    cmd = [PSQL, "-d", db, "-w", "-v", "ON_ERROR_STOP=1", "-At", "-q"]
    env = dict(os.environ, LC_ALL="C", LC_MESSAGES="C", LANGUAGE="C")
    try:
        if stdin is not None:
            return subprocess.run(cmd, input=stdin, capture_output=capture, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return subprocess.run(cmd + ["-c", sql], capture_output=capture, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise SystemExit(
            f"psql не ответил за {timeout} с на запрос {sql[:80]!r}.\n"
            "Обычно это значит, что psql ждёт ввод пароля (или сервер завис).\n"
            "Проверьте .env: PG_PASSWORD (строка должна быть даже пустой: PG_PASSWORD=),\n"
            "PG_URI и что PostgreSQL запущен в панели OpenServer.")


def db_name(db):
    # из URI вида postgresql://user@host:5432/dbname?params берём только имя БД
    path = db.split("?", 1)[0]
    return path.rstrip("/").rsplit("/", 1)[-1]


def split_meta(sql_text):
    """Отделить psql-команды/комментарии (\\set, \\if, -- …) от SQL-оператора запроса."""
    lines = sql_text.splitlines()
    pos = 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or s.startswith("--") or s.startswith("\\"):
            continue
        pos = i
        break
    return "\n".join(lines[:pos]), "\n".join(lines[pos:])


def count_output_rows(path):
    if not path.exists():
        return 0
    return len([l for l in path.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()])


def build_table_csvs(outdir, variant):
    outdir.mkdir(parents=True, exist_ok=True)
    for need in ("reference.csv", "records.csv", "records_equipment.csv", "municipality.csv"):
        if not (DATA / need).exists():
            raise SystemExit(f"Нет файла data/{need} — сначала должен отработать генератор "
                             "(python generator/generate.py)")
    ref = list(csv.DictReader(open(DATA / "reference.csv", encoding="utf-8")))
    by_table = {}
    for r in ref:
        by_table.setdefault(r["table"], []).append(r)

    def write(fname, rows, fields):
        with open(outdir / fname, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
            w.writerow(fields)
            for r in rows:
                w.writerow([r.get(k, "") for k in fields])

    write("record_type.csv", by_table.get("record_type", []), ["id", "name"])
    write("category.csv", by_table.get("category", []), ["id", "record_type_id", "name"])
    write("place.csv", by_table.get("place", []), ["id", "name", "lat", "lon"])
    write("faction.csv", by_table.get("faction", []), ["id", "name", "parent_id"])
    write("race.csv", by_table.get("race", []), ["id", "name"])
    write("rank.csv", by_table.get("rank", []), ["id", "name"])
    write("equipment.csv", by_table.get("equipment", []), ["id", "name"])
    write("image.csv", by_table.get("image", []), ["id", "filename", "source_url"])
    write("work.csv", by_table.get("work", []), ["id", "title"])

    rec = list(csv.DictReader(open(DATA / "records.csv", encoding="utf-8")))
    rec_fields = ["id", "record_type_id", "category_id", "place_id", "faction_id",
                  "race_id", "rank_id", "image_id", "work_id", "name", "name_orig",
                  "description", "danger_level", "lat", "lon"]
    write("record.csv", rec, rec_fields)
    re_ = list(csv.DictReader(open(DATA / "records_equipment.csv", encoding="utf-8")))
    write("record_equipment.csv", re_, ["record_id", "equipment_id"])

    # муниципалитеты: geo — полигон WKT, nogeo — bbox + рёбра границы
    with open(DATA / "municipality.csv", encoding="utf-8", newline="") as f:
        csv.field_size_limit(10 ** 9)
        mun = list(csv.DictReader(f))
    if variant == "geo":
        write("municipality.csv", mun, ["id", "name", "osm_id", "wkt"])
    else:
        write("municipality_bbox.csv", mun,
              ["id", "name", "osm_id", "lon_min", "lon_max", "lat_min", "lat_max"])
        rows = []
        for m in mun:
            wkt = m["wkt"]
            body = wkt[wkt.index("((") + 2: wkt.rindex("))")]
            for ri, part in enumerate(body.split("),(")):
                pts = [tuple(map(float, p.split())) for p in part.split(",")]
                for si in range(len(pts) - 1):
                    (x1, y1), (x2, y2) = pts[si], pts[si + 1]
                    rows.append((m["id"], ri, si + 1, x1, y1, x2, y2))
        with open(outdir / "municipality_edge.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["municipality_id", "ring", "seq", "x1", "y1", "x2", "y2"])
            w.writerows(rows)


def load(db, variant):
    schema = DDL / f"{variant}_schema.sql"
    applied = psql(db, "SELECT to_regclass('public.record') IS NOT NULL;").stdout.strip()
    if applied == "t":
        n0 = psql(db, "SELECT count(*) FROM record;").stdout.strip()
        if n0.isdigit() and int(n0) > 0:
            size = psql(db, "SELECT pg_size_pretty(pg_database_size(current_database()));").stdout.strip()
            print(f"[load] в {db_name(db)} уже {n0} записей — загрузку пропускаю "
                  f"(размер БД {size}); для чистой загрузки пересоздайте БД или очистите таблицы")
            return None
    if applied != "t":
        r = subprocess.run([PSQL, "-d", db, "-w", "-v", "ON_ERROR_STOP=1", "-q", "-f", str(schema)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
        if r.returncode != 0:
            print(f"[load] схема {schema.name} применена не полностью — повторяю с пропуском "
                  "существующих объектов")
            subprocess.run([PSQL, "-d", db, "-w", "-v", "ON_ERROR_STOP=0", "-q", "-f", str(schema)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
            chk2 = psql(db, "SELECT to_regclass('public.record') IS NOT NULL;").stdout.strip()
            if chk2 != "t":
                raise SystemExit(f"Ошибка применения схемы {schema.name}:\n{r.stderr[-1500:]}")
        if variant == "geo":
            ext = psql(db, "SELECT extname FROM pg_extension WHERE extname = 'postgis';").stdout.strip()
            if ext != "postgis":
                raise SystemExit("Расширение postgis не установлено в этой БД: CREATE EXTENSION postgis; "
                                 "(нужен пакет PostGIS для вашей версии PostgreSQL)")
    else:
        print(f"[load] схема уже есть в {db_name(db)} — применяю DDL заново с ON_ERROR_STOP=0 (таблицы не затираются)")
        subprocess.run([PSQL, "-d", db, "-w", "-v", "ON_ERROR_STOP=0", "-q", "-f", str(schema)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300)

    tmp = make_tmpdir()
    print(f"[load] временные CSV: {tmp}")
    build_table_csvs(tmp, variant)
    posix = lambda q: pathlib.Path(q).as_posix()

    rec_cols = ("id,record_type_id,category_id,place_id,faction_id,race_id,rank_id,image_id,work_id,"
                "name,name_orig,description,danger_level,lat,lon")
    geo_geom = variant == "geo"

    def copy(target, fname, cols=None):
        tgt = f"{target}({cols})" if cols else target
        return f"\\copy {tgt} FROM '{posix(tmp / (fname + '.csv'))}' WITH (FORMAT csv, HEADER true)"

    mun_tables = "municipality" if variant == "geo" else "municipality_edge, municipality"
    load_sql = ["BEGIN;",
                f"TRUNCATE record_equipment, record, {mun_tables}, place, "
                "faction, category, record_type, race, rank, equipment, image, work "
                "RESTART IDENTITY CASCADE;"]
    if geo_geom:
        # geom в geo-схеме NOT NULL, а в CSV только lat/lon: грузим во временные таблицы
        # и вычисляем geom при вставке
        load_sql += [
            "CREATE TEMP TABLE stg_place (id SMALLINT, name VARCHAR(100), lat DOUBLE PRECISION, lon DOUBLE PRECISION);",
            "CREATE TEMP TABLE stg_record (id VARCHAR(12), record_type_id SMALLINT, category_id SMALLINT, "
            "place_id SMALLINT, faction_id SMALLINT, race_id SMALLINT, rank_id SMALLINT, image_id SMALLINT, "
            "work_id SMALLINT, name VARCHAR(255), name_orig VARCHAR(255), description TEXT, "
            "danger_level SMALLINT, lat DOUBLE PRECISION, lon DOUBLE PRECISION);",
            "CREATE TEMP TABLE stg_mun (id SMALLINT, name VARCHAR(100), osm_id INTEGER, wkt TEXT);",
        ]
    for t in ["record_type", "category", "faction", "race", "rank", "equipment", "image", "work"]:
        load_sql.append(copy(t, t))
    if geo_geom:
        load_sql.append(copy("stg_place", "place"))
        load_sql.append(copy("stg_record", "record"))
        load_sql.append(copy("stg_mun", "municipality"))
        load_sql.append(
            "INSERT INTO place (id, name, lat, lon, geom) "
            "SELECT id, name, lat, lon, ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography FROM stg_place;")
        load_sql.append(
            f"INSERT INTO record ({rec_cols}, geom) "
            "SELECT id, record_type_id, category_id, place_id, faction_id, race_id, rank_id, image_id, "
            "work_id, name, name_orig, description, danger_level, lat, lon, "
            "ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography FROM stg_record;")
        load_sql.append(
            "INSERT INTO municipality (id, name, osm_id, geom) "
            "SELECT id, name, osm_id, ST_Multi(ST_GeomFromText(wkt, 4326)) FROM stg_mun;")
    else:
        load_sql.append(copy("place", "place", "id,name,lat,lon"))
        load_sql.append(copy("record", "record", rec_cols))
        load_sql.append(copy("municipality", "municipality_bbox"))
        load_sql.append(copy("municipality_edge", "municipality_edge"))
    load_sql.append(copy("record_equipment", "record_equipment"))
    load_sql.append("COMMIT;")
    load_sql.append("VACUUM ANALYZE;")

    t0 = time.perf_counter()
    r2 = subprocess.run([PSQL, "-d", db, "-w", "-v", "ON_ERROR_STOP=1", "-q"], input="\n".join(load_sql),
                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=1800)
    dt = time.perf_counter() - t0
    shutil.rmtree(tmp, ignore_errors=True)
    if r2.returncode != 0:
        print(r2.stderr[-2000:])
        raise SystemExit("Ошибка загрузки")
    size = psql(db, "SELECT pg_size_pretty(pg_database_size(current_database()));").stdout.strip()
    size_bytes = psql(db, "SELECT pg_database_size(current_database());").stdout.strip()
    cnt = psql(db, "SELECT count(*) FROM record;").stdout.strip()
    eq = psql(db, "SELECT count(*) FROM record_equipment;").stdout.strip()
    mun = psql(db, "SELECT count(*) FROM municipality;").stdout.strip()
    ver = psql(db, "SHOW server_version;").stdout.strip()
    pgis = psql(db, "SELECT COALESCE((SELECT extversion FROM pg_extension WHERE extname='postgis'), 'none');").stdout.strip()
    print(f"Загружено: record={cnt}, record_equipment={eq}, municipality={mun}, "
          f"время={dt:.2f}s, размер БД={size} ({size_bytes} байт), PostgreSQL {ver}, postgis: {pgis}")
    return {"variant": variant, "records": cnt, "record_equipment": eq, "municipality": mun,
            "load_seconds": f"{dt:.3f}", "db_size_bytes": size_bytes,
            "db_size_pretty": size, "postgresql": ver, "postgis": pgis}



def write_db_info(db, variant):
    """Снять сведения о текущей БД (для results/load_<variant>.txt при --skip-load)."""
    q = lambda sql: psql(db, sql).stdout.strip()
    def one(sql, default="—"):
        v = q(sql)
        return v if v else default
    size = one("SELECT pg_size_pretty(pg_database_size(current_database()));")
    info = {
        "variant": variant,
        "records": one("SELECT count(*) FROM record;"),
        "record_equipment": one("SELECT count(*) FROM record_equipment;"),
        "municipality": one("SELECT count(*) FROM municipality;"),
        "db_size_bytes": one("SELECT pg_database_size(current_database());"),
        "db_size_pretty": size,
        "postgresql": one("SHOW server_version;"),
        "postgis": one("SELECT COALESCE((SELECT extversion FROM pg_extension WHERE extname='postgis'), 'none');"),
    }
    if variant == "nogeo":
        info["municipality_edge"] = one("SELECT count(*) FROM municipality_edge;")
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / f"load_{variant}.txt", "w", encoding="utf-8") as f:
        for k, v in info.items():
            f.write(f"{k}={v}\n")
    print(f"[load] сведения о БД: PostgreSQL {info['postgresql']}, postgis {info['postgis']}, "
          f"размер {size}, municipality {info['municipality']}")
    return info


def measure(db, variant, runs=5, warmups=2):
    RESULTS.mkdir(parents=True, exist_ok=True)
    PLANS.mkdir(parents=True, exist_ok=True)
    tmp = make_tmpdir()
    qdir = QUERIES / variant
    rows_out = []
    for qf in sorted(qdir.glob("q*.sql")):
        qid = qf.stem
        text = qf.read_text(encoding="utf-8")
        meta, body = split_meta(text)
        plan_rel = f"plans/{variant}__{qid}.txt"

        # 1) холодный запуск: отдельный процесс psql, вывод строк — в файл (для подсчёта rows)
        out_file = pathlib.Path(tmp) / f"{variant}__{qid}.out"
        if out_file.exists():
            out_file.unlink()
        cold_script = "\n".join([
            meta, f"\\o {pathlib.Path(out_file).as_posix()}",
            "\\timing on", body, "\\timing off", "\\o", ""])
        r = psql(db, "", stdin=cold_script, timeout=900)
        if r.returncode != 0:
            print(f"{qid} ({variant}): ОШИБКА холодного запуска: {r.stderr[:500]}")
            continue
        tms = parse_times(r.stdout)
        cold_ms = tms[0] if tms else float("nan")
        if not tms:
            print(f"  [{qid}] время холодного запуска не распознано; хвост вывода psql: "
                  f"{r.stdout[-120:]!r} {r.stderr[-200:]!r}")
        n_rows = count_output_rows(out_file)

        # 2) 2 прогрева (без хронометража) + 5 замеров в одном сеансе
        parts = [meta, f"\\o {NULL_DEV}"]
        for _ in range(warmups):
            parts.append(body)
        for _ in range(runs):
            parts += ["\\timing on", body, "\\timing off"]
        parts += ["\\o", ""]
        r2 = psql(db, "", stdin="\n".join(parts), timeout=1800)
        if r2.returncode != 0:
            print(f"{qid} ({variant}): ОШИБКА замеров: {r2.stderr[:500]}")
            continue
        times = parse_times(r2.stdout)
        if len(times) < runs:
            print(f"{qid} ({variant}): получено {len(times)} из {runs} замеров. "
                  f"Хвост stdout psql: {r2.stdout[-200:]!r}; stderr: {r2.stderr[:200]!r}")
        times = times[:runs]

        # 3) план: EXPLAIN (ANALYZE, BUFFERS) того же оператора
        plan_script = meta + "\nEXPLAIN (ANALYZE, BUFFERS)\n" + body + "\n"
        rp = psql(db, "", stdin=plan_script, timeout=900)
        (PLANS / f"{variant}__{qid}.txt").write_text(rp.stdout + rp.stderr, encoding="utf-8")

        rows_out.append(dict(query_id=qid, variant=variant, run="cold",
                             time_ms=f"{cold_ms:.3f}", rows=n_rows, plan_file=plan_rel))
        for i, t in enumerate(times, 1):
            rows_out.append(dict(query_id=qid, variant=variant, run=str(i),
                                 time_ms=f"{t:.3f}", rows=n_rows, plan_file=plan_rel))
        med = statistics.median(times) if times else float("nan")
        print(f"  {qid}: строк {n_rows}, холодный {cold_ms:.3f} мс, медиана {med:.3f} мс")
    shutil.rmtree(tmp, ignore_errors=True)
    return rows_out


def guess_variant(db, variant):
    if variant:
        return variant
    v = (env_get("PG_VARIANT") or "").strip().lower()
    if v in ("geo", "nogeo"):
        return v
    name = db_name(db).lower()
    if "nogeo" in name or "no_geo" in name:
        return "nogeo"
    if "geo" in name:
        return "geo"
    raise SystemExit("Не удалось определить вариант: укажите --variant geo|nogeo "
                     "или добавьте PG_VARIANT=geo|nogeo в .env")


def run_order(run):
    return (0, 0) if run == "cold" else (1, int(run))


def main():
    global PSQL
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="postgresql URI; если не задан — берётся PG_URI из .env")
    ap.add_argument("--variant", choices=["geo", "nogeo"], help="вариант; если не задан — PG_VARIANT из .env или из имени БД")
    ap.add_argument("--skip-load", action="store_true")
    ap.add_argument("--runs", type=int, default=5, help="число замеров после прогрева (по умолчанию 5)")
    ap.add_argument("--warmups", type=int, default=2, help="число прогревов (по умолчанию 2)")
    a = ap.parse_args()

    db = a.db or (env_get("PG_URI") or "").strip()
    if not db:
        raise SystemExit("Не задана строка подключения: укажите --db или добавьте в .env\n"
                         "  PG_URI=postgresql://postgres@localhost:5432/geo_db")
    variant = guess_variant(db, a.variant)

    pwd = env_get("PG_PASSWORD")
    if pwd and not os.environ.get("PGPASSWORD"):
        os.environ["PGPASSWORD"] = pwd
    elif not pwd and "PGPASSWORD" not in os.environ and dotenv_has_key("PG_PASSWORD"):
        os.environ["PGPASSWORD"] = ""
    # psql на Windows берёт кодировку консоли (cp1251), а SQL и CSV в UTF-8
    if not os.environ.get("PGCLIENTENCODING"):
        os.environ["PGCLIENTENCODING"] = "UTF8"

    PSQL = find_psql()
    print(f"[load] psql: {PSQL}")
    print(f"[load] БД: {db}  (вариант {variant})")

    try:
        chk = subprocess.run([PSQL, "-d", db, "-w", "-At", "-q", "-c",
                              "SELECT current_database() || ' | ' || current_setting('server_version') || ' | ' || current_setting('server_encoding');"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=60)
    except subprocess.TimeoutExpired:
        raise SystemExit(
            "psql не ответил за 60 с при проверке подключения.\n"
            "Скорее всего psql ждёт пароль: проверьте PG_PASSWORD в .env "
            "(строка должна быть даже пустой: PG_PASSWORD=) и что PostgreSQL запущен в OpenServer.")
    if chk.returncode != 0:
        raise SystemExit(
            "Не удалось подключиться к базе:\n  " + (chk.stderr or chk.stdout).strip()[:800] + "\n"
            "Проверьте в .env: PG_URI (например postgresql://postgres@127.0.0.1:5432/geo_db),\n"
            "PG_PASSWORD (пусто, если пароль пустой — строка PG_PASSWORD= без значения),\n"
            "PSQL_PATH (путь к psql.exe OpenServer, если psql не в PATH).\n"
            "Сервер PostgreSQL должен быть запущен из панели OpenServer.")
    print(f"[load] подключение OK: {chk.stdout.strip()}")

    if not a.skip_load:
        res = load(db, variant)
        if res is not None:
            RESULTS.mkdir(parents=True, exist_ok=True)
            with open(RESULTS / f"load_{variant}.txt", "w", encoding="utf-8") as f:
                for k, v in res.items():
                    f.write(f"{k}={v}\n")
        else:
            # база уже залита — загрузка пропущена, но сведения о БД всё равно фиксируем
            write_db_info(db, variant)
    else:
        # загрузка пропущена — сведения о БД (версия, размер) всё равно снимаем,
        # чтобы report.pdf показывал вашу СУБД, а не данные прежнего прогона
        write_db_info(db, variant)

    rows = measure(db, variant, runs=a.runs, warmups=a.warmups)
    out = RESULTS / "measurements.csv"
    old = []
    if out.exists():
        with open(out, encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames == MEASURE_HEADER:
                old = [x for x in rd if x.get("variant") != variant]
    allrows = old + rows
    allrows.sort(key=lambda r: (r["variant"], r["query_id"], run_order(r["run"])))
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MEASURE_HEADER)
        w.writeheader()
        w.writerows(allrows)
    print(f"OK: {out} — {len(rows)} строк {variant} (всего {len(allrows)})")


if __name__ == "__main__":
    main()
