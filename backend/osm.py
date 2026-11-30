"""附近餐廳：即時向 OpenStreetMap 查「這一帶有甚麼吃的」。

做法：Nominatim 的 viewbox + bounded 搜尋（免費、不需 key），
關鍵字用「restaurant」「餐廳」，再加少量「cafe」，
只保留 amenity 屬於餐廳類的結果。

為甚麼不用 Overpass：實測這條網絡連 overpass-api.de 回 502、
鏡像站逾時，Nominatim 反而穩定。Nominatim 的使用政策要求低頻，
所以每次查詢結果快取兩小時，而且一次最多三個關鍵字。

限制（要如實告知）：
- OSM 是社群資料，名稱與位置大致可信，但營業時間、價位經常沒有。
- 沒有評分、沒有人均消費，所以一律標「無券，按原價」。
"""

import json
import math
import pathlib
import re
import time
import urllib.parse
import urllib.request

from . import opening
from .geo import haversine_km, travel_detail

UA = {"User-Agent": "Huishitong/0.1 (school project; Macau restaurant recommender)"}
CACHE_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "osm_cache.json"
TTL = 60 * 60 * 2

FOOD_TYPES = {
    "restaurant", "cafe", "fast_food", "food_court", "bakery", "bar", "pub",
    "ice_cream", "beverages", "deli",
}

_cache: dict = {}


def _load() -> dict:
    global _cache
    if not _cache:
        try:
            _cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _cache = {}
    return _cache


def _save() -> None:
    try:
        CACHE_PATH.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _key(lat: float, lng: float, radius: int) -> str:
    # v2：搜尋詞加入快餐與麥當勞，舊快取不可再用
    return f"v2|{lat:.4f},{lng:.4f},{radius}"


def _search(keyword: str, lat: float, lng: float, radius: int) -> list:
    dlat = radius / 111320.0
    dlng = radius / (111320.0 * max(0.2, math.cos(math.radians(lat))))
    viewbox = f"{lng - dlng:.5f},{lat + dlat:.5f},{lng + dlng:.5f},{lat - dlat:.5f}"
    params = {
        "q": keyword,
        "format": "jsonv2",
        "limit": "40",
        "bounded": "1",
        "viewbox": viewbox,
        "accept-language": "zh-TW",
        "addressdetails": "1",
        "extratags": "1",
    }
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _fuzzy_known(name: str, known: set[str]) -> bool:
    n = name.replace(" ", "").lower()
    for k in known:
        kk = k.replace(" ", "").lower()
        if kk and len(kk) >= 2 and (kk in n or n in kk):
            return True
    return False


TYPE_ZH = {
    "restaurant": "餐廳", "cafe": "咖啡店", "coffee_shop": "咖啡店", "fast_food": "快餐",
    "food_court": "美食廣場", "bakery": "餅店", "bar": "酒吧", "pub": "酒吧",
    "ice_cream": "雪糕", "beverages": "飲品", "deli": "熟食",
    "chinese": "中菜", "portuguese": "葡國菜", "japanese": "日本菜", "korean": "韓國菜",
    "thai": "泰國菜", "vietnamese": "越南菜", "indian": "印度菜", "italian": "意大利菜",
    "noodle": "麵食", "pizza": "薄餅", "burger": "漢堡", "local": "本地菜",
    "asian": "亞洲菜", "dessert": "甜品", "seafood": "海鮮", "vegetarian": "素食",
    "dim_sum": "點心", "bbq": "燒烤", "hotpot": "火鍋", "sushi": "壽司",
    "breakfast": "早餐", "tea": "茶飲", "sandwich": "三文治", "cake": "蛋糕",
}

DAY_ZH = {"Mo": "一", "Tu": "二", "We": "三", "Th": "四", "Fr": "五", "Sa": "六", "Su": "日"}


def _hours_zh(h: str) -> str:
    """把 OSM 的 Mo-Su 09:00-18:00 變成「每日 09:00–18:00」。"""
    if not h:
        return ""
    text = h
    text = text.replace("Mo-Su", "每日").replace("Mo-Su,PH", "每日")
    for en, zh in DAY_ZH.items():
        text = re.sub(rf"\b{en}\b", "星期" + zh, text)
    text = re.sub(r"(星期.)-(星期.)", r"\1至\2", text)
    text = text.replace("-", "–").replace("–", "–", 1) if False else text
    # 時間段的減號轉成連接號，日期範圍保持
    text = re.sub(r"(\d{2}:\d{2})-(\d{2}:\d{2})", r"\1–\2", text)
    return text.strip()


