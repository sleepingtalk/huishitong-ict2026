"""時間：一律用澳門時間（UTC+8），不受伺服器所在時區影響。

部署到雲端時伺服器多數是 UTC，如果不換算，「今晚」會變成「今早」，
休息日和營業時間也會全部錯位，所以全站統一由這裡取時間。
"""

from datetime import datetime, timedelta, timezone

MACAU_TZ = timezone(timedelta(hours=8))

WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")

# 時段（給回覆與優惠券時段用）
MEAL_LABEL = {
    "breakfast": "早餐",
    "lunch": "午市",
    "tea": "下午茶",
    "dinner": "晚市",
    "late": "消夜",
}


def now_macau() -> datetime:
    return datetime.now(MACAU_TZ)


def meal_of(dt: datetime) -> str:
    h = dt.hour + dt.minute / 60
    if h < 10.5:
        return "breakfast"
    if h < 15:
        return "lunch"
    if h < 17:
        return "tea"
    if h < 22:
        return "dinner"
    return "late"


def coupon_meal(meal: str) -> str:
    """優惠券只分午市／晚市；把其他時段歸入最接近的一邊。"""
    if meal in ("dinner", "late"):
        return "dinner"
    return "lunch"


def now_info() -> dict:
    n = now_macau()
    meal = meal_of(n)
    return {
        "iso": n.isoformat(timespec="seconds"),
        "date": n.strftime("%Y-%m-%d"),
        "time": n.strftime("%H:%M"),
        "weekday": n.weekday(),
        "weekday_name": WEEKDAYS[n.weekday()],
        "minutes": n.hour * 60 + n.minute,
        "hour": n.hour,
        "meal": meal,
        "meal_label": MEAL_LABEL[meal],
        "label": f"{n.strftime('%Y-%m-%d %H:%M')}（{WEEKDAYS[n.weekday()]}）",
    }
