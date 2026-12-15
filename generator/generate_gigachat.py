#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор 50 000 записей с валидацией координат и внешних ключей.
Тексты (название, описание) новых записей создаются через GigaChat;
без GigaChat генерация не выполняется и файлы не пишутся.

Возможности:
  * исходные 260 записей (WITCH-001…WITCH-260) сохраняются как есть;
  * новые WITCH-261…WITCH-50000: справочники, координаты (центр НП + шум
    σ∈[0.03,0.08]°, границы Республики Коми), danger 1..5;
  * тексты (название, описание) новых записей — через GigaChat API (Sber):
    ключ GIGACHAT_AUTH_KEY (Authorization key = base64 от client_id:client_secret
    из developers.sber.ru) берётся из .env в корне проекта или из окружения;
    OAuth: Authorization: Basic <ключ> → access_token, чат — Authorization: Bearer.
    Этот шаг обязателен: без текстов GigaChat записи не пишутся (код выхода 1).
    Запросы идут параллельно (GIGACHAT_WORKERS, по умолчанию 4 потока) батчами
    по GIGACHAT_BATCH (по умолчанию 20 записей); ответы кэшируются в
    data/gigachat_cache.json, поэтому повторный запуск с тем же seed запросы не
    тратит. Если модель не вернула текст хотя бы для одной записи, запуск
    завершается ошибкой (код 1) и файлы не пишутся; в конце печатается объём
    текстов, полученных через GigaChat;
  * ВАЛИДАЦИЯ перед записью:
      - координаты в границах (lat 59.5767..67.5212, lon 47.9267..64.0467);
      - FK: record_type_id ∈ record_type, category_id ∈ category и
        category.record_type_id == record.record_type_id (составной FK),
        place_id, faction_id, race_id (NULL или ∈ race), rank_id (NULL или
        ∈ rank), image_id, work_id; equipment_id ∈ equipment;
      - уникальность ID записей; ≥100 записей на НП; нет пустых list-полей.

Запуск:
  pip install -r generator/requirements.txt
  cp .env.example .env      # вписать ключ GIGACHAT_AUTH_KEY
  python3 generator/generate_gigachat.py               # 50 000 записей, тексты через GigaChat
  python3 generator/generate_gigachat.py --no-write    # только проверка, файлы не писать
