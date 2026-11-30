"""把 geocode_report.json 已核實的 OSM 座標補回 shops.json（依店名對應）。"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
shops = json.loads((ROOT / "shops.json").read_text(encoding="utf-8"))
report = json.loads((ROOT / "geocode_report.json").read_text(encoding="utf-8"))

by_name = {s["name"]: s for s in shops}
fixed = 0
for r in report:
    if r.get("status") not in ("ok", "REVIEW"):
        continue
    s = by_name.get(r["name"])
    if not s:
        print("找不到店名：", r["name"])
        continue
    s["lat"], s["lng"] = r["new"]
    s["coord_source"] = "OpenStreetMap"
    if r.get("osm_name"):
        s["osm_name"] = r["osm_name"]
    if r.get("osm"):
        s["osm_id"] = r["osm"]
    fixed += 1

(ROOT / "shops.json").write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")
print("補回", fixed, "間；目前 OSM：", sum(1 for s in shops if s["coord_source"] == "OpenStreetMap"))