JUNK_SUFFIX = ("馬路", "大馬路", "街", "路", "巷", "圓形地", "廣場", "前地")
JUNK_RE = re.compile(r"(.{2,6})\1{2,}")


def _looks_like_junk(name: str) -> bool:
    """過濾 Nominatim 偶爾回傳的街道名、亂碼名（例如有人把店名改成 fafafa）。"""
    n = (name or "").strip()
    if len(n) < 2 or len(n) > 28:
        return True
    if n.endswith(JUNK_SUFFIX):
        return True
    if JUNK_RE.search(n):
        return True
    if re.fullmatch(r"[\d\s\-–—]+", n):
        return True
    return False


_EXTRA = None


def _extras() -> dict:
    """人手核對的網上資料（人均、評分），以 OSM id 對應。"""
    global _EXTRA
    if _EXTRA is None:
        path = pathlib.Path(__file__).resolve().parent.parent / "data" / "places_extra.json"
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            _EXTRA = {r["osm"]: r for r in rows if r.get("osm")}
        except Exception:
            _EXTRA = {}
    return _EXTRA


_PLACES = None


def _places() -> list[dict]:
    """隨程式部署的 OSM 餐飲資料（388 間），不用每次上網查。"""
    global _PLACES
    if _PLACES is None:
        path = pathlib.Path(__file__).resolve().parent.parent / "data" / "places_osm.json"
        try:
            _PLACES = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            _PLACES = []
    return _PLACES


def _local_nearby(lat, lng, radius, limit, exclude, wd, mins):
    out = []
    for place in _places():
        name = place.get("name") or ""
        if not name or name in exclude or _fuzzy_known(name, exclude):
            continue
        km = haversine_km(lat, lng, place["lat"], place["lng"])
        if km * 1000 > radius:
            continue
        detail = travel_detail(lat, lng, place["lat"], place["lng"])
        hours = place.get("hours_raw") or ""
        ex = _extras().get(place.get("osm") or "") or {}
        if ex.get("status") in ("closed", "unconfirmed"):
            continue
        out.append({
            "name": (ex.get("display_name") or name)[:40],
            "cuisine": place.get("cuisine") or "",
            "hours": _hours_zh(hours),
            "hours_raw": hours,
            "address": place.get("addr") or "",
            "type": place.get("type") or "",
            "type_zh": place.get("type_zh") or "",
            "km": round(km, 2),
            "walk": detail["walk"],
            "lat": place["lat"],
            "lng": place["lng"],
            "open_now": opening.open_now(hours, wd, mins),
            "phone": place.get("phone") or "",
            "wheelchair": place.get("wheelchair"),
            "takeaway": place.get("takeaway"),
            "diet_veg": place.get("diet_veg"),
            "halal": place.get("halal"),
            "avg": ex.get("avg"),
            "avg_min": ex.get("avg_min"),
            "avg_max": ex.get("avg_max"),
            "rating": ex.get("rating"),
            "rating_src": ex.get("rating_src") or "",
            "price_src": ex.get("price_src") or "",
            "price_note": ex.get("note") or "",
            "veg": ex.get("veg"),
            "source": "osm_local",
        })
    out.sort(key=lambda x: x["km"])
    seen, unique = set(), []
    for item in out:
        if item["name"] in seen:
            continue
        seen.add(item["name"])
        unique.append(item)
    shortlist = unique[:14]
    shortlist.sort(key=lambda n: (n["walk"], 0 if n.get("hours") else 1))
    return shortlist[:limit]


def nearby_cuisine(lat, lng, term, radius=2500, limit=6):
    """按菜式找附近的店（例如「印度菜」），不受 600 米與 8 間上限限制。"""
    from .clock import now_info
    now = now_info()
    out = []
    for place in _places():
        ex = _extras().get(place.get("osm") or "") or {}
        if ex.get("status") in ("closed", "unconfirmed"):
            continue
        text = (f"{place.get('cuisine') or ''} {place.get('name') or ''} "
                f"{ex.get('display_name') or ''}")
        if term not in text:
            continue
        name = place.get("name") or ""
        if not name:
            continue
        km = haversine_km(lat, lng, place["lat"], place["lng"])
        if km * 1000 > radius:
            continue
        detail = travel_detail(lat, lng, place["lat"], place["lng"])
        hours = place.get("hours_raw") or ""
        out.append({
            "name": (ex.get("display_name") or name)[:40],
            "cuisine": place.get("cuisine") or "",
            "hours": _hours_zh(hours),
            "hours_raw": hours,
            "address": place.get("addr") or "",
            "type": place.get("type") or "",
            "type_zh": place.get("type_zh") or "",
            "km": round(km, 2),
            "walk": detail["walk"],
            "lat": place["lat"],
            "lng": place["lng"],
            "open_now": opening.open_now(hours, now["weekday"], now["minutes"]),
            "phone": place.get("phone") or "",
            "avg": ex.get("avg"),
            "rating": ex.get("rating"),
            "rating_src": ex.get("rating_src") or "",
            "price_src": ex.get("price_src") or "",
            "veg": ex.get("veg"),
            "source": "osm_cuisine",
        })
    out.sort(key=lambda x: x["km"])
    return out[:limit]


