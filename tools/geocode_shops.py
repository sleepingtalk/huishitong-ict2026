"""用 OpenStreetMap 幫每間餐廳找回真實座標。

做法：
1. 逐間查 Nominatim（免費、不需 key），每次相隔 1.1 秒，符合使用政策。
2. 只接受落在澳門範圍、而且名字對得上的結果。
3. 與原本的估算座標比較，差距太大就標記出來讓人工覆核。
4. 結果寫回 data/shops.json，並產生 data/geocode_report.json。

用法：
    python tools/geocode_shops.py            # 只補沒有 OSM 座標的店
    python tools/geocode_shops.py --force    # 全部重查
"""

import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOPS = ROOT / "data" / "shops.json"
REPORT = ROOT / "data" / "geocode_report.json"
CACHE = ROOT / "data" / "geocache_shops.json"

UA = {"User-Agent": "Huishitong/0.1 (school project; Macau restaurant recommender)"}

# 澳門大致範圍
LAT_MIN, LAT_MAX = 22.05, 22.23
LNG_MIN, LNG_MAX = 113.50, 113.62

FOOD_CLASSES = {"restaurant", "cafe", "fast_food", "bar", "pub", "food_court",
                "bakery", "ice_cream", "beverages"}

SUFFIX = ("餐廳", "餐室", "飯店", "酒樓", "茶樓", "餅店", "餅家", "咖啡", "美食",
          "粥麵", "麵家", "小食", "茶餐廳")


def norm(s: str) -> str:
    s = re.sub(r"[（(][^（）()]*[）)]", "", s)
    s = re.sub(r"[\s·・,，.、]", "", s)
    return s.strip()


def similar(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def in_macau(lat: float, lng: float) -> bool:
    return LAT_MIN <= lat <= LAT_MAX and LNG_MIN <= lng <= LNG_MAX


def haversine_km(lat1, lng1, lat2, lng2) -> float:
    import math

    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cache(c: dict) -> None:
    CACHE.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")


def search(q: str) -> list:
    url = ("https://nominatim.openstreetmap.org/search?"
           + urllib.parse.urlencode({
               "q": q, "format": "jsonv2", "limit": "5",
               "accept-language": "zh-TW", "addressdetails": "1",
           }))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def pick(shop: dict, results: list):
    """回傳 (best, score) 或 (None, 0)。"""
    name = shop["name"]
    est = (shop["lat"], shop["lng"])
    best, best_score = None, 0.0

    for item in results:
        try:
            lat, lng = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not in_macau(lat, lng):
            continue

        display = item.get("display_name", "")
        cat = item.get("category") or item.get("class") or ""
        typ = item.get("type", "")

        name_score = similar(name, display.split(",")[0])
        if name_score < 0.45:
            continue

        # 名字有對上，再看距離與類別
        km = haversine_km(est[0], est[1], lat, lng)
        score = name_score
        if cat in FOOD_CLASSES or typ in FOOD_CLASSES:
            score += 0.15
        if km < 0.3:
            score += 0.15
        elif km < 1.0:
            score += 0.05
        elif km > 3.0:
            score -= 0.2

        if score > best_score:
            best, best_score = item, score

    return best, best_score


def build_queries(shop: dict) -> list[str]:
    """同一個名字可能有多種寫法，OSM 未必用我們那一種。"""
    raw = shop["name"]
    name = norm(raw)
    base = norm(re.sub(r"（[^（）]*）", "", raw))
    area = shop.get("area", "")
    cores = [base, name]
    for cut in ("店", "餐廳", "咖啡", "酒樓", "小食館", "麵家", "粥麵"):
        if name.endswith(cut) and len(name) > len(cut) + 1:
            cores.append(name[: -len(cut)])
    seen, out = set(), []
    for core in cores:
        if not core:
            continue
        for q in (f"{core} 澳門", f"{core} 澳門 {area}"):
            q = q.strip()
            if q not in seen:
                seen.add(q)
                out.append(q)
    return out


def main():
    force = "--force" in sys.argv
    shops = json.loads(SHOPS.read_text(encoding="utf-8"))
    cache = load_cache()
    try:
        report = json.loads(REPORT.read_text(encoding="utf-8"))
    except Exception:
        report = []
    by_name = {r["name"]: r for r in report}

    def record(entry: dict) -> None:
        by_name[entry["name"]] = entry

    for i, shop in enumerate(shops, 1):
        name = shop["name"]
        already = shop.get("coord_source") == "OpenStreetMap"
        if already and not force:
            print(f"[{i}/{len(shops)}] {name} 已是 OSM 座標，跳過")
            continue

        q = f"{norm(name)} 澳門"
        key = f"shop:{name}"
        item = None
        score = 0.0

        if key in cache and not force:
            item, score = cache[key]["item"], cache[key]["score"]
        else:
            try:
                for query in build_queries(shop):
                    results = search(query)
                    cand, cand_score = pick(shop, results)
                    if cand and cand_score >= 0.6:
                        item, score = cand, cand_score
                        break
                    if cand and cand_score > score:
                        item, score = cand, cand_score
                    time.sleep(1.1)
            except Exception as e:
                print(f"[{i}/{len(shops)}] {name} 查詢失敗：{e}")
                record({"name": name, "status": "error", "detail": str(e)})
                time.sleep(1.1)
                continue
            cache[key] = {"item": item, "score": score}
            save_cache(cache)

        if not item or score < 0.5:
            print(f"[{i}/{len(shops)}] {name} → 找不到可靠結果（分數 {score:.2f}），保留原座標")
            record({"name": name, "status": "not_found", "score": round(score, 2)})
            continue

        lat, lng = float(item["lat"]), float(item["lon"])
        old = (shop["lat"], shop["lng"])
        drift_km = haversine_km(old[0], old[1], lat, lng)

        shop["lat"] = round(lat, 6)
        shop["lng"] = round(lng, 6)
        shop["coord_source"] = "OpenStreetMap"
        shop["osm_id"] = f"{item.get('osm_type', '')}/{item.get('osm_id', '')}"
        shop["osm_name"] = (item.get("display_name") or "").split(",")[0]

        flag = "REVIEW" if drift_km > 0.8 else "ok"
        record({
            "name": name,
            "status": flag,
            "score": round(score, 2),
            "old": [round(old[0], 6), round(old[1], 6)],
            "new": [shop["lat"], shop["lng"]],
            "drift_km": round(drift_km, 3),
            "osm_name": shop["osm_name"],
            "osm": shop["osm_id"],
        })
        print(f"[{i}/{len(shops)}] {name} → {shop['osm_name']} "
              f"({shop['lat']}, {shop['lng']}) 偏移 {drift_km:.2f} km [{flag}]")

    SHOPS.write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")
    report = sorted(by_name.values(), key=lambda r: r["name"])
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    by_source = {}
    for s in shops:
        by_source[s.get("coord_source", "estimate")] = by_source.get(s.get("coord_source", "estimate"), 0) + 1
    print("\n座標來源統計：", by_source)
    review = [r for r in report if r["status"] == "REVIEW"]
    if review:
        print("需要人工覆核（偏移 > 0.8km）：")
        for r in review:
            print("  ", r["name"], r["osm_name"], f"{r['drift_km']} km")


if __name__ == "__main__":
    main()
