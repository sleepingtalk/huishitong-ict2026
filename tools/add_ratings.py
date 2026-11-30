"""把 90 間總庫的 Google 評分補進 data/shops.json（只補有對上的店）。"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
MD = pathlib.Path(pathlib.Path("啱券_工作檔案/23_餐廳總庫_全澳90間.md"))
SHOPS = ROOT / "data" / "shops.json"

text = MD.read_text(encoding="utf-8")
blocks = re.split(r"\n### ", text)[1:]

ratings = {}
for b in blocks:
    head = b.split("\n", 1)[0].strip()
    name = re.sub(r"（[^（）]*）\s*$", "", head).strip()
    m = re.search(r"評分：\s*([0-9.]+)", b)
    if not m:
        continue
    try:
        ratings[name] = float(m.group(1))
    except ValueError:
        pass

shops = json.loads(SHOPS.read_text(encoding="utf-8"))
filled = 0
for s in shops:
    if s.get("rating") is not None:
        continue
    r = ratings.get(s["name"])
    if r is None:
        for name, val in ratings.items():
            if name.startswith(s["name"]) or s["name"].startswith(name):
                r = val
                break
    if r is not None:
        s["rating"] = r
        s["rating_source"] = "Google Maps"
        filled += 1

SHOPS.write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"評分總數 {len(ratings)}，補進 shops.json {filled} 間，共 {len(shops)} 間")
for s in shops[:20]:
    print("  ", s["name"], s.get("rating"), s.get("rating_source", ""))
