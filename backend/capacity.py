"""人數、場地與訂位：澳門的餐廳普遍細，十個人已經很擠。

所以不再假設「這間店有 50 個位」：
- 10 人以下：按店類給一個保守的「同時可坐幾人」，超過就不推薦；
- 10 人以上：不再當作「現在去就有位」，只列**可以訂位／包場**的酒樓、酒店餐廳，
  並在回覆中講明要先致電確認；
- 熟食中心、街市：不設訂位、座位先到先得，所以不列入 10 人以上的候選。
"""

WALK_IN_MAX = 10

TAKEAWAY_HINTS = (
    "外帶", "外賣", "外送", "只供外賣", "只設外賣", "只做外賣", "外賣為主",
    "拎走", "帶走", "立食", "to go", "takeaway", "take-away",
)

# 可以訂位／包場的場地
BOOKABLE_HINTS = (
    "酒樓", "酒家", "大酒樓", "酒店", "宴會", "旋轉餐廳", "俱樂部",
    "火鍋", "海鮮酒家", "中菜廳", "葡國餐廳", "葡式餐廳",
)

# 不設訂位、座位先到先得
HALL_HINTS = ("熟食中心", "街市", "小販", "美食廣場", "food court")

SMALL_HINTS = (
    "小食", "甜品", "糖水", "餅", "蛋撻", "撻", "雪糕", "牛雜", "飲品", "咖啡",
    "涼茶", "豆花", "車仔", "魚蛋", "雞蛋仔", "外賣",
)


def is_takeaway(name: str, cuisine: str = "", note: str = "") -> bool:
    text = f"{name} {cuisine} {note}"
    return any(w in text for w in TAKEAWAY_HINTS)


def bookable(shop: dict) -> bool:
    """可否訂位／包場。熟食中心一類沒有訂位，不算。"""
    text = f"{shop.get('name', '')} {shop.get('cuisine', '')} {shop.get('why', '')}"
    if any(w in text for w in HALL_HINTS):
        return False
    return any(w in text for w in BOOKABLE_HINTS)


def seats(shop: dict) -> int:
    """保守估計「不用訂位、幾個人一起去也坐得落」的人數。"""
    name = str(shop.get("name") or "")
    cuisine = str(shop.get("cuisine") or shop.get("why") or "")
    note = str(shop.get("note") or "")

    if is_takeaway(name, cuisine, note):
        return 0
    text = f"{name} {cuisine}"
    if any(w in text for w in HALL_HINTS):
        return 6            # 熟食中心座位先到先得，人多很難找位
    if any(w in text for w in BOOKABLE_HINTS):
        return 40           # 酒樓一類，但要訂位才坐得落
    if any(w in text for w in SMALL_HINTS):
        return 4
    return 8                # 茶餐廳、粥麵、燒臘、日本、東南亞小館


def fits_party(shop: dict, people: int) -> bool:
    people = max(1, int(people))
    if people > WALK_IN_MAX:
        return bookable(shop)
    return seats(shop) >= people


def osm_ok(item: dict, people: int) -> bool:
    name = str(item.get("name") or "")
    cuisine = str(item.get("cuisine") or "")
    if is_takeaway(name, cuisine):
        return False
    if int(people) > WALK_IN_MAX:
        text = f"{name} {cuisine}"
        return any(w in text for w in BOOKABLE_HINTS) and not any(w in text for w in HALL_HINTS)
    return True


def booking_note(people: int) -> str:
    if people > WALK_IN_MAX:
        return (f"{people} 人屬於要提前訂位的人數：以下不是「現在去就有位」的推薦，"
                "而是可以打電話問的候選（酒樓／酒店餐廳），請先確認廳房、最低消費與分桌安排。")
    if people >= 7:
        return f"{people} 人建議先致電訂位，並問清楚能否分桌。"
    return ""
