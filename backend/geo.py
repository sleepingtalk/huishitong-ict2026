"""距離與導航：不依賴任何 API key。"""

import json
import math
import pathlib
import urllib.parse
import urllib.request

# 區域中心座標（估算值，WGS84；正式版應用地理編碼逐間校正）
LANDMARKS = {
    "議事亭前地": (22.1936, 113.5394),
    "大三巴": (22.1975, 113.5408),
    "福隆新街": (22.1938, 113.5378),
    "十月初五街": (22.1950, 113.5360),
    "南灣": (22.1900, 113.5400),
    "西灣": (22.1870, 113.5330),
    "媽閣": (22.1863, 113.5310),
    "下環": (22.1880, 113.5350),
    "三盞燈": (22.1995, 113.5430),
    "黑沙環": (22.2065, 113.5470),
    "筷子基": (22.2010, 113.5375),
    "官也街": (22.1536, 113.5583),
    "氹仔": (22.1570, 113.5560),
    "路環": (22.1170, 113.5500),
    "新口岸": (22.1885, 113.5480),
    "新馬路": (22.1936, 113.5394),
    "紅街市": (22.2010, 113.5432),
    "沙梨頭": (22.1988, 113.5330),
    "台山": (22.2085, 113.5455),
    "高士德": (22.2005, 113.5450),
    "皇朝": (22.1880, 113.5530),
    "路氹城": (22.1475, 113.5645),
    "關閘": (22.2145, 113.5475),
    "外港碼頭": (22.1950, 113.5560),
    "澳門機場": (22.1496, 113.5919),
    "澳門旅遊塔": (22.1795, 113.5368),
    "澳門科學館": (22.1864, 113.5565),
    "科學館": (22.1864, 113.5565),
    "文化中心": (22.1878, 113.5555),
    "漁人碼頭": (22.1905, 113.5575),
    "金沙": (22.1889, 113.5543),
    "回力": (22.1915, 113.5567),
}

# 常見說法 → 上表的正式名稱
ALIASES = {
    "氹仔官也街": "官也街",
    "官也街一帶": "官也街",
    "氹仔市區": "氹仔",
    "氹仔舊城區": "氹仔",
    "議事亭": "議事亭前地",
    "板樟堂": "議事亭前地",
    "大堂": "議事亭前地",
    "噴水池": "議事亭前地",
    "新馬路一帶": "新馬路",
    "司打口": "下環",
    "河邊新街": "下環",
    "三盞燈一帶": "三盞燈",
    "義字街": "三盞燈",
    "祐漢": "黑沙環",
    "黑沙環一帶": "黑沙環",
    "青洲": "筷子基",
    "內港": "沙梨頭",
    "倫敦人": "路氹城",
    "威尼斯人": "路氹城",
    "巴黎人": "路氹城",
    "新濠影滙": "路氹城",
    "銀河": "路氹城",
    "澳門銀河": "路氹城",
    "金光大道": "路氹城",
    "旅遊塔": "澳門旅遊塔",
    "機場": "澳門機場",
    "港澳碼頭": "外港碼頭",
    "氹仔碼頭": "氹仔",
    "石排灣": "路環",
    "黑沙": "路環",
    "竹灣": "路環",
}


def resolve_origin(area):
    """把使用者說的區域對到 LANDMARKS；對不上就回 None（不假設起點）。"""
    if not area:
        return None
    a = str(area).strip()
    if not a:
        return None
    if a in LANDMARKS:
        return a
    if a in ALIASES and ALIASES[a] in LANDMARKS:
        return ALIASES[a]

    best = None
    for name in LANDMARKS:
        if name in a or a in name:
            if best is None or len(name) > len(best):
                best = name
    if best:
        return best
    for alias, name in ALIASES.items():
        if alias in a or a in alias:
            if name in LANDMARKS:
                return name
    return None

DETOUR = 1.35      # 街道繞行係數（估算）
SPEED_KMH = 4.5    # 長者同行時的步行速度


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def travel_detail(o_lat, o_lng, d_lat, d_lng):
    """三種方式的分鐘估算（不是實時路況）。"""
    km = haversine_km(o_lat, o_lng, d_lat, d_lng) * DETOUR
    walk = max(1, round(km / SPEED_KMH * 60))
    # 巴士：等車 6 分鐘 + 平均 18 km/h（澳門市區含停站）
    transit = round(6 + km / 18 * 60)
    if km < 1.0:
        transit = max(transit, walk)   # 太短，等車不划算，不要說巴士更快
    else:
        transit = min(transit, walk)   # 巴士應該比步行快
    # 駕車／的士：上落客 4 分鐘 + 平均 25 km/h
    drive = max(3, round(4 + km / 25 * 60))
    return {"km": round(km, 2), "walk": walk, "transit": transit, "drive": drive}


def maps_links(o_lat, o_lng, d_lat, d_lng):
    """四個一鍵導航。輕軌不另做半套，公交交給 Google Maps 的 transit。"""
    base = "https://www.google.com/maps/dir/?api=1"
    end = f"&destination={d_lat},{d_lng}"
    start = f"&origin={o_lat},{o_lng}" if o_lat is not None else ""
    return {
        "walk": base + start + end + "&travelmode=walking",
        "transit": base + start + end + "&travelmode=transit",
        "drive": base + start + end + "&travelmode=driving",
        "taxi": base + start + end + "&travelmode=driving",
    }


