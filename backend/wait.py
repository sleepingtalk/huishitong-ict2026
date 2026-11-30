"""輪候時間：區間估算 + 用戶即時回報。

原理（全部可解釋，不是黑箱）：
1. 先看時段：平日午市 12:00–13:30、晚市 18:30–20:30 最忙。
2. 再看店的特性：評分高、單價低、店面小、不能訂位 → 等得久。
3. 最近 2 小時內有 2 個以上用戶回報 → 以回報為主（佔 6 成）。
4. 輸出區間（下限 0.6 倍、上限 1.4 倍），並標明是估算還是用戶回報。

沒有資料時不會假裝準確：只給「估算」，並在畫面標明。
"""

from statistics import median

PEAK = (
    (11 * 60 + 30, 13 * 60 + 30, 15.0),   # 午市高峰
    (13 * 60 + 30, 14 * 60 + 30, 8.0),
    (17 * 60 + 30, 20 * 60 + 30, 18.0),   # 晚市高峰
    (20 * 60 + 30, 22 * 60, 8.0),
)

REPORT_WINDOW_MIN = 120   # 只看最近 2 小時的回報
MAX_KEEP = 20


def base_wait(minutes: int, weekday: int) -> float:
    for start, end, value in PEAK:
        if start <= minutes <= end:
            value = value * (1.2 if weekday >= 5 else 1.0)
            return value
    return 3.0


def shop_factor(shop: dict) -> float:
    factor = 1.0
    try:
        rating = float(shop.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0
    if rating >= 4.3:
        factor += 0.3
    elif rating >= 4.0:
        factor += 0.15

    text = " ".join(str(shop.get(k, "")) for k in ("note", "why", "cuisine", "kids"))
    if any(w in text for w in ("座位少", "座位較少", "店面小", "小店", "常要搭檯", "只設外賣")):
        factor += 0.4
    if any(w in text for w in ("可訂位", "必須訂位", "接受訂位")):
        factor -= 0.3
    if any(w in text for w in ("只設外賣", "外賣為主", "只供外賣")):
        factor -= 0.5      # 外賣店根本不用等位

    try:
        avg = float(shop.get("avg") or 100)
    except (TypeError, ValueError):
        avg = 100
    if avg <= 60:
        factor += 0.2
    elif avg >= 250:
        factor -= 0.2

    return max(0.2, factor)


def estimate(shop: dict, now: dict, reports: list[int]) -> dict:
    """回傳 {low, high, mid, source, samples}。"""
    base = base_wait(now["minutes"], now["weekday"])
    est = base * shop_factor(shop)

    recent = [r for r in (reports or []) if isinstance(r, int)][:MAX_KEEP]
    source = "estimate"
    if len(recent) >= 2:
        est = est * 0.4 + median(recent) * 0.6
        source = "reports"
    elif len(recent) == 1:
        est = est * 0.7 + recent[0] * 0.3
        source = "mixed"

    low = max(0, int(round(est * 0.6 / 5) * 5))
    high = max(low + 5, int(round(est * 1.4 / 5) * 5))
    mid = (low + high) // 2

    # 外賣店：直接 0
    text = " ".join(str(shop.get(k, "")) for k in ("note", "why", "cuisine"))
    if any(w in text for w in ("只設外賣", "只供外賣", "外賣為主")):
        low = high = mid = 0
        source = "takeaway"

    return {"low": low, "high": high, "mid": mid,
            "source": source, "samples": len(recent)}


def label(wait: dict) -> str:
    if not wait:
        return ""
    if wait.get("source") == "takeaway":
        return "外賣店，不用等位"
    if wait["low"] == 0 and wait["high"] <= 5:
        return "幾乎不用等"
    text = f"約 {wait['low']}–{wait['high']} 分鐘"
    if wait.get("source") == "reports":
        text += f"（{wait['samples']} 位用戶回報）"
    elif wait.get("source") == "mixed":
        text += "（1 位用戶回報 + 估算）"
    else:
        text += "（估算）"
    return text
