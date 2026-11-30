"""費用計算：確定性，不經模型。"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP


def _i(x) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _expired(coupon) -> bool:
    exp = coupon.get("expiry")
    if not exp:
        return False
    try:
        return date.fromisoformat(str(exp)[:10]) < date.today()
    except Exception:
        return False


def _period_ok(coupon, meal) -> bool:
    p = (coupon.get("period") or "all").lower()
    if p in ("all", "unknown", ""):
        return True
    return p == meal


def _weekday_ok(coupon, weekday) -> bool:
    """weekday: 0=週一 ... 6=週日"""
    w = (coupon.get("weekdays") or "all").lower()
    if w in ("all", "unknown", ""):
        return True
    if w == "mon_thu":
        return weekday <= 3
    if w == "weekday":
        return weekday <= 4
    if w == "weekend":
        return weekday >= 5
    return True


def apply_coupon(original, coupon):
    """回傳 (pay, save)，不合用回傳 None。"""
    if not coupon:
        return None
    if float(coupon.get("minSpend") or 0) > original:
        return None
    if _expired(coupon):
        return None

    ctype = (coupon.get("type") or "").lower()
    if ctype == "discount":
        try:
            value = float(coupon.get("value") or 1)
        except Exception:
            return None
        raw = original * value
    elif ctype == "minus":
        try:
            value = float(coupon.get("value") or 0)
        except Exception:
            return None
        raw = original - value
    else:
        return None

    pay = max(0, _i(raw))
    return pay, max(0, _i(original) - pay)


def _shop_match(coupon_shop: str, shop_name: str) -> bool:
    """券上的商戶名不一定與資料庫完全一樣（例如「黃枝記」vs「黃枝記粥麵」）。"""
    a = str(coupon_shop or "").strip()
    b = str(shop_name or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) >= 2 and (a in b or b in a):
        return True
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio() >= 0.75


def best_for(shop_name, original, coupons, meal, weekday):
    """在用戶券庫中挑最省的一張。回傳 (pay, save, coupon) 或 None。"""
    best = None
    for c in coupons:
        supplier = c.get("shop")
        if supplier and not _shop_match(supplier, shop_name):
            continue
        if not _period_ok(c, meal) or not _weekday_ok(c, weekday):
            continue
        got = apply_coupon(original, c)
        if not got:
            continue
        pay, save = got
        if best is None or save > best[1]:
            best = (pay, save, c)
    return best


def coupon_text(coupon, original):
    if not coupon:
        return ""
    if (coupon.get("type") or "").lower() == "discount":
        v = float(coupon.get("value") or 1)
        zhe = round(v * 10, 2)
        s = f"全單 {zhe:g} 折"
    else:
        s = f"全單減 MOP {float(coupon.get('value') or 0):g}"
    if coupon.get("minSpend"):
        s += f"（最低消費 MOP {float(coupon['minSpend']):g}）"
    if (coupon.get("period") or "all") == "dinner":
        s += "，限晚市"
    if (coupon.get("weekdays") or "all") == "mon_thu":
        s += "，限週一至四"
    if coupon.get("stackable") is False:
        s += "，不可與其他優惠並用"
    return s
