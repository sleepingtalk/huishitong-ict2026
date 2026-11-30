"""排序：硬條件先過濾（在 main 做），這裡只把七個面向加權成一個分數。

七個面向，各自先換成 0–1：
    savings         淨值 = 券的節省 − 路程時間成本（每分鐘折算 MOP）
    distance        距離，45 分鐘以上得 0；沒有起點時給中性 0.5，不假設
    suitability     長者、小孩、輪椅、樓梯的適合程度
    taste           口味是否符合使用者所說
    quality         Google 評分 ÷ 5
    personalization 近 90 天到訪次數（最多算 5 次）
    wait            輪候時間，60 分鐘以上得 0；暫時沒有資料時給 0.5

為甚麼 savings 不是單純的「節省 ÷ 原價」：
    2 公里外減 MOP 4，減了的錢不夠抵銷來回時間，用戶根本不會去。
    所以先把路程折算成金額，再與節省相減；淨值為負時這個面向會低於 0.5。

硬條件（休息日、營業時間、輪椅、只有樓梯）永遠先過濾，權重再高也不能蓋過。
"""

import math

DEFAULT_WEIGHTS = {
    "savings": 20.0,
    "distance": 15.0,
    "suitability": 20.0,
    "taste": 15.0,
    "quality": 10.0,
    "personalization": 10.0,
    "wait": 10.0,
}

PERSONAL_MAX = 40.0

# 每分鐘路程折算多少 MOP。1.0 代表「走 10 分鐘當作成本 MOP 10」。
MINUTE_COST = 1.0


def normalise(weights: dict | None) -> dict:
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        for k in w:
            try:
                w[k] = max(0.0, float(weights.get(k, w[k])))
            except (TypeError, ValueError):
                pass
    w["personalization"] = min(w["personalization"], PERSONAL_MAX)
    total = sum(w.values())
    if total <= 0:
        return {k: 1 / len(w) for k in w}
    return {k: v / total for k, v in w.items()}


def score(parts: dict, weights: dict | None = None) -> float:
    w = normalise(weights)
    return round(sum(w[k] * max(0.0, min(1.0, float(parts.get(k, 0.5)))) for k in w), 4)


def distance_part(minutes: float | None) -> float:
    if minutes is None:
        return 0.5
    return max(0.0, 1 - minutes / 45)


def wait_part(minutes: float | None) -> float:
    if minutes is None:
        return 0.5
    return max(0.0, 1 - minutes / 60)


def time_cost(minutes: float | None) -> float:
    if not minutes:
        return 0.0
    return minutes * MINUTE_COST


def value_part(net: float, original: float) -> float:
    """淨值 → 0–1。正數高於 0.5，負數低於 0.5；用 tanh 避免極端值。"""
    scale = max(30.0, 0.15 * float(original or 0))
    return 0.5 + 0.5 * math.tanh(net / scale)

