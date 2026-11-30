"""把題目一的 90 間餐廳總庫（Markdown）轉成網站用的 data/shops.json。

區塊格式固定為「### 店名（區・地標）」＋「欄位：值」，
所以用規則解析即可，不需要模型。

保留既有 shops.json 已核實的座標與評分（同名者），新加入的店先留估算座標，
之後可再跑 tools/geocode_shops.py 補真實位置。
"""

import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.geo import LANDMARKS, resolve_origin  # noqa: E402

SRC = pathlib.Path(pathlib.Path("啱券_工作檔案/23_餐廳總庫_全澳90間.md"))
OUT = ROOT / "data" / "shops.json"
BACKUP = ROOT / "data" / "shops.before_kb.json"

WEEK = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}

# 各區中心（估算，只作未有真實座標時的起點）
AREA_CENTRE = {
    "議事亭前地": (22.1936, 113.5394), "南灣": (22.1900, 113.5400),
    "福隆新街": (22.1938, 113.5378), "十月初五街": (22.1950, 113.5360),
    "大堂巷": (22.1946, 113.5405), "水坑尾": (22.1940, 113.5430),
    "板樟堂前地": (22.1953, 113.5398), "板樟堂巷": (22.1950, 113.5402),
    "營地大街": (22.1935, 113.5375), "新馬路": (22.1936, 113.5394),
    "清平巷": (22.1928, 113.5385), "瘋堂斜巷": (22.1975, 113.5415),
    "三盞燈": (22.1995, 113.5430), "沙梨頭": (22.1988, 113.5330),
    "新橋": (22.1990, 113.5380), "觀音堂": (22.2005, 113.5405),
    "黑沙環": (22.2065, 113.5470), "台山": (22.2085, 113.5455),
    "祐漢": (22.2095, 113.5495), "高士德": (22.2005, 113.5450),
    "筷子基": (22.2010, 113.5375), "媽閣": (22.1863, 113.5310),
    "下環": (22.1880, 113.5350), "西灣": (22.1870, 113.5330),
    "新口岸": (22.1885, 113.5480), "皇朝": (22.1880, 113.5530),
    "官也街": (22.1536, 113.5583), "地堡街": (22.1542, 113.5565),
    "木鐸街": (22.1540, 113.5575), "柯打蘇沙街": (22.1545, 113.5588),
    "飛能便度街": (22.1560, 113.5560), "告利雅施利華街": (22.1575, 113.5585),
    "施督憲正街": (22.1552, 113.5568), "消防局前地": (22.1539, 113.5590),
    "氹仔": (22.1570, 113.5560), "路環": (22.1170, 113.5500),
    "戴紳禮街": (22.1178, 113.5513), "計單奴街": (22.1168, 113.5510),
    "黑沙海灘": (22.1170, 113.5680), "打纜街": (22.1175, 113.5505),
    "船人街": (22.1172, 113.5498), "水鴨街": (22.1180, 113.5520),
    "竹灣": (22.1215, 113.5610), "斜巷": (22.1172, 113.5508),
}


REGION_CENTRE = {
    "中區": (22.1936, 113.5394),
    "北區": (22.2030, 113.5450),
    "南區": (22.1880, 113.5420),
    "氹仔": (22.1550, 113.5570),
    "路環": (22.1170, 113.5510),
}


def centre_of(area: str, region: str = ""):
    """區中心：本檔表 → 地標表 → 大區中心 → 澳門中心。"""
    if area in AREA_CENTRE:
        return AREA_CENTRE[area]
    if area in LANDMARKS:
        return LANDMARKS[area]
    name = resolve_origin(area)
    if name and name in LANDMARKS:
        return LANDMARKS[name]
    if region in REGION_CENTRE:
        return REGION_CENTRE[region]
    return (22.19, 113.54)


def parse_time(text: str):
    """抽出所有 HH:MM-HH:MM，回傳 [[start_min, end_min], ...]（跨午夜 end > 1440）。"""
    pairs = []
    for m in re.finditer(r"(\d{1,2}):(\d{2})\s*[-–~至]\s*(\d{1,2}):(\d{2})", text):
        a = int(m.group(1)) * 60 + int(m.group(2))
        b = int(m.group(3)) * 60 + int(m.group(4))
        if b <= a:
            b += 24 * 60
        pairs.append([a, b])
    if not pairs and "24 小時" in text:
        pairs.append([0, 24 * 60])
    return pairs


def mm(minutes: int) -> str:
    minutes %= 24 * 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_rest(text: str):
    if not text:
        return []
    days = []
    for m in re.finditer(r"(?:週|星期)([一二三四五六日天])", text):
        d = WEEK[m.group(1)]
        if d not in days:
            days.append(d)
    return sorted(days)


def parse_avg(text: str):
    nums = [int(x) for x in re.findall(r"\d+", text)]
    if not nums:
        return 100, 100
    if len(nums) == 1:
        return nums[0], nums[0]
    return min(nums[0], nums[1]), max(nums[0], nums[1])