def map_embed(o_lat, o_lng, d_lat, d_lng):
    """不用 API key 的 OpenStreetMap 內嵌地圖，標記目的地。"""
    lats = [d_lat] + ([o_lat] if o_lat is not None else [])
    lngs = [d_lng] + ([o_lng] if o_lng is not None else [])
    pad = 0.006 if (max(lats) - min(lats)) < 0.02 else 0.01
    bbox = (f"{min(lngs) - pad:.5f},{min(lats) - pad:.5f},"
            f"{max(lngs) + pad:.5f},{max(lats) + pad:.5f}")
    return ("https://www.openstreetmap.org/export/embed.html"
            f"?bbox={bbox}&layer=mapnik&marker={d_lat},{d_lng}")


def walk_minutes(from_place, to_lat, to_lng, speed=SPEED_KMH):
    lat, lng = LANDMARKS.get(from_place, LANDMARKS["議事亭前地"])
    km = haversine_km(lat, lng, to_lat, to_lng) * DETOUR
    return max(1, round(km / speed * 60))


def travel(from_place, to_lat, to_lng, speed=SPEED_KMH):
    """回傳 (分鐘, 方式)。2.5 公里內視為步行，其餘按巴士估算。"""
    lat, lng = LANDMARKS.get(from_place, LANDMARKS["議事亭前地"])
    km = haversine_km(lat, lng, to_lat, to_lng) * DETOUR
    if km <= 2.5:
        return max(1, round(km / speed * 60)), "步行"
    return max(8, round(km / 0.35) + 5), "車程"


def google_link(lat, lng):
    return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}&travelmode=walking"


def amap_link(lat, lng, name=""):
    # 高德 URI：經度在前
    from urllib.parse import quote
    return f"https://uri.amap.com/marker?position={lng},{lat}&name={quote(name or '目的地')}"


def coord_note():
    return "步行時間為估算值（直線距離 × 1.35 ÷ 4.5km/h），實際路線以地圖 App 為準。"


# ------------------------------------------------------------------ 地址解析

_CACHE_PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "geocache.json"
_cache = None


def _load_cache() -> dict:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _cache = {}
    return _cache


def _save_cache() -> None:
    try:
        _CACHE_PATH.write_text(json.dumps(_cache, ensure_ascii=False, indent=2),
                               encoding="utf-8")
    except Exception:
        pass


def geocode(text: str, network: bool = True):
    """把「我在哪」變成座標。回傳 dict 或 None。

    順序：本地地標詞典 → 快取 → OpenStreetMap Nominatim（免費、不需 key）。
    """
    if not text:
        return None
    text = str(text).strip()
    if not text:
        return None

    name = resolve_origin(text)
    if name:
        lat, lng = LANDMARKS[name]
        return {"label": name, "lat": lat, "lng": lng, "source": "地標詞典"}

    cache = _load_cache()
    if text in cache:
        c = cache[text]
        return {"label": c["label"], "lat": c["lat"], "lng": c["lng"], "source": "快取"}

    if not network:
        return None

    q = text if ("澳門" in text or "Macau" in text.lower()) else text + " 澳門"
    url = ("https://nominatim.openstreetmap.org/search?"
           + urllib.parse.urlencode({
               "q": q, "format": "json", "limit": 1,
               "accept-language": "zh-TW", "addressdetails": "1",
           }))
    req = urllib.request.Request(url, headers={
        "User-Agent": "Huishitong/0.1 (school project; Macau restaurant recommender)",
    })
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None

    if not data:
        return None

    top = data[0]
    try:
        lat, lng = float(top["lat"]), float(top["lon"])
    except (KeyError, TypeError, ValueError):
        return None

    short = (top.get("display_name") or text).split(",")[0].strip() or text
    cache[text] = {"label": short, "lat": lat, "lng": lng}
    _save_cache()
    return {"label": short, "lat": lat, "lng": lng, "source": "OpenStreetMap"}


def reverse_geocode(lat: float, lng: float, network: bool = True):
    """座標 → 附近地名（給「用我的位置」用，讓座標可讀）。"""
    key = f"{lat:.4f},{lng:.4f}"
    cache = _load_cache()
    if key in cache:
        c = cache[key]
        return {"label": c["label"], "lat": lat, "lng": lng, "source": "快取"}

    # 先看是不是在已知地標附近 600 米內，是就直接用地標名
    best, best_km = None, 0.6
    for name, (plat, plng) in LANDMARKS.items():
        km = haversine_km(lat, lng, plat, plng)
        if km < best_km:
            best, best_km = name, km
    if best:
        cache[key] = {"label": f"{best}附近", "lat": lat, "lng": lng}
        _save_cache()
        return {"label": f"{best}附近", "lat": lat, "lng": lng, "source": "地標詞典"}

    if not network:
        return None

    url = ("https://nominatim.openstreetmap.org/reverse?"
           + urllib.parse.urlencode({
               "lat": f"{lat:.6f}", "lon": f"{lng:.6f}", "format": "json",
               "zoom": "18", "accept-language": "zh-TW", "addressdetails": "1",
           }))
    req = urllib.request.Request(url, headers={
        "User-Agent": "Huishitong/0.1 (school project; Macau restaurant recommender)",
    })
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None

    addr = data.get("address") or {}
    short = (addr.get("road") or addr.get("pedestrian") or addr.get("suburb")
             or addr.get("neighbourhood") or addr.get("quarter")
             or (data.get("display_name") or "").split(",")[0])
    short = (short or "").strip()
    if not short:
        return None

    label = short if short.endswith("附近") else short + "附近"
    cache[key] = {"label": label, "lat": lat, "lng": lng}
    _save_cache()
    return {"label": label, "lat": lat, "lng": lng, "source": "OpenStreetMap"}
