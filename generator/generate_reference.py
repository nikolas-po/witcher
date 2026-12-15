#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сборка справочников (data/reference.csv) из исходного датасета.
Профиль и канонические умения строятся из data/raw/witcher.csv автоматически
(кэшируются в data/raw/witcher_profile.json и abilities_canon.json, если их нет).

Выход — один CSV с колонками:
  table, id, record_type_id, name, parent_id, filename, source_url, title, lat, lon
Незаполненные для таблицы поля — пустые.

Правила:
  * record_type  — 5 значений из колонки type;
  * category     — уникальные пары (type, category); category.id уникален,
                   record_type_id — тип-владелец;
  * place        — 26 НП, координаты — центроиды из профиля;
  * faction      — 33 значения, parent_id = NULL (иерархия не задана датасетом);
  * race         — значения category, которые встречаются только у персонажа/монстра
                   и не являются титулами (эвристика: не входит в RANK_VALUES);
  * rank         — титулы-значения category (король, королева, император, принцесса);
  * equipment    — канонические умения (abilities_canon.json: 149);
  * image        — уникальные image_url: filename = последний сегмент URL;
  * work         — 13 first_appearance (id по частоте встречаемости).
"""
import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "reference.csv"

RANK_VALUES = {"король", "королева", "император", "принцесса"}

SRC = RAW / "witcher.csv" if (RAW / "witcher.csv").exists() else RAW / "witcher_clean.csv"
rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))


def build_profile(rows):
    """Профиль датасета: частоты типов, НП, фракций, произведений, опасности и центроиды НП."""
    import collections
    by_type = collections.Counter(r["type"] for r in rows)
    by_place = collections.Counter(r["place"] for r in rows)
    by_faction = collections.Counter(r["faction"] for r in rows)
    by_work = collections.Counter(r["first_appearance"] for r in rows)
    by_danger = dict(sorted(collections.Counter(r["danger_level"] for r in rows).items()))
    pts = collections.defaultdict(list)
    for r in rows:
        pts[r["place"]].append((float(r["lat"]), float(r["lon"])))
    centroids = {}
    for name in sorted(pts):
        pp = pts[name]
        lats = [x for x, _ in pp]
        lons = [y for _, y in pp]
        centroids[name] = {
            "count": len(pp),
            "lat_mean": round(sum(lats) / len(lats), 6),
            "lon_mean": round(sum(lons) / len(lons), 6),
            "lat_min": min(lats), "lat_max": max(lats),
            "lon_min": min(lons), "lon_max": max(lons),
        }
    lats = [float(r["lat"]) for r in rows]
    lons = [float(r["lon"]) for r in rows]
    return {
        "total": len(rows),
        "bounds": {"lat_min": min(lats), "lat_max": max(lats),
                   "lon_min": min(lons), "lon_max": max(lons)},
        "by_type": dict(by_type),
        "n_places": len(by_place),
        "by_place": dict(by_place),
        "places_centroids": centroids,
        "n_factions": len(by_faction),
        "by_faction": dict(by_faction.most_common()),
        "n_works": len(by_work),
        "by_work": dict(by_work.most_common()),
        "by_danger": by_danger,
    }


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
    for r in rows:
        for part in split_abilities(r["abilities"]):
            variants[part.lower()][part] += 1
    canon = {}
    for low, cnt in variants.items():
        top = max(cnt.values())
        ties = [k for k, n in cnt.items() if n == top]
        canon[low] = max(ties, key=lambda x: (x[0].isupper(), x))
    return canon


_profile_cache = RAW / "witcher_profile.json"
if _profile_cache.exists():
    profile = json.load(open(_profile_cache, encoding="utf-8"))
else:
    profile = build_profile(rows)
    json.dump(profile, open(_profile_cache, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

_canon_cache = RAW / "abilities_canon.json"
if _canon_cache.exists():
    canon = json.load(open(_canon_cache, encoding="utf-8"))
else:
    canon = build_canon(rows)
    json.dump(canon, open(_canon_cache, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

out_rows = []


def emit(**kw):
    base = dict(table="", id="", record_type_id="", name="", parent_id="",
                filename="", source_url="", title="", lat="", lon="")
    base.update(kw)
    out_rows.append(base)


# Типы записей: 5 значений колонки type в порядке первого появления.
types = list(profile["by_type"].keys())  # персонаж, монстр, локация, артефакт, сущность
for i, t in enumerate(types, 1):
    emit(table="record_type", id=i, name=t)

# Категории: уникальные пары (тип, категория), id сквозной по первому появлению.
pairs = []
seen = set()
for r in rows:
    key = (r["type"], r["category"])
    if key not in seen:
        seen.add(key)
        pairs.append(key)
type_id = {t: i for i, t in enumerate(types, 1)}
for i, (t, c) in enumerate(pairs, 1):
    emit(table="category", id=i, record_type_id=type_id[t], name=c)

# Населённые пункты: 26 НП, координаты — центроиды записей из профиля.
places = list(profile["places_centroids"].items())
for i, (name, c) in enumerate(places, 1):
    emit(table="place", id=i, name=name, lat=round(c["lat_mean"], 6), lon=round(c["lon_mean"], 6))

# Фракции: 33 значения; иерархия датасетом не задана, parent_id пустой.
for i, (name, _) in enumerate(profile["by_faction"].items(), 1):
    emit(table="faction", id=i, name=name)

# Титулы: четыре значения category — король, королева, император, принцесса.
for i, r in enumerate(sorted(RANK_VALUES), 1):
    emit(table="rank", id=i, name=r)

# Расы и виды: значения category у персонажа и монстра, кроме титулов.
race_names = []
for r in rows:
    if r["type"] in ("персонаж", "монстр") and r["category"] not in RANK_VALUES:
        if r["category"] not in race_names:
            race_names.append(r["category"])
for i, n in enumerate(race_names, 1):
    emit(table="race", id=i, name=n)

# Умения и снаряжение: 149 канонических названий после нормализации регистра.
equip_names = sorted(set(canon.values()))
for i, n in enumerate(equip_names, 1):
    emit(table="equipment", id=i, name=n)

# Изображения: уникальные image_url, filename — последний сегмент URL.
img_urls = []
seen_img = set()
for r in rows:
    u = r["image_url"].strip()
    if u and u not in seen_img:
        seen_img.add(u)
        img_urls.append(u)
for i, u in enumerate(img_urls, 1):
    emit(table="image", id=i, filename=u.rsplit("/", 1)[-1], source_url=u)

# Произведения: 13 значений first_appearance, id по частоте встречаемости.
for i, (title, _cnt) in enumerate(profile["by_work"].items(), 1):
    emit(table="work", id=i, title=title)

with open(OUT, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["table", "id", "record_type_id", "name", "parent_id",
                                      "filename", "source_url", "title", "lat", "lon"])
    w.writeheader()
    w.writerows(out_rows)

import collections
cnt = collections.Counter(r["table"] for r in out_rows)
print(f"OK: {OUT} — строк {len(out_rows)}")
for t, n in cnt.items():
    print(f"  {t:12s} {n}")
