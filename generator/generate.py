#!/usr/bin/env python3
"""Генератор 50 000 записей «Ведьмак × Республика Коми»; тексты — через GigaChat API (описание и параметры — в README.md)."""
import argparse
import csv
import json
import pathlib
import random
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"

SEED = 20241214
TOTAL = 50000
BOUNDS = dict(lat_min=59.5767, lat_max=67.5212, lon_min=47.9267, lon_max=64.0467)


# Windows-консоль (cp1251) не печатает часть символов — не падаем на этом
def _safe_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


# общие с клиентом GigaChat: .env, переменные окружения, исключения, HTTP
from gigaChat_client import GigaChat, GigaChatFatalError, GigaChatRateLimit, env_get


def load_reference():
    ref_csv = DATA / "reference.csv"
    if not ref_csv.exists():
        script = ROOT / "generator" / "generate_reference.py"
        if not script.exists():
            raise SystemExit(f"Нет файла {ref_csv} — положите его рядом с records.csv")
        import subprocess
        subprocess.run([sys.executable, str(script)], check=True)
    ref = {}
    for r in csv.DictReader(open(ref_csv, encoding="utf-8")):
        ref.setdefault(r["table"], []).append(r)
    return ref


from functools import lru_cache
from shapely import wkt, prepare
from shapely.geometry import Point
from shapely.ops import unary_union


# Контроль территории при генерации координат.
def municipalities(path):
    csv.field_size_limit(10**9)
    with pathlib.Path(path).open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    result = []
    for row in rows:
        geom = wkt.loads(row['wkt'])
        if not geom.is_valid or geom.is_empty or geom.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError('Некорректный полигон муниципалитета: ' + row['name'])
        result.append((row, geom))
    if len(result) != 20:
        raise ValueError('Ожидалось 20 муниципалитетов')
    return result


class Region:
    def __init__(self, path):
        self.geometry = unary_union([g for _, g in municipalities(path)])
        if not self.geometry.is_valid:
            raise ValueError('Объединение муниципалитетов невалидно')
        prepare(self.geometry)

    def in_bounds(self, lat, lon):
        return BOUNDS["lon_min"] <= lon <= BOUNDS["lon_max"] and BOUNDS["lat_min"] <= lat <= BOUNDS["lat_max"]

    def covers(self, lat, lon):
        return self.in_bounds(lat, lon) and self.geometry.covers(Point(lon, lat))

    def sample(self, center, rng, max_attempts=100000):
        lat0, lon0 = center
        for _ in range(max_attempts):
            sigma = rng.uniform(0.03, 0.08)
            lat, lon = round(rng.gauss(lat0, sigma), 6), round(rng.gauss(lon0, sigma), 6)
            if self.covers(lat, lon):
                return lat, lon
        raise ValueError(f'Не удалось сгенерировать точку около {center}; проверьте координаты НП')


@lru_cache(maxsize=1)
def control_region():
    return Region(DATA / "municipality.csv")


def coord(pid_lat_lon, rng, bounds=BOUNDS):
    lat0, lon0 = pid_lat_lon
    while True:
        sig = rng.uniform(0.03, 0.08)
        lat = rng.gauss(lat0, sig)
        lon = rng.gauss(lon0, sig)
        if bounds["lat_min"] <= lat <= bounds["lat_max"] and bounds["lon_min"] <= lon <= bounds["lon_max"]:
            return round(lat, 6), round(lon, 6)


SPECIAL_ABILITIES = {
    "Знаки Игни Аксий Ирден Квен Аард": ["Игни", "Аксий", "Ирден", "Квен", "Аард"],
}


# WITCH-001 перечисляет знаки через пробел
def split_abilities(text):
    t = (text or "").strip()
    if not t:
        return []
    if t in SPECIAL_ABILITIES:
        return SPECIAL_ABILITIES[t]
    return [p.strip() for p in t.split(",") if p.strip()]


