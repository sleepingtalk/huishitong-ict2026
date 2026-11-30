"""快速讀券：RapidOCR（光學字元辨識）＋規則解析。

為甚麼不用視覺大模型：
    這台機只有 7.2 GB 記憶體，3B 視覺模型常被換出記憶體，
    一張券要 30–120 秒。RapidOCR 用 ONNX，約 2 秒，而且會回傳
    每個文字方塊的座標，可以一次讀出同一張圖裡的多張券。

策略：
    1. 用座標把文字行切成「一張券一組」（以「有效期至」為分界）。
    2. 每組用規則抽 平台／商戶／滿減或折扣／最低消費／到期日。
    3. 抽不到關鍵欄位就標低把握，交由使用者核對或改用視覺模型。
"""

import re
import unicodedata

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        import os

        from rapidocr_onnxruntime import RapidOCR

        # 關掉角度分類（券都是正向的）、限制偵測長邊，兩者都可省時間。
        # 可用環境變數覆寫，例如 OCR_LIMIT_SIDE=736、OCR_ANGLE_CLS=1
        kwargs = {
            "use_angle_cls": os.environ.get("OCR_ANGLE_CLS", "0") == "1",
            "limit_side_len": int(os.environ.get("OCR_LIMIT_SIDE", "960")),
            "limit_type": os.environ.get("OCR_LIMIT_TYPE", "max"),
            "intra_op_num_threads": int(os.environ.get("OCR_THREADS", "4")),
        }
        _engine = RapidOCR(**kwargs)
        # 預設 0.5 會把「大號單一數字」（例如橙色的 3、8）整塊濾掉，
        # 那些正是滿減金額，所以門檻調低。可用環境變數 OCR_TEXT_SCORE 覆寫。
        try:
            _engine.text_score = float(os.environ.get("OCR_TEXT_SCORE", "0.2"))
        except Exception:
            _engine.text_score = 0.2
    return _engine


# ------------------------------------------------------------------ 文字工具

PLATFORMS = [
    ("mpass", "mPass"), ("mpay", "MPay"), ("澳門通", "澳門通"),
    ("美团", "美團"), ("美團", "美團"), ("大众点评", "大眾點評"),
    ("大眾點評", "大眾點評"), ("支付宝", "支付寶"), ("支付寶", "支付寶"),
    ("alipay", "支付寶"), ("微信", "微信支付"), ("wechat", "微信支付"),
    ("云闪付", "雲閃付"), ("雲閃付", "雲閃付"),
    ("中银", "中國銀行"), ("中銀", "中國銀行"), ("大丰", "大豐銀行"),
    ("大豐", "大豐銀行"), ("工银", "工銀澳門"), ("工銀", "工銀澳門"),
    ("国际银行", "澳門國際銀行"), ("國際銀行", "澳門國際銀行"),
    ("金沙", "金沙"), ("银河", "銀河"), ("銀河", "銀河"),
]

# 平台別名：截圖上未必印出平台全名，只印出同一 App 內的用字。
# 只放確定屬於同一平台的寫法；不確定就不要加，寧可顯示「未知」。
PLATFORM_ALIASES = [
    ("mcoin", "mPass"),      # mCoin 是 App 內的積分／券種類
    ("m coin", "mPass"),
]

TITLE_NOISE = (
    "滿", "满", "有效期", "有效期限", "到期", "可用", "mop", "折", "券",
    "優惠", "优惠", "使用", "規則", "规则", "門店", "门店", "適用", "适用",
)

# 平台介面上的分類標籤、按鈕，不是券名也不是商戶
UI_NOISE = {
    "神券", "美券", "美食", "超市便利", "蔬菜水果", "甜點飲品", "甜点饮品",
    "綜合排序", "综合排序", "即將到期", "即将到期", "最新獲得", "最新获得",
    "面額大到小", "面额大到小", "使用規則", "使用规则", "歷史紅包", "历史红包",
    "兌換", "兑换", "去使用", "全部", "立即領", "立即领", "查看全部", "更多",
}

