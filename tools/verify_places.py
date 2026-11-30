"""列出某個位置附近、仍未核實價錢的餐廳，方便逐間查。

用法：
  python tools/verify_places.py --lat 22.1864 --lng 113.5565 --radius 1000
"""

import argparse
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def km(a, b, c, d):
    r = 6371.0
    p1, p2 = math.radians(a), math.radians(c)
    dp = p2 - p1
    dl = math.radians(d - b)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=22.1864)
    ap.add_argument("--lng", type=float, default=113.5565)
    ap.add_argument("--radius", type=int, default=1000)
    args = ap.parse_args()

    places = json.loads((ROOT / "data" / "places_osm.json").read_text(encoding="utf-8"))
    extra = {r["osm"]: r for r in json.loads((ROOT / "data" / "places_extra.json").read_text(encoding="utf-8"))}

    rows = []
    for p in places:
        d = km(args.lat, args.lng, p["lat"], p["lng"]) * 1000
        if d > args.radius:
            continue
        e = extra.get(p.get("osm") or "")
        rows.append((d, p, e))
    rows.sort(key=lambda x: x[0])

    done = [r for r in rows if r[2] and r[2].get("avg")]
    none = [r for r in rows if r[2] and not r[2].get("avg")]
    todo = [r for r in rows if not r[2]]

    print(f"{args.radius} 米內共 {len(rows)} 間：已有人均 {len(done)}、查過但無價 {len(none)}、未查 {len(todo)}")
    print("\n== 已有人均 ==")
    for d, p, e in done:
        print(f"  {d:4.0f}m  {p['name']}  MOP{e.get('avg')}  ★{e.get('rating') or '-'}  [{e.get('price_src')}]")
    print("\n== 查過但無公開人均 ==")
    for d, p, e in none:
        print(f"  {d:4.0f}m  {p['name']}  {e.get('note') or ''}")
    print("\n== 未查（建議逐間搜 OpenRice／TripAdvisor） ==")
    for d, p, e in todo:
        print(f"  {d:4.0f}m  {p['name']}  | {p['cuisine']} | {p['type_zh']} | {p['osm']}")


if __name__ == "__main__":
    main()
