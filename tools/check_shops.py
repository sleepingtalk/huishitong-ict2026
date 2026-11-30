"""匯入後檢查：資料完整性與合理性。"""

import json
import pathlib
from collections import Counter

path = pathlib.Path(__file__).resolve().parent.parent / "data" / "shops.json"
shops = json.load(open(path, encoding="utf-8"))

print("總數:", len(shops))
print("分區:", dict(Counter(s["region"] for s in shops)))
print("區域數:", len({s["area"] for s in shops}))

osm = [s for s in shops if s["coord_source"] == "OpenStreetMap"]
est = [s for s in shops if s["coord_source"] != "OpenStreetMap"]
print(f"座標：OSM {len(osm)}、估算 {len(est)}")

no_rating = [s["name"] for s in shops if not s.get("rating")]
print("沒有評分:", no_rating)

bad_range = [s["name"] for s in shops if not s.get("ranges")]
print("沒有營業時段:", bad_range)

no_avg = [s["name"] for s in shops if not s.get("avg")]
print("沒有人均:", no_avg)

# 同一區同一個估算座標會導致距離完全一樣，先看看有多少
coord_count = Counter((round(s["lat"], 4), round(s["lng"], 4)) for s in est)
dup = [(c, n) for c, n in coord_count.items() if n > 3]
print("估算座標重疊超過 3 間的點:", len(dup))

print("\n抽樣：")
for s in shops[::15]:
    print(f"  {s['name']:16} {s['area']:8} 人均{s['avg']:>4} "
          f"{s['open']}-{s['close']} 休{s['rest']} 評{s['rating']} "
          f"{s['coord_source'][:4]}")

print("\n未對上地圖的店（保留估算座標）：")
print("、".join(s["name"] for s in est[:40]))