GENERIC_TITLES = (
    "抽獎活動", "抽奖活动", "抽獎", "抽奖",
    "老朋友回歸禮", "老朋友回归礼", "回歸禮", "回归礼", "新客禮", "新客礼",
    "迴歸禮", "迴歸", "回歸", "紅包", "红包", "神券",
    "指定商戶", "指定商户", "指定商家", "指定", "平台", "平臺", "平台通用", "全線通用",
    "全线通用", "通用券", "平台券", "商户券", "商戶券", "優惠券", "优惠券",
    "通用", "商戶通用", "商户通用",
)

# 光學辨識常見的簡體誤認，只改商戶名用字，讓名稱可讀。
CHAR_FIX = {
    "当": "當", "麦": "麥", "劳": "勞", "阁": "閣", "满": "滿", "减": "減",
    "费": "費", "连": "連", "赏": "賞", "奖": "獎", "动": "動", "会": "會",
    "优": "優", "时": "時", "间": "間", "额": "額", "币": "幣", "员": "員",
    "单": "單", "现": "現", "购": "購", "买": "買", "卖": "賣", "无": "無",
    "开": "開", "关": "關", "张": "張", "这": "這", "说": "說", "还": "還",
    "让": "讓", "从": "從", "们": "們", "为": "為", "与": "與", "发": "發",
    "头": "頭", "长": "長", "专": "專", "业": "業", "务": "務", "电": "電",
    "车": "車", "马": "馬", "鸟": "鳥", "岛": "島", "广": "廣", "庆": "慶",
    "门": "門", "龙": "龍", "华": "華", "记": "記", "兴": "興", "丰": "豐",
    "轩": "軒", "厅": "廳", "馆": "館", "饭": "飯", "鸡": "雞", "鱼": "魚",
    "面": "麵", "点": "點", "园": "園", "楼": "樓", "湾": "灣", "环": "環",
    "丽": "麗", "汇": "匯", "银": "銀", "娱": "娛", "乐": "樂", "场": "場",
}

TRAILING_NOISE = (
    "限時優惠", "限时优惠", "限時", "限时", "優惠", "优惠", "特惠", "折扣",
    "立減", "立减", "減", "减", "折",
)

NUM = r"(\d+(?:\.\d+)?)"


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return text.replace("：", ":").replace("　", " ").strip()


_cc = None


def _to_trad(text: str) -> str:
    """簡體轉繁體（澳門用繁體）。有 OpenCC 就用，沒有就退回字表。"""
    global _cc
    if _cc is None:
        try:
            from opencc import OpenCC

            _cc = OpenCC("s2tw")
        except Exception:
            _cc = False
    if _cc:
        try:
            # 澳門用「平台」不用「平臺」
            return _cc.convert(text).replace("臺", "台")
        except Exception:
            pass
    return "".join(CHAR_FIX.get(ch, ch) for ch in text)


def _platform_in(text: str) -> str | None:
    low = text.lower()
    for key, name in PLATFORM_ALIASES:
        if key in low:
            return name
    for key, name in PLATFORMS:
        if key in low:
            return name
    return None


def _find_platform(text: str) -> str | None:
    return _platform_in(text)


def _find_expiry(text: str) -> str | None:
    if re.search(r"今日到期|今天到期|即日到期", text):
        from .clock import now_info
        return now_info()["date"]
    m = re.search(r"(20\d{2})\s*[/\-.年]\s*(\d{1,2})\s*[/\-.月]\s*(\d{1,2})", text)
    if not m:
        return None
    y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y}-{mo:02d}-{d:02d}"


def _find_min_spend(text: str) -> float:
    m = re.search(r"(?:满|滿)\s*(?:MOP|mop|\$|￥|RMB)?\s*" + NUM, text)
    if m:
        return float(m.group(1))
    m = re.search(r"(?:满|滿)\s*" + NUM + r"\s*元", text)
    if m:
        return float(m.group(1))
    m = re.search(r"最低(?:消費|消费)\s*(?:MOP|mop|\$)?\s*" + NUM, text)
    if m:
        return float(m.group(1))
    return 0.0


