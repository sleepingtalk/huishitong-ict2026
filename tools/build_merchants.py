"""從題目一的 90 間餐廳總庫抽出店名，作為讀券時的商戶名詞典。

只放店名，不含地址、評分等資料；用途是提高「商戶名」的辨識準確度。
"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = pathlib.Path(pathlib.Path("啱券_工作檔案/23_餐廳總庫_全澳90間.md"))
OUT = ROOT / "data" / "merchants.json"

names = []
if SRC.exists():
    for line in SRC.read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            raw = line[4:].strip()
            name = re.sub(r"（[^（）]*）\s*$", "", raw).strip()
            name = re.sub(r"\s*[（(][^（）()]*[）)]\s*", "", name).strip()
            if name and name not in names:
                names.append(name)

extra = [
    "麥當勞", "肯德基", "必勝客", "星巴克", "大家樂", "大快活", "美心",
    "海皇粥店", "翠華餐廳", "太興", "譚仔三哥米線", "一風堂", "壽司郎",
    "海底撈", "九毛九", "太二酸菜魚", "喜茶", "霸王茶姬", "蜜雪冰城",
    "金沙閣", "倫敦人美食園", "威尼斯人美食廣場", "巴黎人美食廣場",
    "新濠影滙", "永利皇宮", "澳門銀河", "星際酒店", "葡京酒店", "十六浦",
]
for n in extra:
    if n not in names:
        names.append(n)

OUT.parent.mkdir(exist_ok=True)
OUT.write_text(json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"{len(names)} 個商戶名 → {OUT}")