"""
import argparse
import csv
import json
import math
import os
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"

SEED = 20241214
TOTAL = 50000
BOUNDS = dict(lat_min=59.5767, lat_max=67.5212, lon_min=47.9267, lon_max=64.0467)



def load_dotenv(path=None):
    """Простой парсер .env (KEY=VALUE, комментарии #), без внешних зависимостей."""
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
        out[k.strip()] = v
    return out


def env_get(name):
    """Значение из окружения или из .env (файл имеет приоритет только если переменной нет)."""
    v = os.environ.get(name)
    if v:
        return v
    return load_dotenv().get(name)


# Клиент GigaChat API (Sber): тексты записей.
class GigaChatError(RuntimeError):
    pass


class GigaChatFatalError(GigaChatError):
    """Ошибка, которую бессмысленно повторять: неверный ключ, нет доступа, нет средств."""


class GigaChatRateLimit(GigaChatError):
    """429 Too Many Requests: превышен лимит одновременных потоков (Sber) — надо подождать."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class GigaChat:
    """Клиент GigaChat API (developers.sber.ru / api.giga.chat).

    Ключ — Authorization key: одна base64-строка «client_id:client_secret»
    (переменная GIGACHAT_AUTH_KEY в .env в корне проекта или в окружении).
    OAuth: «Authorization: Basic <ключ>» → access_token на 30 минут;
    сам чат — «Authorization: Bearer <токен>». С ноября 2026 целевой адрес —
    https://api.giga.chat/v1/chat/completions, старый адрес Sber —
    запасной (работает до 24.12.2026). Сертификат Минцифры → verify=False.
    """

    OAUTH_URL = os.environ.get("GIGACHAT_OAUTH_URL",
                               "https://ngw.devices.sberbank.ru:9443/api/v2/oauth")
    CHAT_URLS = [
        os.environ.get("GIGACHAT_CHAT_URL") or "https://api.giga.chat/v1/chat/completions",
        os.environ.get("GIGACHAT_CHAT_URL_OLD") or "https://gigachat.devices.sberbank.ru/api/v1/chat/completions",
    ]
    MODEL = "GigaChat"

    def __init__(self):
        self.key = self._clean_key(env_get("GIGACHAT_AUTH_KEY")
                                   or env_get("GIGACHAT_API_KEY") or "")
        self._requests = None
        self._token = None
        self._token_lock = None
        self.chat_url = None
        if self.key:
            try:
                import requests
                from urllib3.exceptions import InsecureRequestWarning
                requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
                self._requests = requests
            except ImportError:
                print("[GigaChat] нет пакета requests — установите: pip install -r generator/requirements.txt", file=sys.stderr)

    @staticmethod
    def _clean_key(value):
        """Снять кавычки, пробелы, BOM и префикс «Basic » вокруг ключа."""
        key = (value or "").lstrip("\ufeff").strip().strip('"').strip("'").strip()
        if key.lower().startswith("basic "):
            key = key[6:].strip()
        return key

    @staticmethod
    def _b64decode(text):
        """Декодировать base64 (обычный или URL-safe, с паддингом или без). None — не вышло."""
        import base64
        t = text.replace("-", "+").replace("_", "/").strip()
        t += "=" * (-len(t) % 4)
        try:
            return base64.b64decode(t, validate=True).decode("ascii")
        except Exception:
            return None

    def model_name(self):
        return (env_get("GIGACHAT_MODEL") or self.MODEL).strip()

    @property
    def available(self):
        return bool(self.key and self._requests)

    def key_problem(self):
        """Мягкая проверка ключа без обращения к сети. None — можно пробовать."""
        if not self.key:
            return "ключ не задан"
        try:
            self.key.encode("ascii")
        except UnicodeEncodeError:
            return ("в ключе не-ASCII символы — в .env осталась заготовка "
                    "«вставьте_ключ_сюда»; впишите ключ из личного кабинета")
        return None

    def _sber_auth(self):
        import threading
        import uuid
        if self._token_lock is None:
            self._token_lock = threading.Lock()
        with self._token_lock:
            if self._token:
                return self._token
            return self._sber_auth_locked(uuid)

    def _sber_auth_locked(self, uuid):
        key = self.key
        if len(key) % 4 == 1 and self._b64decode(key) is None and self._b64decode(key[:-1]):
            print("[GigaChat] в конце ключа был лишний символ — отбросил его", file=sys.stderr)
            key = key[:-1]
            self.key = key
        r = self._requests.post(
            self.OAUTH_URL,
            headers={"Authorization": f"Basic {key}", "RqUID": str(uuid.uuid4()),
                     "Content-Type": "application/x-www-form-urlencoded",
                     "Accept": "application/json"},
            data={"scope": "GIGACHAT_API_PERS"}, verify=False, timeout=30)
        if r.status_code != 200:
            raise GigaChatFatalError(
                f"OAuth Sber {r.status_code}: {(r.text or '').strip()[:200]} "
                "— ключ не подошёл (нужен Authorization key = base64 от "
                "client_id:client_secret из developers.sber.ru)")
        self._token = r.json()["access_token"]
        return self._token

    def chat(self, prompt, max_tokens=700, temperature=0.8):
        if not self._token:
            self._sber_auth()
        urls = [self.chat_url] if self.chat_url else self.CHAT_URLS
        last = None
        for url in urls:
            r = self._requests.post(
                url,
                headers={"Authorization": f"Bearer {self._token}",
                         "Content-Type": "application/json"},
                json={"model": self.model_name(),
                      "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": max_tokens, "temperature": temperature},
                verify=False, timeout=90)
            if r.status_code == 401:
                self._token = None
                return self._sber_chat_retry(prompt, max_tokens, temperature)
            if r.status_code == 402:
                raise GigaChatFatalError(
                    "Sber chat 402 Payment Required — пакет токенов GigaChat исчерпан или "
                    f"тариф не покрывает запросы: {(r.text or '').strip()[:200]}")
            if r.status_code == 429:
                raise self._rate_limit(r)
            if r.status_code == 200:
                self.chat_url = url
                return r.json()["choices"][0]["message"]["content"].strip()
            last = r
        raise GigaChatError(f"Sber chat {last.status_code}: {(last.text or '').strip()[:200]}")

    @staticmethod
    def _rate_limit(r):
        """429 Sber: слишком много одновременных потоков; Retry-After, если сервер его дал."""
        ra = None
        try:
            hdr = (getattr(r, "headers", None) or {}).get("Retry-After")
            if hdr is not None:
                ra = float(str(hdr).strip())
        except Exception:                                             # noqa: BLE001
            ra = None
        return GigaChatRateLimit(
            f"Sber chat 429 Too Many Requests — превышен лимит одновременных потоков "
            f"(у физлиц GIGACHAT_API_PERS — 1 поток, у юрлиц — 10): "
            f"{(r.text or '').strip()[:120]}", retry_after=ra)

    def _sber_chat_retry(self, prompt, max_tokens, temperature):
        """Повтор после 401: токен истёк — берём новый; второй 401 подряд уже фатален."""
        self._sber_auth()
        r = self._requests.post(
            self.chat_url or self.CHAT_URLS[0],
            headers={"Authorization": f"Bearer {self._token}",
                     "Content-Type": "application/json"},
            json={"model": self.model_name(),
                  "messages": [{"role": "user", "content": prompt}],
                  "max_tokens": max_tokens, "temperature": temperature},
            verify=False, timeout=90)
        if r.status_code == 401:
            raise GigaChatFatalError("Sber chat 401 Unauthorized — токен не принимается")
        if r.status_code == 402:
            raise GigaChatFatalError(
                "Sber chat 402 Payment Required — пакет токенов GigaChat исчерпан или "
                f"тариф не покрывает запросы: {(r.text or '').strip()[:200]}")
        if r.status_code == 429:
            raise self._rate_limit(r)
        if r.status_code != 200:
            raise GigaChatError(f"Sber chat {r.status_code}: {(r.text or '').strip()[:200]}")
        return r.json()["choices"][0]["message"]["content"].strip()

    def batch(self, items):
        """items: список (type, category, place) → список (name, description).

        Длина результата всегда равна длине items: для строк, которые модель
        не вернула или вернула не в формате, стоит None. Разбор идёт по номеру
        строки, поэтому перестановка строк в ответе не ломает соответствие.
        """
        lines = "\n".join(f"{i+1}. тип={t}; категория={c}; НП={p}" for i, (t, c, p) in enumerate(items))
        prompt = (
            "Ты пишешь записи фэнтези-каталога «Ведьмак × Республика Коми».\n"
            "Для каждой строки придумай название (2–4 слова) и описание (до 18 слов).\n"
            "Ответ строго в формате: номер|название|описание — по одной строке на запись, без нумерации иначе.\n\n"
            + lines)
        text = self.chat(prompt, max_tokens=200 + 60 * len(items))
        out = [None] * len(items)
        for ln in text.splitlines():
            ln = ln.strip()
            if not ln or "|" not in ln:
                continue
            parts = [x.strip() for x in ln.split("|")]
            if len(parts) < 3:
                continue
            num = parts[0].strip().rstrip(".)").strip()
            if num.isdigit():
                idx = int(num) - 1
                if 0 <= idx < len(out) and out[idx] is None:
                    out[idx] = (parts[1], parts[2])
        return out


# Справочники: data/reference.csv, при отсутствии файла он собирается сам.
def load_reference():
    """Читает data/reference.csv; если файла нет — строит его generate_reference.py."""
    ref_csv = DATA / "reference.csv"
    if not ref_csv.exists():
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "generator" / "generate_reference.py")], check=True)
    ref = {}
    for r in csv.DictReader(open(ref_csv, encoding="utf-8")):
        ref.setdefault(r["table"], []).append(r)
    return ref


def coord(pid_lat_lon, rng, bounds=BOUNDS):
    """центр НП + нормальный шум σ∈[0.03,0.08]°; отклоняет выход за границы."""
    lat0, lon0 = pid_lat_lon
    while True:
        sig = rng.uniform(0.03, 0.08)
        lat = rng.gauss(lat0, sig)
        lon = rng.gauss(lon0, sig)
        if bounds["lat_min"] <= lat <= bounds["lat_max"] and bounds["lon_min"] <= lon <= bounds["lon_max"]:
            return round(lat, 6), round(lon, 6)


# Канонические умения: регистр названий приводится к самому частому варианту
# в датасете, при равенстве — к варианту с заглавной буквы.
SPECIAL_ABILITIES = {
    "Знаки Игни Аксий Ирден Квен Аард": ["Игни", "Аксий", "Ирден", "Квен", "Аард"],
}


def split_abilities(text):
    """Список умений из строки датасета: разделитель — запятая;
    особый случай WITCH-001 — перечисление через пробел."""
    t = (text or "").strip()
    if not t:
        return []
    if t in SPECIAL_ABILITIES:
        return SPECIAL_ABILITIES[t]
    return [p.strip() for p in t.split(",") if p.strip()]


def build_canon(rows):
    """Канонические названия умений: самый частый вариант; при равенстве — с заглавной."""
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


# Генерация: исходные 260 записей переносятся как есть, остальные добираются
# до total по профилю частот с координатами вокруг центров НП.
def generate(total=TOTAL, seed=SEED, gc=None):
    rng = random.Random(seed)
    src_path = RAW / "witcher.csv" if (RAW / "witcher.csv").exists() else RAW / "witcher_clean.csv"
    src_rows = list(csv.DictReader(open(src_path, encoding="utf-8-sig")))

    ref = load_reference()  # если reference.csv нет, его соберёт generate_reference.py

    # Канонические умения: кэш, а если его нет — строим по датасету и сохраняем.
    canon_path = RAW / "abilities_canon.json"
    if canon_path.exists():
        canon = json.load(open(canon_path, encoding="utf-8"))
    else:
        canon = build_canon(src_rows)
        json.dump(canon, open(canon_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    # Профиль (частоты типов, НП, фракций, произведений, опасности): кэш или подсчёт.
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
    type_name = {v: k for k, v in type_id.items()}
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

    # Исходные 260 записей: id, координаты и тексты не меняются.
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

    # пулы частот из профиля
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

    # ≥100 записей на НП: добираем по каждому НП
    need_slots = []
    for pid, name, _lat, _lon in place_rows:
        need = max(0, 100 - profile["by_place"][name])
        need_slots += [pid] * need
    rest = n_new - len(need_slots)
    need_slots += [place_rows[i % len(place_rows)][0] for i in range(rest)]
    rng.shuffle(need_slots)

    # новые записи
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

    # Тексты новых записей — только через GigaChat: запросы параллельно батчами,
    # ответы кэшируются. Шаблонных текстов нет: если модель не вернула текст,
    # запись не попадает в результат и запуск завершается ошибкой.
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
        # У GigaChat лимит одновременных потоков на client_id: у физлиц (PERS) — 1,
        # у юрлиц (B2B/CORP) — 10. Поэтому по умолчанию один поток; для B2B/CORP
        # можно задать GIGACHAT_WORKERS=10. При 429 число потоков сжимается до 1 само.
        workers = max(1, int(env_get("GIGACHAT_WORKERS") or 1))
        max_retries = max(0, int(env_get("GIGACHAT_RETRIES") or 2))
        rl_retries = max(1, int(env_get("GIGACHAT_RATELIMIT_RETRIES") or 8))

        # Ограничитель одновременных запросов: при 429 сжимается до одного потока.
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
            start, batch_rows, items, key = task
            if stop.is_set():
                return start, key, batch_rows, None
            attempt = 0
            rl_attempt = 0
            while True:
                try:
                    throttle.acquire()
                    try:
                        got = gc.batch(items)
                    finally:
                        throttle.release()
                    return start, key, batch_rows, got
                except GigaChatRateLimit as e:
                    # 429 — не сбой, а лимит потоков: ждём и повторяем, сжимая параллелизм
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
                        return start, key, batch_rows, None
                    delay = min(60.0, (e.retry_after or 0) or min(60.0, 2.0 ** min(rl_attempt, 6)))
                    time.sleep(delay + random.uniform(0, 1.0))
                except GigaChatFatalError as e:
                    with stats_lock:
                        if not stats["fatal"]:
                            stats["fatal"] = True
                            stats["error"] = str(e)
                            print(f"[GigaChat] {e}", file=sys.stderr)
                    stop.set()
                    return start, key, batch_rows, None
                except Exception as e:                                  # noqa: BLE001
                    attempt += 1
                    if attempt > max_retries:
                        with stats_lock:
                            stats["failed"] += 1
                            if stats["error"] is None:
                                stats["error"] = str(e)
                                print(f"[GigaChat] батч {start}: {e}", file=sys.stderr)
                        return start, key, batch_rows, None
                    time.sleep(1.0 * attempt)

        # сначала — то, что уже лежит в кэше (без сети)
        tasks = []
        for start in range(0, n_api, batch_size):
            batch_rows = new_rows[start:start + batch_size]
            items = [(r["_tname"], r["_cname"], r["_pname"]) for r in batch_rows]
            key = json.dumps(items, ensure_ascii=False)
            if key in cache:
                stats["cached"] += apply_pairs(batch_rows, cache[key])
            else:
                tasks.append((start, batch_rows, items, key))

        total_tasks = len(tasks)
        done_tasks = 0
        last_report = time.time()
        if tasks:
            print(f"[GigaChat] запросов к API: {total_tasks} батчей по {batch_size} "
                  f"({n_api} записей), потоков: {workers}", file=sys.stderr)
            # Пул живёт, пока не опустеет план: при фатальной ошибке (неверный ключ)
            # оставшиеся батчи отменяются, а не выполняются вхолостую.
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
                    start, key, batch_rows, got = done_fut.result()
                    done_tasks += 1
                    if not stats["fatal"] and stats["failed"] >= 25 and stats["done"] + stats["cached"] == 0:
                        # 25 батчей подряд не прошли и ничего ещё не получено —
                        # API недоступен или не подходит ключ/модель: дальше не мучаем сеть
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
                            # кэш пишется не чаще раза в 5 секунд (иначе файл переписывается
                            # тысячи раз и прогон тормозит), плюс финальная запись ниже
                            if time.time() - cache_state["last_save"] >= 5:
                                json.dump(cache, open(cache_path, "w", encoding="utf-8"),
                                          ensure_ascii=False, indent=0)
                                cache_state["last_save"] = time.time()
                        stats["done"] += apply_pairs(batch_rows, got)
                        # недополученные строки батча добираем отдельным точечным запросом
                        missing_rows = [r for r in batch_rows if "name" not in r]
                        for r in missing_rows:
                            try:
                                pair = gc.batch([(r["_tname"], r["_cname"], r["_pname"])])[0]
                            except Exception:                          # noqa: BLE001
                                pair = None
                            if pair and pair[0] and pair[1]:
                                r["name"], r["description"] = pair[0].strip(), pair[1].strip()
                                stats["done"] += 1
                    now = time.time()
                    if now - last_report >= 5 or done_tasks == total_tasks:
                        done_so_far = stats["cached"] + stats["done"]
                        pct = 100.0 * done_so_far / max(1, n_api)
                        print(f"[GigaChat] {done_so_far}/{n_api} ({pct:.0f}%), батчей {done_tasks}/{total_tasks}",
                              file=sys.stderr)
                        last_report = now

        if cache:
            json.dump(cache, open(cache_path, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=0)
        # тексты, взятые из кэша, — тоже через GigaChat (получены в прошлом запуске)
        gc_done = stats["done"] + stats["cached"]
        gc_failed_batches = stats["failed"]
        gc_error = stats["error"]
        gc_fatal = stats["fatal"]
        gc_missing = sum(1 for r in new_rows[:n_api] if "name" not in r)

    for r in new_rows:
        if "name" not in r:
            # текста от GigaChat нет — запись не включается (запуск завершится ошибкой)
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


# Валидация перед записью: id, внешние ключи, составной ключ категории,
# границы координат, диапазон danger_level, минимум 100 записей на НП.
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
    return errs


def main():
    ap = argparse.ArgumentParser(
        description="Генерация 50 000 записей «Ведьмак × Республика Коми» с валидацией. "
                    "Тексты новых записей создаются через GigaChat API (Sber); "
                    "без GigaChat генерация не выполняется.")
    ap.add_argument("--total", type=int, default=TOTAL, help="сколько всего записей (по умолчанию 50000)")
    ap.add_argument("--seed", type=int, default=SEED, help="seed генератора (по умолчанию 20241214)")
    ap.add_argument("--no-write", action="store_true", help="только проверить, файлы не писать")
    a = ap.parse_args()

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