def build_canon(rows):
    import collections
    variants = collections.defaultdict(collections.Counter)
    for row in rows:
        for part in split_abilities(row["abilities"]):
            variants[part.lower()][part] += 1
    canon = {}
    for low, cnt in variants.items():
        top = max(cnt.values())
        ties = [k for k, n in cnt.items() if n == top]
        canon[low] = max(ties, key=lambda x: (x[0].isupper(), x))
    return canon


def generate(total=TOTAL, seed=SEED, gc=None):
    rng = random.Random(seed)
    src_path = RAW / "witcher.csv" if (RAW / "witcher.csv").exists() else RAW / "witcher_clean.csv"
    src_rows = list(csv.DictReader(open(src_path, encoding="utf-8-sig")))

    ref = load_reference()  # если reference.csv нет, его соберёт generate_reference.py

    canon_path = RAW / "abilities_canon.json"
    if canon_path.exists():
        canon = json.load(open(canon_path, encoding="utf-8"))
    else:
        canon = build_canon(src_rows)
        json.dump(canon, open(canon_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    profile_path = RAW / "witcher_profile.json"
    if profile_path.exists():
        profile = json.load(open(profile_path, encoding="utf-8"))
    else:
        import collections
        by_type = collections.Counter(r["type"] for r in src_rows)
        by_place = collections.Counter(r["place"] for r in src_rows)
        by_faction = collections.Counter(r["faction"] for r in src_rows)
        by_work = collections.Counter(r["first_appearance"] for r in src_rows)
        by_danger = collections.Counter(r["danger_level"] for r in src_rows)
        profile = {
            "by_type": dict(by_type),
            "by_place": dict(by_place),
            "by_faction": dict(by_faction.most_common()),
            "by_work": dict(by_work.most_common()),
            "by_danger": dict(sorted(by_danger.items())),
        }
        json.dump(profile, open(profile_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    type_id = {r["name"]: int(r["id"]) for r in ref["record_type"]}
    cats_by_type = {}
    cat_owner = {}
    for r in ref["category"]:
        cid, tid = int(r["id"]), int(r["record_type_id"])
        cats_by_type.setdefault(tid, []).append((cid, r["name"]))
        cat_owner[cid] = tid
    place_rows = [(int(r["id"]), r["name"], float(r["lat"]), float(r["lon"])) for r in ref["place"]]
    place_by_name = {n: pid for pid, n, _, _ in place_rows}
    place_geo = {pid: (lat, lon) for pid, _, lat, lon in place_rows}
    fac_lookup = {r["name"]: int(r["id"]) for r in ref["faction"]}
    work_lookup = {r["title"]: int(r["id"]) for r in ref["work"]}
    img_lookup = {r["source_url"]: int(r["id"]) for r in ref["image"]}
    race_lookup = {r["name"]: int(r["id"]) for r in ref["race"]}
    rank_lookup = {r["name"]: int(r["id"]) for r in ref["rank"]}
    equip_id = {r["name"]: int(r["id"]) for r in ref["equipment"]}
    rank_names = set(rank_lookup)

    records, rec_equip = [], []

    def parse_abilities(text):
        out, seen = [], set()
        for part in split_abilities(text):
            name = canon.get(part.lower(), part)
            if name in equip_id and name not in seen:
                seen.add(name)
                out.append(name)
        return out

    for r in src_rows:
        tid = type_id[r["type"]]
        cid = next(c for c, n in cats_by_type[tid] if n == r["category"])
        records.append({
            "id": r["id"], "record_type_id": tid, "category_id": cid,
            "place_id": place_by_name[r["place"]], "faction_id": fac_lookup[r["faction"]],
            "race_id": race_lookup.get(r["category"]) if r["type"] in ("персонаж", "монстр") and r["category"] not in rank_names else "",
            "rank_id": rank_lookup.get(r["category"], ""),
            "image_id": img_lookup[r["image_url"]], "work_id": work_lookup[r["first_appearance"]],
            "name": r["name"], "name_orig": r["name_orig"], "description": r["description"],
            "danger_level": int(r["danger_level"]), "lat": float(r["lat"]), "lon": float(r["lon"]),
        })
        for a in parse_abilities(r["abilities"]):
            rec_equip.append((r["id"], equip_id[a]))

    n_new = total - len(records)

    def pool(counts, scale=1):
        out = []
        for k, n in counts.items():
            out += [k] * max(1, round(n * scale))
        return out

    type_pool = pool(profile["by_type"], 1000 / 260)
    work_pool = pool(profile["by_work"])
    danger_pool = pool({int(k): v for k, v in profile["by_danger"].items()})
    fac_pool = pool(profile["by_faction"])
    all_equip = [equip_id[a] for a in sorted(set(canon.values()))]
    top_equip = [equip_id[a] for a in ("Магия", "Когти", "Политика", "Меч", "Полёт", "яд", "Знания") if a in equip_id]
    images = [int(r["id"]) for r in ref["image"]]

    need_slots = []
    for pid, name, _lat, _lon in place_rows:
        need = max(0, 100 - profile["by_place"][name])
        need_slots += [pid] * need
    rest = n_new - len(need_slots)
    need_slots += [place_rows[i % len(place_rows)][0] for i in range(rest)]
    rng.shuffle(need_slots)

    new_rows = []
    num = 261
    for i in range(n_new):
        rid = f"WITCH-{num:03d}"
        num += 1
        tname = rng.choice(type_pool)
        tid = type_id[tname]
        cid, cname = rng.choice(cats_by_type[tid])
        pid = need_slots[i]
        lat, lon = coord(place_geo[pid], rng)
        if not control_region().covers(lat, lon):
            lat, lon = control_region().sample(place_geo[pid], random.Random(f"{seed}:{rid}"))
        race = rng.choice(list(race_lookup.values())) if tname in ("персонаж", "монстр") else ""
        rank = rng.choice(list(rank_lookup.values())) if rng.random() < 0.035 else ""
        new_rows.append(dict(
            id=rid, record_type_id=tid, category_id=cid, place_id=pid,
            faction_id=fac_lookup[rng.choice(fac_pool)],
            race_id=race, rank_id=rank,
            image_id=rng.choice(images), work_id=work_lookup[rng.choice(work_pool)],
            danger_level=rng.choice(danger_pool), lat=lat, lon=lon,
            _tname=tname, _cname=cname, _pname=next(n for p, n, _, _ in place_rows if p == pid),
        ))

    cache_path = DATA / "gigachat_cache.json"
    cache = json.load(open(cache_path, encoding="utf-8")) if cache_path.exists() else {}

    gc_done = 0
    gc_missing = len(new_rows)
    gc_failed_batches = 0
    gc_error = None
    gc_fatal = False
    n_api = len(new_rows)

    if gc is None or not gc.available:
        gc_fatal = True
        gc_error = "GigaChat не подключён (нет ключа или пакета requests)"

    if not gc_fatal:
        import threading
        from concurrent.futures import ThreadPoolExecutor, as_completed

        batch_size = max(1, int(env_get("GIGACHAT_BATCH") or 20))
        # у физлиц (PERS) лимит — 1 поток, у юрлиц — 10; при 429 потоки сжимаются до 1
        workers = max(1, int(env_get("GIGACHAT_WORKERS") or 1))
        max_retries = max(0, int(env_get("GIGACHAT_RETRIES") or 2))
        rl_retries = max(1, int(env_get("GIGACHAT_RATELIMIT_RETRIES") or 8))

        class _Throttle:
            def __init__(self, limit):
                self.limit = limit
                self.active = 0
                self.cv = threading.Condition()

            def acquire(self):
                with self.cv:
                    while self.active >= self.limit:
                        self.cv.wait(0.5)
                    self.active += 1

            def release(self):
                with self.cv:
                    self.active -= 1
                    self.cv.notify_all()

            def shrink(self):
                with self.cv:
                    self.limit = 1
                    self.cv.notify_all()

        throttle = _Throttle(workers)
        rl_state = {"hits": 0}

        cache_lock = threading.Lock()
        cache_state = {"last_save": 0.0}
        stop = threading.Event()
        stats_lock = threading.Lock()
        stats = {"done": 0, "missing": 0, "failed": 0, "error": None, "fatal": False, "cached": 0}

        def apply_pairs(batch_rows, got):
            filled = 0
            for r, pair in zip(batch_rows, got):
                if pair:
                    name, desc = pair
                    if name and desc:
                        r["name"], r["description"] = name.strip(), desc.strip()
                        filled += 1
            return filled

        def run_batch(task):
            start, batch_rows, items, key, requery = task
            if stop.is_set():
                return start, key, batch_rows, None, requery
            attempt = 0
            rl_attempt = 0
            while True:
                try:
                    throttle.acquire()
                    try:
                        got = gc.batch(items)
                    finally:
                        throttle.release()
                    return start, key, batch_rows, got, requery
                except GigaChatRateLimit as e:
                    rl_attempt += 1
                    throttle.shrink()
                    with stats_lock:
                        rl_state["hits"] += 1
                        if rl_state["hits"] in (1, 5, 20, 50, 100):
                            print(f"[GigaChat] 429: снижаю параллелизм до 1 потока, жду и повторяю "
                                  f"(случаев: {rl_state['hits']})", file=sys.stderr)
                    if rl_attempt > rl_retries:
                        with stats_lock:
                            stats["failed"] += 1
                            if stats["error"] is None:
                                stats["error"] = str(e)
                                print(f"[GigaChat] батч {start}: {e}", file=sys.stderr)
                        return start, key, batch_rows, None, requery
                    delay = min(60.0, (e.retry_after or 0) or min(60.0, 2.0 ** min(rl_attempt, 6)))
                    time.sleep(delay + random.uniform(0, 1.0))
                except GigaChatFatalError as e:
                    with stats_lock:
                        if not stats["fatal"]:
                            stats["fatal"] = True
                            stats["error"] = str(e)
                            print(f"[GigaChat] {e}", file=sys.stderr)
                    stop.set()
                    return start, key, batch_rows, None, requery
                except Exception as e:
                    attempt += 1
                    if attempt > max_retries:
                        with stats_lock:
                            stats["failed"] += 1
                            if stats["error"] is None:
                                stats["error"] = str(e)
                                print(f"[GigaChat] батч {start}: {e}", file=sys.stderr)
                        return start, key, batch_rows, None, requery
                    time.sleep(1.0 * attempt)

        def single_key(item):
            return json.dumps([item], ensure_ascii=False)

        # кэш может быть неполным: недостающее берём из точечных доборов,
        # а если их нет — батч перезапрашивается заново
        tasks = []
        incomplete_requery = 0
        for start in range(0, n_api, batch_size):
            batch_rows = new_rows[start:start + batch_size]
            items = [(r["_tname"], r["_cname"], r["_pname"]) for r in batch_rows]
            key = json.dumps(items, ensure_ascii=False)
            if key in cache:
                filled = apply_pairs(batch_rows, cache[key])
                for r, item in zip(batch_rows, items):
                    if "name" not in r and single_key(item) in cache:
                        pair = cache[single_key(item)][0]
                        if pair and pair[0] and pair[1]:
                            r["name"], r["description"] = pair[0].strip(), pair[1].strip()
                            filled += 1
                if filled == len(batch_rows):
                    stats["cached"] += filled
                    continue
                incomplete_requery += 1
                for r in batch_rows:
                    r.pop("name", None)
                    r.pop("description", None)
                # старую запись в кэше не трогаем до успешного перезапроса
                tasks.append((start, batch_rows, items, key, True))
                continue
            tasks.append((start, batch_rows, items, key, False))
        if incomplete_requery:
            print(f"[GigaChat] в кэше {incomplete_requery} батч(ей) с пропусками — перезапрашиваю их",
                  file=sys.stderr)

        total_tasks = len(tasks)
        done_tasks = 0
        last_report = time.time()
        if tasks:
            print(f"[GigaChat] запросов к API: {total_tasks} батчей по {batch_size} "
                  f"({n_api} записей), потоков: {workers}", file=sys.stderr)
            # при фатальной ошибке оставшиеся батчи отменяются
            with ThreadPoolExecutor(max_workers=workers) as pool:
                pending = {}
                it = iter(tasks)
                for _ in range(min(workers * 2, total_tasks)):
                    t = next(it, None)
                    if t is None:
                        break
                    pending[pool.submit(run_batch, t)] = None
                while pending:
                    done_fut = next(as_completed(list(pending)))
                    pending.pop(done_fut, None)
                    start, key, batch_rows, got, requery = done_fut.result()
                    done_tasks += 1
                    if not stats["fatal"] and stats["failed"] >= 25 and stats["done"] + stats["cached"] == 0:
                        # 25 батчей подряд с ошибкой и ничего не получено — прекращаем
                        with stats_lock:
                            stats["fatal"] = True
                            stats["error"] = (f"первые {stats['failed']} батчей подряд завершились ошибкой; "
                                              f"последняя — {stats['error']}")
                        stop.set()
                    if not stats["fatal"]:
                        t = next(it, None)
                        if t is not None:
                            pending[pool.submit(run_batch, t)] = None
                    if got is not None:
                        with cache_lock:
                            cache[key] = got
                            # кэш пишется не чаще раза в 5 секунд, плюс финальная запись ниже
                            if time.time() - cache_state["last_save"] >= 5:
                                json.dump(cache, open(cache_path, "w", encoding="utf-8"),
                                          ensure_ascii=False, indent=0)
                                cache_state["last_save"] = time.time()
                        stats["done"] += apply_pairs(batch_rows, got)
                    now = time.time()
                    if now - last_report >= 5 or done_tasks == total_tasks:
                        done_so_far = stats["cached"] + stats["done"]
                        pct = 100.0 * done_so_far / max(1, n_api)
                        print(f"[GigaChat] {done_so_far}/{n_api} ({pct:.0f}%), батчей {done_tasks}/{total_tasks}",
                              file=sys.stderr)
                        last_report = now

        # точечный добор: недостающие строки запрашиваем по одной, ответ — в кэш
        # под отдельным ключом, чтобы пережить перезапуск
        missing_rows = [r for r in new_rows if "name" not in r]
        if missing_rows and not stats["fatal"]:
            print(f"[GigaChat] точечный добор пропущенных строк: {len(missing_rows)}", file=sys.stderr)
            still_missing = 0
            for r in missing_rows:
                item = (r["_tname"], r["_cname"], r["_pname"])
                pair = None
                for rl_attempt in range(0, rl_retries + 1):
                    try:
                        throttle.acquire()
                        try:
                            pair = gc.batch([item])[0]
                        finally:
                            throttle.release()
                        break
                    except GigaChatRateLimit as e:
                        if rl_attempt >= rl_retries:
                            break
                        delay = min(60.0, (e.retry_after or 0) or min(60.0, 2.0 ** min(rl_attempt + 1, 6)))
                        time.sleep(delay + random.uniform(0, 1.0))
                    except GigaChatFatalError as e:
                        with stats_lock:
                            if not stats["fatal"]:
                                stats["fatal"] = True
                                stats["error"] = str(e)
                                print(f"[GigaChat] {e}", file=sys.stderr)
                        break
                    except Exception:
                        break
                if pair and pair[0] and pair[1]:
                    r["name"], r["description"] = pair[0].strip(), pair[1].strip()
                    stats["done"] += 1
                    with cache_lock:
                        cache[single_key(item)] = [pair]
                else:
                    still_missing += 1
                if stats["fatal"]:
                    break
            print(f"[GigaChat] точечный добор: получено {len(missing_rows) - still_missing}, "
                  f"не удалось {still_missing}", file=sys.stderr)

        if cache:
            json.dump(cache, open(cache_path, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=0)
        gc_done = stats["done"] + stats["cached"]
        gc_failed_batches = stats["failed"]
        gc_error = stats["error"]
        gc_fatal = stats["fatal"]
        gc_missing = sum(1 for r in new_rows[:n_api] if "name" not in r)

    for r in new_rows:
        if "name" not in r:
            continue
        r["name_orig"] = ""
        records.append({k: r[k] for k in ("id", "record_type_id", "category_id", "place_id",
                                          "faction_id", "race_id", "rank_id", "image_id", "work_id",
                                          "name", "name_orig", "description", "danger_level",
                                          "lat", "lon")})
        k = rng.randint(1, 5)
        chosen = set()
        while len(chosen) < k:
            chosen.add(rng.choice(top_equip if rng.random() < 0.6 else all_equip))
        for a in sorted(chosen):
            rec_equip.append((r["id"], a))

    gc_missing = sum(1 for r in new_rows if "name" not in r)
    stats_out = {
        "gc_done": gc_done,
        "gc_missing": gc_missing,
        "gc_failed_batches": gc_failed_batches,
        "gc_error": gc_error,
        "gc_fatal": gc_fatal,
        "gc_n_api": n_api,
    }
    return records, rec_equip, ref, new_rows, stats_out


def validate(records, rec_equip, ref):
    errs = []
    type_ids = {int(r["id"]) for r in ref["record_type"]}
    cat_owner = {int(r["id"]): int(r["record_type_id"]) for r in ref["category"]}
    place_ids = {int(r["id"]) for r in ref["place"]}
    fac_ids = {int(r["id"]) for r in ref["faction"]}
    race_ids = {int(r["id"]) for r in ref["race"]}
    rank_ids = {int(r["id"]) for r in ref["rank"]}
    img_ids = {int(r["id"]) for r in ref["image"]}
    work_ids = {int(r["id"]) for r in ref["work"]}
    equip_ids = {int(r["id"]) for r in ref["equipment"]}

    seen_ids = set()
    by_place = {}
    for r in records:
        rid = r["id"]
        if rid in seen_ids:
            errs.append(f"дубль id: {rid}")
        seen_ids.add(rid)
        if r["record_type_id"] not in type_ids:
            errs.append(f"{rid}: record_type_id={r['record_type_id']} нет в record_type")
        if r["category_id"] not in cat_owner:
            errs.append(f"{rid}: category_id={r['category_id']} нет в category")
        elif cat_owner[r["category_id"]] != r["record_type_id"]:
            errs.append(f"{rid}: категория {r['category_id']} принадлежит типу {cat_owner[r['category_id']]}, а указан тип {r['record_type_id']} (составной FK)")
        if r["place_id"] not in place_ids:
            errs.append(f"{rid}: place_id={r['place_id']} нет в place")
        if r["faction_id"] not in fac_ids:
            errs.append(f"{rid}: faction_id={r['faction_id']} нет в faction")
        if r["race_id"] not in ("", None) and r["race_id"] not in race_ids:
            errs.append(f"{rid}: race_id={r['race_id']} нет в race")
        if r["rank_id"] not in ("", None) and r["rank_id"] not in rank_ids:
            errs.append(f"{rid}: rank_id={r['rank_id']} нет в rank")
        if r["image_id"] not in img_ids:
            errs.append(f"{rid}: image_id={r['image_id']} нет в image")
        if r["work_id"] not in work_ids:
            errs.append(f"{rid}: work_id={r['work_id']} нет в work")
        if not (BOUNDS["lat_min"] <= r["lat"] <= BOUNDS["lat_max"]):
            errs.append(f"{rid}: lat={r['lat']} вне границ")
        if not (BOUNDS["lon_min"] <= r["lon"] <= BOUNDS["lon_max"]):
            errs.append(f"{rid}: lon={r['lon']} вне границ")
        if not (1 <= r["danger_level"] <= 5):
            errs.append(f"{rid}: danger_level={r['danger_level']} вне 1..5")
        by_place[r["place_id"]] = by_place.get(r["place_id"], 0) + 1
        if len(errs) > 50:
            break

    rec_ids = {r["id"] for r in records}
    for rid, eid in rec_equip:
        if rid not in rec_ids:
            errs.append(f"record_equipment: record_id={rid} нет в record")
        if eid not in equip_ids:
            errs.append(f"record_equipment: equipment_id={eid} нет в equipment")
        if len(errs) > 80:
            break

    for pid in place_ids:
        if by_place.get(pid, 0) < 100:
            errs.append(f"place_id={pid}: записей {by_place.get(pid, 0)} < 100")
    original_ids = {r["id"] for r in csv.DictReader(open(RAW / "witcher.csv", encoding="utf-8-sig"))}
    for r in records:
        if r["id"] not in original_ids and not control_region().covers(float(r["lat"]), float(r["lon"])):
            errs.append(r["id"] + ": новая точка вне контрольного региона")
    return errs


def main():
    _safe_console()
    ap = argparse.ArgumentParser(
        description="Генерация 50 000 записей «Ведьмак × Республика Коми» с валидацией. "
                    "Тексты новых записей создаются через GigaChat API (Sber); "
                    "без GigaChat генерация не выполняется.")
    ap.add_argument("--total", type=int, default=TOTAL, help="сколько всего записей (по умолчанию 50000)")
    ap.add_argument("--seed", type=int, default=SEED, help="seed генератора (по умолчанию 20241214)")
    ap.add_argument("--no-write", action="store_true", help="только проверить, файлы не писать")
    ap.add_argument("--allow-original-outside", action="store_true",
                    help="Явно сохранить исходные точки вне контрольного региона")
    a = ap.parse_args()
    region = control_region()
    originals = list(csv.DictReader(open(RAW / "witcher.csv", encoding="utf-8-sig")))
    outside = [r["id"] for r in originals if not region.covers(float(r["lat"]), float(r["lon"]))]
    if outside:
        print("Исходные точки вне контрольного региона:", ", ".join(outside))
        if not a.allow_original_outside:
            raise SystemExit("Согласуйте сохранение исходных исключений; затем используйте --allow-original-outside")

    gc = GigaChat()
    fatal = None

    if not gc.available:
        if not gc.key:
            fatal = ("не задан ключ: впишите GIGACHAT_AUTH_KEY (Authorization key = base64 от "
                     "client_id:client_secret из developers.sber.ru → Настройки API → Получить "
                     "ключ) в .env в корне проекта или в переменные окружения")
        else:
            fatal = "нет пакета requests: pip install -r generator/requirements.txt"
    else:
        problem = gc.key_problem()
        if problem:
            fatal = problem
        else:
            print(f"[GigaChat] Sber GigaChat API, модель: {gc.model_name()}", file=sys.stderr)

    if fatal:
        print("ОШИБКА: тексты записей создаются только через GigaChat, но обращение к API невозможно.",
              file=sys.stderr)
        print(f"  причина: {fatal}", file=sys.stderr)
        print("  исправьте ключ и запустите снова.", file=sys.stderr)
        raise SystemExit(2)

    records, rec_equip, ref, new_rows, st = generate(a.total, a.seed, gc)
    errs = validate(records, rec_equip, ref)

    if st["gc_fatal"] or st["gc_missing"] > 0:
        if st["gc_error"]:
            print(f"GigaChat: ошибка — {st['gc_error']}")
        print(f"ОШИБКА: через GigaChat получено текстов {st['gc_done']} из {st['gc_n_api']}; "
              f"без текстов GigaChat осталось {st['gc_missing']}. Файлы не записаны.", file=sys.stderr)
        print("  Исправьте ключ/сеть и запустите снова — уже полученные ответы лежат в кэше "
              "data/gigachat_cache.json и повторно не запрашиваются.", file=sys.stderr)
        raise SystemExit(1)

    print(f"Записей: {len(records)}, связей M:N: {len(rec_equip)}, через GigaChat: {st['gc_done']}")
    print(f"Валидация: {'ОК, ошибок нет' if not errs else f'{len(errs)} ошибок'}")
    for e in errs[:20]:
        print("  ", e)

    if not a.no_write and not errs:
        FIELDS = ["id", "record_type_id", "category_id", "place_id", "faction_id", "race_id",
                  "rank_id", "image_id", "work_id", "name", "name_orig", "description",
                  "danger_level", "lat", "lon"]
        with open(DATA / "records.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(records)
        with open(DATA / "records_equipment.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["record_id", "equipment_id"])
            w.writerows(rec_equip)
        print("Записано: data/records.csv, data/records_equipment.csv")

    if errs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
