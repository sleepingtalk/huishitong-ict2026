"""用 OpenRice 搜尋頁，為 OSM 餐廳補人均與營業狀態（半自動，結果要人手覆核）。

用法：
  python tools/enrich_openrice.py --lat 22.1936 --lng 113.5394 --radius 600 --limit 10
輸出：
  data/openrice_candidates.json
"""

import argparse
import json
import math
import pathlib
import re
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "openrice_candidates.json"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "zh-TW,zh;q=0.9"}

BLOCK = re.compile(
    r"\n {4}([^\n]{2,40})\n\s*\n\s*([^\n]{0,80})\n\s*\n\s*(營業中|休息中|已結業)\n\s*\|\s*\n\s*"
    r"([^\n|]{1,24})\|([^\n|]{1,40})\|(\$[^\n]{1,20})"
)


def km(a, b, c, d):
    r = 6371.0
    p1, p2 = math.radians(a), math.radians(c)
    dp = p2 - p1
    dl = math.radians(d - b)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def norm(x):
    return re.sub(r"[\s·・,，.。()（）'\-]", "", str(x or "")).lower()


def band_to_range(band):
    b = band.replace("$", "").replace(",", "")
    if b in ("50以下", "50 以下"):
        return 0, 50
    m = re.match(r"(\d+)-(\d+)", b)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r"(\d+)以上", b)
    if m:
        return int(m.group(1)), int(m.group(1)) + 300
    return None, None


def fetch(name):
    url = "https://www.openrice.com/zh/macau/restaurants?whatwhere=" + urllib.parse.quote(name)
    req = urllib.request.Request(url, headers=UA)
    html = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
    hits = []
    for m in BLOCK.finditer(html):
        nm, addr, status, district, cuisine, band = (x.strip() for x in m.groups())
        hits.append({
            "found": nm, "address": addr, "status": status,
            "district": district, "cuisine": cuisine, "band": band,
            "source": url,
        })
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=22.1936)
    ap.add_argument("--lng", type=float, default=113.5394)
    ap.add_argument("--radius", type=int, default=600)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    places = json.loads((ROOT / "data" / "places_osm.json").read_text(encoding="utf-8"))
    extras = {r["osm"] for r in json.loads((ROOT / "data" / "places_extra.json").read_text(encoding="utf-8"))}

    todo = []
    for p in places:
        d = km(args.lat, args.lng, p["lat"], p["lng"]) * 1000
        if d <= args.radius and p.get("osm") not in extras:
            todo.append((d, p))
    todo.sort(key=lambda x: x[0])

    results = []
    for d, p in todo[: args.limit]:
        name = p["name"]
        try:
            hits = fetch(name)
        except Exception as e:
            print("失敗", name, type(e).__name__, str(e)[:60])
            time.sleep(3)
            continue
        best = None
        for h in hits:
            if norm(h["found"]) == norm(name) or norm(name) in norm(h["found"]):
                best = h
                break
        if not best and hits:
            best = hits[0]
        if best:
            lo, hi = band_to_range(best["band"])
            results.append({
                "osm": p["osm"], "name": name, "distance": round(d),
                "found": best["found"], "status": best["status"],
                "band": best["band"], "avg_min": lo, "avg_max": hi,
                "avg": round((lo + hi) / 2) if lo is not None else None,
                "district": best["district"], "cuisine": best["cuisine"],
                "source": best["source"],
            })
            print(f"{d:4.0f}m {name} -> {best['found']} | {best['status']} | {best['band']}")
        else:
            print(f"{d:4.0f}m {name} -> 查無")
            results.append({"osm": p["osm"], "name": name, "distance": round(d),
                            "found": None, "status": None, "band": None,
                            "avg": None, "source": None})
        time.sleep(1.2)

    out = pathlib.Path(args.out)
    old = []
    if out.exists():
        old = json.loads(out.read_text(encoding="utf-8"))
    merged = {r["osm"]: r for r in old}
    for r in results:
        merged[r["osm"]] = r
    out.write_text(json.dumps(list(merged.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print("寫入", out, len(merged))


if __name__ == "__main__":
    main()