def guess_flags(block: dict):
    access = block.get("無障礙", "")
    kids = block.get("小孩", "")
    facility = block.get("設施", "")

    stairs_only = ("只有樓梯" in access or "只有樓梯" in facility) and "電梯" not in access
    wheelchair = None
    if any(k in access for k in ("輪椅不宜", "不建議輪椅", "無法使用輪椅", "輪椅不可")):
        wheelchair = False
    elif any(k in access for k in ("輪椅可", "無障礙入口", "輪椅通道", "設有斜道", "平路")):
        wheelchair = True

    kids_chair = None
    if "有兒童椅" in kids or "提供兒童椅" in kids:
        kids_chair = True
    elif "不設兒童椅" in kids or "沒有兒童椅" in kids:
        kids_chair = False

    note_bits = []
    for part in (facility, block.get("備註", "")):
        for seg in str(part).split("；"):
            seg = seg.strip()
            if seg and seg not in note_bits:
                note_bits.append(seg)
    return stairs_only, wheelchair, kids_chair, "；".join(note_bits)[:200]


def guess_taste(cuisine: str, block: dict) -> str:
    text = cuisine + block.get("長者", "") + block.get("備註", "")
    if any(k in text for k in ("清淡", "粥", "湯麵", "軟")):
        return "清淡"
    if any(k in text for k in ("辣", "咖喱", "咖喱")):
        return "濃味"
    return ""


def main():
    if OUT.exists() and not BACKUP.exists():
        shutil.copy(OUT, BACKUP)
    old = {s["name"]: s for s in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}

    text = SRC.read_text(encoding="utf-8")
    chunks = re.split(r"\n### ", text)[1:]

    shops = []
    for chunk in chunks:
        lines = chunk.splitlines()
        head = lines[0].strip()
        m = re.match(r"^(.*?)（([^（）]*)・([^（）]*)）\s*$", head)
        if not m:
            continue
        name, region, area = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()

        # 店名後面常附英文名，例如「安東尼奧餐廳（António）」；
        # 中文的分店名（大堂巷、官也街店）要保留，否則會撞名。
        while True:
            pm = re.search(r"（([^（）]*)）\s*$", name)
            if not pm:
                break
            inner = pm.group(1)
            if any("\u4e00" <= ch <= "\u9fff" for ch in inner):
                break
            name = name[: pm.start()].strip()

        block = {}
        for line in lines[1:]:
            if line.strip() == "---":
                break
            fm = re.match(r"^([^：]{1,6})：(.+)$", line.strip())
            if fm:
                block[fm.group(1)] = fm.group(2).strip()

        if not block.get("人均消費"):
            continue

        avg_min, avg_max = parse_avg(block.get("人均消費", "100"))
        ranges = parse_time(block.get("營業時間", ""))
        if not ranges:
            ranges = [[11 * 60, 22 * 60]]
        stairs_only, wheelchair, kids_chair, note = guess_flags(block)

        prev = old.get(name, {})
        if prev.get("coord_source") == "OpenStreetMap" and prev.get("lat") is not None:
            lat, lng = prev["lat"], prev["lng"]
            coord_source = "OpenStreetMap"
        else:
            lat, lng = centre_of(area, region)
            coord_source = "estimate"

        rating = None
        rm = re.search(r"([0-9.]+)", block.get("評分", ""))
        if rm:
            try:
                rating = float(rm.group(1))
            except ValueError:
                rating = None

        rest_days = parse_rest(block.get("休息日", ""))
        for extra_field in ("設施", "備註", "資料來源"):
            for d in parse_rest(block.get(extra_field, "")):
                if d not in rest_days:
                    rest_days.append(d)
        rest_days.sort()

        shops.append({
            "id": f"R{len(shops) + 1:03d}",
            "name": name,
            "region": region,
            "area": area,
            "address": block.get("地址", ""),
            "avg": round((avg_min + avg_max) / 2),
            "avg_min": avg_min,
            "avg_max": avg_max,
            "open": mm(ranges[0][0]),
            "close": mm(ranges[-1][1]),
            "ranges": ranges,
            "rest": rest_days,
            "stairs_only": stairs_only,
            "wheelchair": wheelchair,
            "kids_chair": kids_chair,
            "taste": guess_taste(block.get("菜系", ""), block),
            "cuisine": block.get("菜系", "")[:60],
            "why": (block.get("菜系", "") or "")[:60],
            "access": block.get("無障礙", "")[:120],
            "elder": block.get("長者", "")[:120],
            "kids": block.get("小孩", "")[:120],
            "coupon_hint": block.get("優惠券", "")[:80],
            "note": note,
            "rating": rating,
            "rating_source": "Google Maps",
            "verified": block.get("最後核實", "")[:40],
            "lat": lat,
            "lng": lng,
            "coord_source": coord_source,
            **({"osm_name": prev["osm_name"]} if prev.get("osm_name") else {}),
            **({"osm_id": prev["osm_id"]} if prev.get("osm_id") else {}),
        })

    OUT.write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"匯入 {len(shops)} 間")
    from collections import Counter
    print("分區：", dict(Counter(s["region"] for s in shops)))
    print("已有真實座標：", sum(1 for s in shops if s["coord_source"] == "OpenStreetMap"))
    no_rating = [s["name"] for s in shops if s["rating"] is None]
    print("沒有評分：", no_rating[:10], "共", len(no_rating))
    bad_hours = [s["name"] for s in shops if not s["ranges"]]
    print("營業時間解析失敗：", bad_hours)

    for s in shops[:3]:
        print(f"  {s['name']} | {s['area']} | 人均 {s['avg']} | {s['open']}-{s['close']} "
              f"| 休 {s['rest']} | 評分 {s['rating']} | 樓梯 {s['stairs_only']}")


if __name__ == "__main__":
    main()
