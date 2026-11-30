"""地圖對位偏移過大的店，退回估算座標（寧可標「估算」也不要錯位置）。

門檻：與原估算相差超過 0.8 公里就視為對錯，退回該區中心，
並把 OSM 候選寫進 data/geocode_review.json 供人工覆核。
"""

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.import_kb_shops import centre_of  # noqa: E402

SHOPS = ROOT / "data" / "shops.json"
shops = json.loads(SHOPS.read_text(encoding="utf-8"))


def dist(a, b):
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


review = []
for s in shops:
    if s.get("coord_source") != "OpenStreetMap":
        continue
    centre = centre_of(s["area"], s.get("region", ""))
    drift = dist(centre, (s["lat"], s["lng"]))
    if drift <= 0.8:
        continue
    review.append({
        "name": s["name"], "area": s["area"],
        "kept_estimate": centre, "rejected_osm": [s["lat"], s["lng"]],
        "osm_name": s.get("osm_name"), "osm_id": s.get("osm_id"),
        "drift_km": round(drift, 2),
    })
    s["lat"], s["lng"] = centre
    s["coord_source"] = "estimate"
    for k in ("osm_name", "osm_id"):
        s.pop(k, None)

SHOPS.write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")
(ROOT / "data" / "geocode_review.json").write_text(
    json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")

print("退回估算：", len(review))
for r in review:
    print(f"  {r['name']}（{r['area']}）偏移 {r['drift_km']} km ← {r['osm_name']}")
print("OSM 座標：", sum(1 for s in shops if s["coord_source"] == "OpenStreetMap"), "/", len(shops))
