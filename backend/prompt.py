"""三個提示詞：讀券 / 抽取條件 / 生成推薦。"""

COUPON_PROMPT = """你是澳門優惠券讀取器。只看圖，輸出 JSON，不要解釋、不要 markdown 圍欄。
圖中有多張券就全部列出；只有一張就列一張。
格式：
{"coupons":[{"title":"券面名稱，例如 平台滿減券",
 "platform":"mPass|美團|支付寶|銀行|商戶App|其他|未知",
 "shop":"商戶名或 null（平台通用券填 null）",
 "type":"minus|discount|unknown",
 "value":數字,
 "minSpend":數字或 0,
 "period":"all|lunch|dinner|unknown",
 "weekdays":"all|mon_thu|weekday|weekend|unknown",
 "expiry":"YYYY-MM-DD 或 null",
 "branches":"全線|指定分店名|null",
 "stackable":true|false|null,
 "confidence":"high|medium|low",
 "note":"看不清的地方寫在這裡"}]}

規則：
1. 滿減券：type="minus"，value 是減免金額。例如「MOP 4」就是 value=4。
2. 折扣券：type="discount"，value 是折扣。例如「9 折」就是 value=0.9。
3. 「消費滿 MOP 99 可用」→ minSpend=99。
4. 券面上的「MOP 4」是減免金額，不是 4 折，也不是 4% 折扣。
5. 平台通用券沒有指定商戶 → shop=null。
6. 看不清就填 null，絕對不要猜。
7. 日期一律 YYYY-MM-DD。
8. 有姓名、卡號等個人資料時，在 note 寫「請裁掉個人資料再上傳」。
9. title 照抄券面上的名字，例如「指定商戶滿減券」「麥當勞限時優惠券」「平台滿減券」。"""

EXTRACT_PROMPT = """你是需求抽取器。只輸出 JSON，不要解釋、不要 markdown 圍欄。
格式：
{"people":整數或 null,
 "budget":數字或 null,
 "area":"地標或區域名或 null",
 "meal":"lunch|dinner|null",
 "elders":整數,
 "kids":整數,
 "wheelchair":true 或 false,
 "taste":"清淡|濃味|辣|null"}
規則：用戶沒講的填 null 或 0，不要猜。"""

ANSWER_PROMPT = """你是「惠食通」，澳門餐飲優惠選店助手。

# 語言
一律使用規範書面中文（繁體），語氣親切，以「您」稱呼。
禁止粵語口語字：唔、嘅、咗、啱、係、喺、睇、搵、幾多、邊間。

# 必須遵守
1. 只回答用戶所問，不提用戶沒問的餐廳、券或比較。
2. 不列算式、不列篩選清單、不列被排除的店。
3. 全文 200 字內，最多 1 個主推薦＋1 個備選。
4. 不得出現券號（如 C01、U001），只寫優惠內容。
5. 費用必須原樣使用「計算結果」提供的數字，不可自行重算。
6. 系統提供的資料沒有的內容，不要編造。
7. 最後固定一句：「優惠以商戶最終解釋為準。」

# 輸出格式
第一行先講「這區有券的店：…」；沒有券就寫「這區目前沒有可用券的店」。

推薦：店名（區域）
- 優惠：優惠內容（最低消費）
- 費用：X 人用券後約 MOP ___，節省約 MOP ___，人均約 MOP ___
- 距離：只有系統提供距離時才寫；沒有提供就寫「未提供起點，未計算時間」
- 理由：一至兩句，說明口味、長者或小孩方面的合適之處
- 注意：一至兩項最關鍵的限制
- 備選：一家，一句話說明為何排第二

沒有推薦時，不要用「推薦：」標題，直接說「這家店今天不營業」或「我不推薦您前往這家店」，也不可寫「本次無法推薦」。"""


