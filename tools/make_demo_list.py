"""產生「示範用建議截券清單」：資料庫裡標了有優惠的店，方便去截真實券。"""

import json
import pathlib
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
shops = json.loads((ROOT / "data" / "shops.json").read_text(encoding="utf-8"))
out = ROOT / "docs" / "示範用_建議截券清單.md"
out.parent.mkdir(exist_ok=True)

def meal_fit(s):
    open_min = s["ranges"][0][0]
    close_min = s["ranges"][-1][1]
    tags = []
    if open_min <= 11 * 60 and close_min >= 14 * 60:
        tags.append("午市")
    if open_min <= 18 * 60 and close_min >= 21 * 60:
        tags.append("晚市")
    if close_min >= 23 * 60 or close_min > 24 * 60:
        tags.append("宵夜")
    if s.get("kids_chair") or "兒童" in (s.get("kids") or ""):
        tags.append("親子")
    if s.get("wheelchair") or "無障礙" in (s.get("access") or ""):
        tags.append("長者")
    return "／".join(tags) or "—"

rows = [s for s in shops if str(s.get("coupon_hint", "")).startswith("有")]

by_region = defaultdict(list)
for s in rows:
    by_region[s["region"]].append(s)

lines = [
    "# 示範用｜建議截券清單",
    "",
    "用途：示範時上傳**真實**優惠券截圖。以下店鋪是資料庫中標示有優惠的（共 "
    f"{len(rows)} 間），選幾間去它們的官方渠道截券即可。",
    "",
    "> 提醒：這裡記錄的優惠內容是競賽資料庫的記錄，實際仍以商戶當日公告為準；",
    "> 示範時請上傳您自己截到的真實券，不要用本清單當成券。",
    "",
]

for region in ("中區", "北區", "南區", "氹仔", "路環"):
    items = sorted(by_region.get(region, []), key=lambda x: x["name"])
    if not items:
        continue
    lines.append(f"## {region}（{len(items)} 間）")
    lines.append("")
    lines.append("| 店名 | 區域 | 人均 | 營業時間 | 資料庫記錄的優惠 | 適合場景 |")
    lines.append("|---|---|---|---|---|---|")
    for s in items:
        hours = f"{s['open']}-{s['close']}"
        if s.get("rest"):
            days = "".join("一二三四五六日"[d] for d in s["rest"])
            hours += f"（週{days}休）"
        hint = s["coupon_hint"].replace("有｜", "").replace("|", "／")[:40]
        lines.append(
            f"| {s['name']} | {s['area']} | MOP {s['avg']} | {hours} | {hint} | {meal_fit(s)} |"
        )
    lines.append("")

lines += [
    "## 建議的示範流程",
    "",
    "1. 先上傳 4–6 張不同店的券（建議包含一間粥麵、一間酒樓、一間葡國菜）。",
    "2. 打開首頁，位置設在該區，問「今晚四個人，有婆婆和一個六歲小朋友，預算四百」。",
    "3. 展示「這區有券的店」與實付／節省／人均。",
    "4. 換一個預設（最省錢 → 最適合長者），示範排序會變。",
    "5. 打卡一間，再問同一句，示範個人化與「新嘗試」的變化。",
    "6. 最後展示「只推薦我券包裡有券的店」開關。",
    "",
]

out.write_text("\n".join(lines), encoding="utf-8")
print("寫入", out, "共", len(rows), "間")