def nearby(lat: float, lng: float, radius: int = 600, limit: int = 8,
           exclude: set[str] | None = None, keywords: list[str] | None = None,
           weekday: int | None = None, minutes: int | None = None) -> list[dict]:
    """回傳附近餐廳（按距離排序）。任何失敗都回空 list，不影響主流程。

    keywords：指定搜尋詞（例如想吃壽司就傳 ["壽司"]），預設用一般餐廳關鍵字。
    weekday / minutes：用來判斷「此刻是否營業」，不傳就用澳門現在時間。
    """
    exclude = exclude or set()
    if weekday is None or minutes is None:
        from .clock import now_info
        _n = now_info()
        weekday, minutes = _n["weekday"], _n["minutes"]
    wd, mins = weekday, minutes

    # 先用隨程式部署的 OSM 資料（快、離線可用）；找不到才上網查。
    if not keywords:
        local = _local_nearby(lat, lng, radius, limit, exclude, wd, mins)
        if local:
            return local

    cache = _load()
    k = _key(lat, lng, radius) + (("|" + "|".join(keywords)) if keywords else "")

    entry = cache.get(k)
    if entry and time.time() - entry.get("ts", 0) < TTL:
        raw = entry.get("items", [])
    else:
        raw = []
        seen = set()
        for kw in (keywords or ("restaurant", "餐廳", "fast_food", "麥當勞")):
            try:
                for item in _search(kw, lat, lng, radius):
                    oid = f"{item.get('osm_type')}/{item.get('osm_id')}"
                    if oid in seen:
                        continue
                    seen.add(oid)
                    raw.append(item)
            except Exception:
                continue
            time.sleep(1.1)   # 遵守 Nominatim 每秒一次的上限
        cache[k] = {"ts": time.time(), "items": raw}
        _save()

    out = []
    for item in raw:
        typ = (item.get("type") or item.get("class") or "").lower()
        if typ not in FOOD_TYPES:
            continue
        name = (item.get("name") or (item.get("display_name") or "").split(",")[0]).strip()
        if not name or len(name) < 2 or _looks_like_junk(name):
            continue
        if name in exclude or _fuzzy_known(name, exclude):
            continue
        try:
            plat, plng = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue

        km = haversine_km(lat, lng, plat, plng)
        detail = travel_detail(lat, lng, plat, plng)
        extra = item.get("extratags") or {}
        hours = (extra.get("opening_hours") or "")[:40]
        out.append({
            "name": name[:40],
            "cuisine": TYPE_ZH.get((extra.get("cuisine") or "").split(";")[0].strip().lower(),
                                   (extra.get("cuisine") or "").split(";")[0][:30]),
            "cuisine_en": (extra.get("cuisine") or "").split(";")[0][:30],
            "hours": _hours_zh(hours),
            "hours_raw": hours,
            "address": " ".join(x for x in (
                extra.get("addr:street"), extra.get("addr:housenumber")) if x)[:60],
            "type": typ,
            "type_zh": TYPE_ZH.get(typ, typ),
            "km": round(km, 2),
            "walk": detail["walk"],
            "lat": round(plat, 6),
            "lng": round(plng, 6),
            "open_now": opening.open_now(hours, wd, mins),
        })

    out.sort(key=lambda x: x["km"])
    seen, unique = set(), []
    for item in out:
        if item["name"] in seen:
            continue
        seen.add(item["name"])
        unique.append(item)

    # 先取最近一批，再按距離排（同分鐘才用資料完整度分先後）
    shortlist = unique[:12]

    def score(n: dict) -> int:
        s = 0
        if n.get("hours"):
            s += 2
        if n.get("cuisine"):
            s += 1
        if any("\u4e00" <= ch <= "\u9fff" for ch in n["name"]):
            s += 1
        return s

    # 距離優先：站在店門口卻看到 8 分鐘外的店，會直接失去信任。
    # 同一分鐘才用資料完整度分先後。
    shortlist.sort(key=lambda n: (n["walk"], -score(n)))
    return shortlist[:limit]