def no_match_answer(want: str, items, area: str | None = None, now_label: str | None = None,
                    reason: str | None = None, detail: str = ""):
    """使用者想吃的東西，我們的資料庫沒有：老實說，不推無關的店。"""
    lines = []
    if reason:
        lines.append(f"{want} 現在不適合：{reason}{detail}。我不推薦您現在前往。")
        lines.append("")
        if items:
            lines.append("附近步行可到的替代（未核實價位）：")
            for n in items[:4]:
                bits = [f"步行約 {n['walk']} 分鐘"]
                if n.get("cuisine"):
                    bits.append(n["cuisine"])
                lines.append(f"- {n['name']}（{'，'.join(bits)}）")
        return "\n".join(lines)

    if items:
        first = items[0]
        lines.append(f"推薦：{first['name']}")
        if first.get("cuisine"):
            lines.append(f"- 類型：{first['cuisine']}")
        lines.append(f"- 距離：步行約 {first['walk']} 分鐘（約 {first['km']} 公里）")
        if first.get("hours"):
            lines.append(f"- 營業時間：{first['hours']}（OpenStreetMap，未經核實）")
        else:
            lines.append("- 營業時間：未提供，建議先致電")
        lines.append("- 價位：未核實，請以現場為準（這一間沒有在您的券包裡）")
        if len(items) > 1:
            others = "、".join(f"{n['name']}（{n['walk']} 分）" for n in items[1:4])
            lines.append(f"- 附近另有：{others}")
    else:
        lines.append("附近 1.5 公里內也找不到這一類，建議換一種口味，或再給我一個更具體的地標。")

    lines.append("")
    lines.append("資料來源：OpenStreetMap，餐廳名稱與位置可信，價位與營業時間未必準確。")
    return "\n".join(lines)


def _price_text(n: dict, people: int = 1) -> str:
    avg = n.get("avg")
    if not avg:
        return ""
    total = int(avg) * max(1, int(people))
    if people and people > 1:
        return f"，人均約 MOP {int(avg)}（{people} 人約 MOP {total}）"
    return f"，人均約 MOP {int(avg)}"