def _find_discount(text: str) -> float | None:
    m = re.search(NUM + r"\s*折", text)
    if not m:
        return None
    v = float(m.group(1))
    if v >= 10:          # 「85 折」寫法
        v = v / 10.0
    elif v >= 1 and v < 10 and ("." not in m.group(1)):
        pass
    if 0 < v < 1:
        return v
    if 1 <= v < 10:
        return round(v / 10, 3) if v >= 1 else v
    return None


def _find_value(text: str) -> float:
    """滿減金額。

    券面通常把金額放大放在右邊，座標上可能排在「消費滿…」之後，
    所以先把「滿 X」「日期」「時間」遮掉，再找剩下的金額；
    找不到就退而找剩下的小數或整數。
    """
    # 到期日整段先切掉，避免「…042359:59」這類黏在一起的數字被當成金額
    t = re.sub(r"(?:有效期至|有效期限|有效期|到期|截止).*$", " ", text, flags=re.S)
    t = re.sub(r"20\d{2}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{1,2}", " ", t)
    t = re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", " ", t)
    t = re.sub(r"(?:满|滿)\s*(?:MOP|mop|\$|￥|RMB)?\s*\d+(?:\.\d+)?", " ", t)

    candidates = [float(m.group(1))
                  for m in re.finditer(r"(?:MOP|mop|\$|￥|RMB)\s*" + NUM, t)]
    if candidates:
        return max(candidates)

    # 只有一個孤立的數字（大字金額），例如「… MOP 3 有效期…」
    bare = [float(m.group(1))
            for m in re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])", t)]
    if bare:
        return max(bare)

    m = re.search(r"(?:立减|立減|减|減)\s*(?:MOP|mop|\$|￥)?\s*" + NUM, text)
    if m:
        return float(m.group(1))
    return 0.0


def _clean_title(text: str) -> str:
    t = _to_trad(_norm(text))
    for suffix in ("滿減券", "满减券", "代金券", "優惠券", "优惠券", "折扣券", "券"):
        if t.endswith(suffix) and len(t) > len(suffix):
            t = t[: -len(suffix)]
            break
    t = re.sub(r"^(?:【|\[|\(|「)|(?:】|\]|\)|」)$", "", t).strip()
    changed = True
    while changed and t:
        changed = False
        for word in TRAILING_NOISE:
            if t.endswith(word) and len(t) > len(word):
                t = t[: -len(word)]
                changed = True
    return t.strip()


PLATFORM_TOKENS = ({k.lower() for k, _ in PLATFORMS} | {n.lower() for _, n in PLATFORMS}
                   | {k.lower() for k, _ in PLATFORM_ALIASES} | {"mcoin券", "m coin券", "mcoin 券"})


def _is_generic_campaign(t: str) -> bool:
    """「抽獎活動」類標題：OCR 常漏字，所以只要求「抽…活」。"""
    t = (t or "").strip()
    if not t or len(t) > 8:
        return False
    if re.fullmatch(r"抽.{0,3}活(動)?", t):
        return True
    if re.fullmatch(r"抽.{0,3}[獎奖](品)?", t):
        return True
    return False


def _looks_like_title(text: str) -> bool:
    t = _norm(text)
    if not (2 <= len(t) <= 24):
        return False
    if t in UI_NOISE:
        return False
    if t.startswith(("沒有更多", "没有更多", "暫無更多", "暂无更多")):
        return False
    if _is_generic_campaign(t):
        return False
    if t.lower() in PLATFORM_TOKENS:
        return False
    if re.fullmatch(r"[\d\s./:%\-]+", t):
        return False
    low = t.lower()
    if any(w in low for w in TITLE_NOISE) and "券" not in t:
        return False
    if re.search(r"\d", t) and "券" not in t:
        return False
    return True


def _title_text(lines: list[dict]) -> str:
    """券面原本的名字，例如「指定商戶滿減券」「麥當勞限時優惠券」。"""
    titles = [ln for ln in lines if _looks_like_title(ln["text"])]
    if not titles:
        return ""
    titles.sort(key=lambda ln: ln["y"])
    return _to_trad(_norm(titles[0]["text"]))[:140]


