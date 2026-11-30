"""從 OpenStreetMap Overpass 抓澳門的餐飲 POI，整理成 data/places_osm.json。

用法：python tools/build_places.py
需要網絡；輸出不含任何個人資料，只有公開地圖資料（ODbL）。
"""

import difflib
import json
import math
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "places_osm.json"
SHOPS = ROOT / "data" / "shops.json"

BBOX = (22.10, 113.52, 22.23, 113.62)
QUERY = f"""
[out:json][timeout:180];
(
  node["amenity"~"^(restaurant|fast_food|cafe|food_court|ice_cream)$"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
  way["amenity"~"^(restaurant|fast_food|cafe|food_court|ice_cream)$"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
  node["shop"="bakery"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
);
out center tags;
"""

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

TYPE_ZH = {
    "restaurant": "餐廳", "cafe": "咖啡店", "fast_food": "快餐", "food_court": "美食廣場",
    "ice_cream": "雪糕", "bakery": "餅店",
}
CUISINE_ZH = {
    "chinese": "中菜", "portuguese": "葡國菜", "japanese": "日本菜", "korean": "韓國菜",
    "thai": "泰國菜", "vietnamese": "越南菜", "indian": "印度菜", "italian": "意大利菜",
    "noodle": "麵食", "pizza": "薄餅", "burger": "漢堡", "local": "本地菜",
    "asian": "亞洲菜", "dessert": "甜品", "seafood": "海鮮", "vegetarian": "素食",
    "dim_sum": "點心", "bbq": "燒烤", "hotpot": "火鍋", "sushi": "壽司",
    "breakfast": "早餐", "tea": "茶飲", "sandwich": "三文治", "cake": "蛋糕",
    "spanish": "西班牙菜", "french": "法國菜", "cafe": "咖啡", "chicken": "雞",
    "cantonese": "粵菜", "macau": "澳門菜", "international": "國際菜",
}

JUNK_RE = re.compile(r"(.{2,6})\1{2,}")


def km(a, b, c, d):
    r = 6371.0
    p1, p2 = math.radians(a), math.radians(c)
    dp = p2 - p1
    dl = math.radians(d - b)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def junk(name: str) -> bool:
    n = (name or "").strip()
    if len(n) < 2 or len(n) > 30:
        return True
    if JUNK_RE.search(n):
        return True
    if re.fullmatch(r"[\d\s\-–—]+", n):
        return True
    if n.endswith(("馬路", "大馬路", "街", "路", "巷", "圓形地", "前地")):
        return True
    return False


def _norm(x) -> str:
    return re.sub(r"[\s·・,，.。()（）'\-]", "", str(x or "")).lower()


def _similar(a, b) -> bool:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    # 「勝利茶餐廳」與「勝利茶餐室」這種差一個字，也算同一間
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def pick_name(tags):
    for k in ("name:zh-Hant", "name:zh", "name:zh-Hans", "name", "name:en"):
        v = (tags.get(k) or "").strip()
        if v:
            return v
    return ""


def main():
    import os
    raw_path = os.environ.get("PLACES_RAW")
    if raw_path and pathlib.Path(raw_path).exists():
        data = json.loads(pathlib.Path(raw_path).read_text(encoding="utf-8"))
        print("讀取本機原始檔：", raw_path)
    else:
        data = fetch()
    build(data)


def fetch():
    data = None
    for url in MIRRORS:
        try:
            body = urllib.parse.urlencode({"data": QUERY}).encode()
            req = urllib.request.Request(
                url, data=body,
                headers={"User-Agent": "Huishitong/0.2 (student project; Macau)"},
            )
            data = json.loads(urllib.request.urlopen(req, timeout=200).read().decode("utf-8"))
            print("下載成功：", url)
            break
        except Exception as e:
            print("失敗", url, type(e).__name__, e)
            time.sleep(3)
    if not data:
        sys.exit("全部鏡像失敗")
    return data


def build(data):
    curated = json.load(open(SHOPS, encoding="utf-8"))
    out, seen = [], set()

    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        name = pick_name(tags)
        if not name or junk(name):
            continue
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lng = el.get("lon") or (el.get("center") or {}).get("lon")
        if lat is None or lng is None:
            continue
        # 已收錄的 90 間店：同一位置而且名字相近才跳過，
        # 不能只用距離（同一座商場可以有幾間不同的店）。
        if any(km(lat, lng, s["lat"], s["lng"]) <= 0.10
               and (_similar(name, s["name"]) or _similar(name, s.get("osm_name")))
               for s in curated):
            continue
        key = (name, round(lat, 3), round(lng, 3))
        if key in seen:
            continue
        # 同名、相距 60 米內視為重複
        if any(name == o["name"] and km(lat, lng, o["lat"], o["lng"]) <= 0.06 for o in out):
            continue
        seen.add(key)

        typ = (tags.get("amenity") or tags.get("shop") or "").lower()
        cuisine_raw = (tags.get("cuisine") or "").split(";")[0].strip().lower()
        cuisine = CUISINE_ZH.get(cuisine_raw, cuisine_raw[:20])
        out.append({
            "name": name,
            "name_en": (tags.get("name:en") or "").strip()[:60],
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "type": typ,
            "type_zh": TYPE_ZH.get(typ, typ),
            "cuisine": cuisine,
            "hours_raw": (tags.get("opening_hours") or "")[:80],
            "phone": (tags.get("phone") or tags.get("contact:phone") or "")[:30],
            "website": (tags.get("website") or tags.get("contact:website") or "")[:120],
            "wheelchair": tags.get("wheelchair"),
            "takeaway": tags.get("takeaway"),
            "outdoor": tags.get("outdoor_seating"),
            "diet_veg": tags.get("diet:vegetarian"),
            "diet_vegan": tags.get("diet:vegan"),
            "halal": tags.get("diet:halal"),
            "addr": " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x)[:60],
            "osm": f"{el.get('type')}/{el.get('id')}",
        })

    out.sort(key=lambda x: x["name"])
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("寫入", OUT, "共", len(out), "間")

    has = {k: sum(1 for x in out if x.get(k)) for k in
           ("cuisine", "hours_raw", "phone", "wheelchair", "takeaway", "halal", "diet_veg")}
    print("有資料的數量：", has)
    for x in out[:5]:
        print("   ", x["name"], "|", x["cuisine"], "|", x["type_zh"])


if __name__ == "__main__":
    main()