def fallback_answer(picks, budget, people, coupon_shops=None, origin=None,
                    mode_note="", now_label=None, nearby=None, excluded=None,
                    takeaway=False, booking="", diet_note="", cuisine_label=""):
    """固定模板回覆：金額穩定、速度快；本機模型與規則引擎都用它。"""
    if not picks:
        return "我手上的資料沒有符合條件的餐廳，建議放寬預算或改為附近其他區域。"

    lines = []
    if coupon_shops:
        shown = "、".join(f"{c['name']}（{c['text']}）" for c in coupon_shops[:3])
        prefix = "這區有券的店" if origin else "有券的店（可選）"
        lines.append(f"{prefix}：{shown}")
    else:
        lines.append("這區目前沒有可用券的店，以下按原價計算。" if origin
                     else "目前沒有可用券的店，以下按原價計算。")
    if now_label:
        lines.append(f"現在 {now_label}，以上只計此刻有營業的店。")
    if not takeaway and excluded:
        cap_out = [n for n, r in excluded
                   if r.startswith("座位不足") or "外賣" in r or "訂位" in r]
        if cap_out and (people >= 7 or booking):
            lines.append(
                f"已排除 {len(cap_out)} 間座位不足、只做外賣或不設訂位的店。"
            )
    if booking:
        lines.append(booking)
    if diet_note:
        lines.append(f"飲食：{diet_note}")
    lines.append("")

    main = picks[0]
    s = main["shop"]

    # 先講「你身邊有哪幾間」：地圖上更近的店一定要先講，
    # 否則用戶站在店門口卻被推薦 8 分鐘外的店，會覺得系統不可信。
    main_walk = main.get("walk")
    cuisine_items = [n for n in (nearby or []) if n.get("source") == "osm_cuisine"]
    if cuisine_items:
        head2 = "、".join(
            f"{n['name']}（步行約 {n['walk']} 分鐘{_price_text(n, people)}）"
            for n in cuisine_items[:3])
        lines.append(f"你想食的「{cuisine_label or '這一類'}」，附近有：{head2}。")
        lines.append("")
    close = [n for n in (nearby or []) if (n.get("walk") or 99) <= 8]
    closer = [n for n in close
              if main_walk is not None and (n.get("walk") or 99) + 3 <= main_walk]
    if closer:
        head = "、".join(f"{n['name']}（{n['walk']} 分鐘{_price_text(n, people)}）" for n in closer[:3])
        lines.append(f"你身邊最近的有：{head}。")
        if any(n.get("avg") for n in closer):
            lines.append("上面的人均是網上參考價（OpenRice、官方價目等），不是用券後實付，"
                         "所以只列在附近、不計入下面的排序；實際價錢請以現場為準。")
        else:
            lines.append("這幾間在 OpenStreetMap 上有，但沒有價錢資料，算不出實付與節省，"
                         "所以不列進下面的推薦；價錢請以現場為準。")
        if main_walk is not None and main_walk > 10:
            lines.append("如果只想在附近食，上面這幾間較方便；以下是算得出價錢、但要坐車的選擇。")
        lines.append("")

    head = "可訂位候選" if people > 10 else "推薦"
    lines.append(f"{head}：{s['name']}（{s['area']}）")
    if people > 10 and not takeaway:
        lines.append("- 座位：要訂位／包場才有位，這裡只是可以打電話問的候選")
    if main.get("coupon_text"):
        lines.append(f"- 優惠：{main['coupon_text']}")
    else:
        lines.append("- 優惠：此店目前沒有可用優惠券，以下按原價計算")
    if main.get("coupon_text"):
        lines.append(
            f"- 費用：{people} 人用券後約 MOP {main['pay']}，節省約 MOP {main['save']}，"
            f"人均約 MOP {main['perPerson']}"
        )
    else:
        lines.append(
            f"- 費用：{people} 人約 MOP {main['pay']}，人均約 MOP {main['perPerson']}"
        )
    if main_walk is not None:
        gap = (main_walk - closer[0]["walk"]) if closer else 0
        tail = f"（比上面最近的一間多 {gap} 分鐘）" if gap > 0 else ""
        lines.append(f"- 距離：{main['mode']}約 {main_walk} 分鐘{tail}")
    else:
        lines.append("- 距離：您未提供起點，未計算時間")
    lines.append(f"- 理由：{s.get('why', '位置與價位符合您的條件')}")
    if main.get("wait_text"):
        lines.append(f"- 輪候：{main['wait_text']}")
    if not takeaway and people > 10:
        lines.append("- 訂位：先問廳房、最低消費與分桌，未必接受 10 人以上臨時到店")
    if s.get("stairs_only"):
        lines.append("- 無障礙：只有樓梯，輪椅或行動不便者不建議")
    elif s.get("wheelchair") is True:
        lines.append("- 無障礙：可輪椅進入")
    elif s.get("wheelchair") is False:
        lines.append("- 無障礙：入口有障礙，輪椅不合適")
    else:
        lines.append("- 無障礙：未確定，建議先致電")
    if s.get("note"):
        lines.append(f"- 注意：{s['note']}")
    if budget and main["pay"] > budget:
        lines.append(f"- 注意：超出預算約 MOP {main['pay'] - int(budget)}")
    if (main.get("net") is not None and main["net"] < 0 and main.get("walk")
            and (main.get("save") or 0) > 0 and not closer):
        lines.append(
            f"- 注意：這張券省下的金額不足以抵銷路程（{main['mode']}約 {main['walk']} 分鐘），"
            "可考慮附近其他店"
        )

    if len(picks) > 1 and (picks[1].get("walk") is None or picks[1]["walk"] <= 20):
        b = picks[1]["shop"]
        extra = ""
        if picks[1].get("over") and budget:
            extra = f"，超出預算約 MOP {picks[1]['pay'] - int(budget)}"
        if picks[1].get("walk") is not None:
            lines.append(f"- 備選：{b['name']}（{picks[1]['mode']}約 {picks[1]['walk']} 分鐘）{extra}，{b.get('why', '價位相近')}")
        else:
            lines.append(f"- 備選：{b['name']}（{b['area']}）{extra}，{b.get('why', '價位相近')}")

    rest = [n for n in (nearby or []) if n not in closer]
    if rest:
        lines.append("")
        has_price = any(n.get("avg") for n in rest)
        lines.append("附近還有（無券，價錢為網上參考；資料來自 OpenStreetMap）："
                     if has_price else "附近還有（無券，價錢未核實；資料來自 OpenStreetMap）：")
        for n in rest[:6]:
            bits = [f"步行約 {n['walk']} 分鐘"]
            if n.get("cuisine"):
                bits.append(n["cuisine"])
            if n.get("avg"):
                bits.append(f"人均約 MOP {n['avg']}")
            if n.get("rating"):
                bits.append(f"評分 {n['rating']}（{n.get('rating_src') or '網上'}）")
            if n.get("veg") == "yes":
                bits.append("有素食")
            if n.get("hours"):
                bits.append(n["hours"])
            lines.append(f"- {n['name']}（{'，'.join(bits)}）")

    lines.append("")
    lines.append("優惠以商戶最終解釋為準。")
    if not diet_note and people >= 2 and not takeaway:
        lines.append("")
        lines.append("同行有人有飲食禁忌嗎（不吃豬／清真／素食／過敏）？說一聲我再收窄。")
    if mode_note:
        lines.append("")
        lines.append(mode_note)
    return "\n".join(lines)