def _guess_shop(lines: list[dict], known_shops: list[str]) -> tuple[str | None, str, bool]:
    """回傳 (商戶, 原始標題, 是否對上已知店名)。"""
    titles = [ln for ln in lines if _looks_like_title(ln["text"])]
    if not titles:
        return None, "", False

    titles.sort(key=lambda ln: ln["y"])
    raw = _clean_title(titles[0]["text"])

    if _is_generic_campaign(raw):
        return None, raw, False
    norm = raw.replace("迴", "回")     # 「迴歸」與「回歸」當同一件事
    if not raw or any(g in raw or g in norm for g in GENERIC_TITLES):
        return None, raw, False

    # 先在本站餐廳庫裡找最接近的名字
    best, best_ratio = None, 0.0
    for name in known_shops:
        r = _ratio(raw, name)
        if r > best_ratio:
            best, best_ratio = name, r
    if best and best_ratio >= 0.6:
        return best, raw, True
    for name in known_shops:
        if name and (name in raw or raw in name) and len(name) >= 3:
            return name, raw, True
    return raw, raw, False


def _ratio(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


# ------------------------------------------------------------------ 切卡

def _split_cards(items: list[dict]) -> list[list[dict]]:
    """把逐行的文字切成「一張券一組」。

    先用行距：同一張券內的行距小，券與券之間有大空白（美團、mPass 都是這樣）。
    行距分不出來時，才退回用「有效期」行分界。
    """
    items = sorted(items, key=lambda d: (d["y"], d["x"]))
    if len(items) < 4:
        return [items]

    heights = sorted(ln["h"] for ln in items)
    line_h = heights[len(heights) // 2] or 24
    gaps = [b["y"] - (a["y"] + a["h"]) for a, b in zip(items, items[1:])]
    if any(g > line_h * 1.8 for g in gaps):
        cut = line_h * 1.8
        cards, cur = [], [items[0]]
        for g, nxt in zip(gaps, items[1:]):
            if g > cut:
                cards.append(cur)
                cur = [nxt]
            else:
                cur.append(nxt)
        cards.append(cur)
        merged: list[list[dict]] = []
        for c in cards:
            if merged and len(c) <= 2:      # 太零碎的行併回前一張
                merged[-1].extend(c)
            else:
                merged.append(c)
        if len(merged) > 1:
            return merged

    # 後備：以「有效期」行分界
    ends = [i for i, ln in enumerate(items)
            if re.search(r"有效期|有效期限|到期|截止", ln["text"])]
    if not ends:
        return [items]

    cards, start = [], 0
    for idx in ends:
        cards.append(items[start: idx + 1])
        start = idx + 1
    if start < len(items):
        if cards:
            cards[-1].extend(items[start:])
        else:
            cards.append(items[start:])
    return [c for c in cards if c]


def _section_title(items: list[dict], first_card_y: float, line_h: float) -> str:
    """券區上方那一行通常是活動名，例如「2026社區消費連環賞」。

    只在第一張券上方 5 行以內找，而且必須是左邊開始的長句，
    避免把「未使用／已使用」這類分頁按鈕當成活動名。
    """
    cands = [ln for ln in items
             if first_card_y - line_h * 5 < ln["y"] < first_card_y - line_h * 0.5]
    cands = [ln for ln in cands if ln["text"].strip() not in UI_NOISE]
    if not cands:
        return ""
    cands.sort(key=lambda ln: ln["y"])
    best = cands[-1]
    t = _to_trad(_norm(best["text"]))
    if not (4 <= len(t) <= 30):
        return ""
    if re.fullmatch(r"[\d\s./:%\-]+", t):
        return ""
    return t


def _body_top(items: list[dict]) -> float:
    """券區的上界：手機狀態列、分頁按鈕都在第一行「消費滿」之上。"""
    anchors = [ln["y"] for ln in items
               if re.search(r"(?:消费满|消費滿|满|滿)\s*(?:MOP|mop|\$)?\s*\d+", ln["text"])]
    if not anchors:
        return -10**9
    heights = sorted(ln["h"] for ln in items) or [24]
    line_h = heights[len(heights) // 2] or 24
    return min(anchors) - line_h * 3.2


# ------------------------------------------------------------------ 主流程

def rapid_read(image_bytes: bytes, known_shops: list[str] | None = None) -> dict:
    """回傳 {"coupons": [...]} 或 {"error": ...}。"""
    known_shops = known_shops or []

    import io

    from PIL import Image
    import numpy as np

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img.thumbnail((1600, 4000))   # 長截圖保留解析度，縮太多會漏字
    arr = np.array(img)

    result, _ = _get_engine()(arr)
    if not result:
        return {"error": "圖片裡找不到文字", "coupons": []}

    items = []
    for row in result:
        box, text = row[0], row[1]
        conf = 0.0
        try:
            conf = float(row[2])
        except Exception:
            pass
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({
            "text": _norm(text),
            "x": min(xs), "y": min(ys),
            "h": max(ys) - min(ys),
            "conf": conf,
        })

    if not items:
        return {"error": "圖片裡找不到文字", "coupons": []}

    # 整張圖的平台：先看別名（例如標籤列的「mCoin券」），再看單獨成行的平台名，
    # 避免店名裡有「金沙」就把所有券當成金沙平台。
    image_platform = None
    for ln in items:
        token = ln["text"].strip()
        name = _platform_in(token)
        if name and len(token) <= 12:
            image_platform = name
            break

    # 去掉手機狀態列與分頁按鈕，避免「KB/s」被當成商戶名
    top = _body_top(items)
    body = [ln for ln in items if ln["y"] >= top]

    cards = _split_cards(body or items)
    heights = sorted(ln["h"] for ln in items) or [24]
    line_h = heights[len(heights) // 2] or 24
    section = _section_title(items, cards[0][0]["y"], line_h) if cards else ""
    coupons = []
    for card in cards:
        joined = " ".join(ln["text"] for ln in card)
        conf_avg = sum(ln["conf"] for ln in card) / max(1, len(card))

        discount = _find_discount(joined)
        min_spend = _find_min_spend(joined)
        expiry = _find_expiry(joined)
        shop, raw_title, shop_matched = _guess_shop(card, known_shops)

        title = _title_text(card)
        if section and (not title or _is_generic_campaign(title)):
            title = section          # 「抽獎活動」→ 真正的活動名
        if shop_matched and raw_title and shop and raw_title != shop and raw_title in title:
            # 「夌當勞限時優惠券」→「麥當勞限時優惠券」
            title = title.replace(raw_title, shop)

        if discount:
            ctype, value = "discount", discount
        else:
            ctype, value = "minus", _find_value(joined)

        notes = []
        if value <= 0:
            notes.append("未讀到減免金額，請自行填寫")
        if not expiry:
            notes.append("未讀到到期日，請自行填寫")
        if shop and not shop_matched:
            notes.append("商戶名請核對")

        if value > 0 and expiry and (not shop or shop_matched) and conf_avg >= 0.55:
            confidence = "high"
        elif value > 0:
            confidence = "medium"
        else:
            confidence = "low"
        if value > 0 and not expiry and not min_spend:
            confidence = "low"      # 資料不完整（常見於畫面被切斷的卡）

        card_platform = _find_platform(joined)
        if card_platform and shop and card_platform in shop:
            card_platform = None   # 「金沙閣」不是金沙平台

        coupons.append({
            "title": title,
            "platform": card_platform or image_platform or "未知",
            "shop": shop,
            "type": ctype,
            "value": value,
            "minSpend": min_spend,
            "period": "all",
            "weekdays": "all",
            "expiry": expiry,
            "branches": "全線",
            "stackable": None,
            "confidence": confidence,
            "note": "；".join(notes),
            "raw": joined[:200],
        })

    if not coupons:
        return {"error": "讀不到券", "coupons": []}

    return {"coupons": coupons, "method": "rapidocr"}
