"""惠食通｜後端入口

啟動：
    set PROVIDER=mock
    python -m uvicorn backend.main:app --reload --port 8000

切換華為雲：
    set PROVIDER=maas
    set MAAS_BASE_URL=...  (MaaS 控制台「調用說明」抄)
    set MAAS_API_KEY=...
    set MAAS_MODEL=...
"""

import io
import json
import os
import pathlib
import re
import socket
import urllib.parse
from datetime import date, datetime, timedelta

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import capacity, diet, llm, osm
from .auth_routes import current_user, optional_user
from .auth_routes import router as auth_router
from .coupon_routes import router as coupon_router
from .calc import _i, best_for, coupon_text
from .clock import coupon_meal, now_info
from .db import Coupon as DBCoupon
from .db import Review, User, Visit, WaitReport, WeightProfile, get_db, init_db
from .geo import (
    LANDMARKS, amap_link, geocode, google_link, map_embed, maps_links,
    resolve_origin, reverse_geocode, travel_detail,
)
from .kb import render, search, stats
from .prompt import ANSWER_PROMPT, EXTRACT_PROMPT, fallback_answer, no_match_answer
from .rank import (
    DEFAULT_WEIGHTS, distance_part, score, time_cost, value_part, wait_part,
)
from . import wait as waitmod
from .vision import read_coupon

BASE = pathlib.Path(__file__).resolve().parent.parent
DATA = BASE / "data"
FRONT = BASE / "frontend" / "index.html"
COUPONS_PAGE = BASE / "frontend" / "coupons.html"

app = FastAPI(title="惠食通", version="0.2.0")
app.include_router(auth_router)
app.include_router(coupon_router)
init_db()


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    """任何未預期的錯誤都回 JSON，前端不會再顯示「不是有效 JSON」。"""
    print(f"[500] {request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "伺服器暫時出錯，請再試一次。若持續出現，請重新啟動程式。"},
    )


# ------------------------------------------------------------------ 資料

def _load(name, default):
    p = DATA / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def shops():
    return _load("shops.json", [])


def coupons():
    return _load("coupons.json", [])


# ------------------------------------------------------------------ 規則

def _hm(s):
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def _ranges(shop):
    """營業時段清單；跨午夜會把結束時間加 1440。"""
    rs = shop.get("ranges")
    if rs:
        out = []
        for a, b in rs:
            a, b = int(a), int(b)
            if b <= a:
                b += 24 * 60
            out.append((a, b))
        return out
    o = _hm(shop.get("open", "00:00"))
    c = _hm(shop.get("close", "23:59"))
    if c <= o:            # 跨午夜，例如 18:00-03:00、12:00-01:00
        c += 24 * 60
    return [(o, c)]


def hours_ok(shop, meal=None, now_min=None):
    """now_min：現在的澳門時間（0–1439）。給了就判斷「此刻是否營業中」。

    會考慮分段營業（例如 12:00-15:00、18:00-23:00）與跨午夜。
    """
    ranges = _ranges(shop)

    if now_min is not None:
        for a, b in ranges:
            if a <= now_min <= b:
                return True
            if a <= now_min + 24 * 60 <= b:   # 凌晨時段屬於跨午夜的後半段
                return True
        return False

    if meal == "dinner":
        return any(b >= 21 * 60 and a <= 20 * 60 for a, b in ranges)
    return any(a <= 14 * 60 and b >= 12 * 60 for a, b in ranges)


SNACK_WORDS = ("餅家", "餅店", "手信", "甜品", "雪糕", "糖水", "涼茶", "飲品",
               "只供外賣", "外賣為主", "非用餐點", "牛雜", "街頭小食")


def _is_snack(shop) -> bool:
    """餅家、手信、甜品、雪糕這類不是正餐，午餐與晚餐不應排前面。"""
    text = " ".join(str(shop.get(k, "")) for k in ("cuisine", "note", "why"))
    return any(w in text for w in SNACK_WORDS)


def _shop_matches(shop, want: str) -> bool:
    """店名、菜系、說明任何一處出現使用者想吃的東西。"""
    text = " ".join(str(shop.get(k, "")) for k in ("name", "cuisine", "why", "note", "taste"))
    return want and want in text


def fits_of(shop):
    f = {"無樓梯": not shop.get("stairs_only", False)}
    if shop.get("kids_chair") is not None:
        f["有兒童椅"] = bool(shop["kids_chair"])
    if shop.get("taste"):
        f["口味清淡"] = shop["taste"] == "清淡"
    return f


# ------------------------------------------------------------------ 登入者資料

def wallet_of(user: User | None, db: Session) -> list[dict]:
    """只有登入者才有券。未登入時不猜、不借用任何人的券。"""
    if user is None:
        return []
    rows = db.query(DBCoupon).filter(DBCoupon.user_id == user.id).all()
    return [{
        "id": c.id,
        "platform": c.platform,
        "shop": c.shop,
        "type": c.type,
        "value": c.value,
        "minSpend": c.min_spend,
        "period": c.period,
        "weekdays": c.weekdays,
        "expiry": c.expiry,
        "stackable": c.stackable,
    } for c in rows]


def weights_of(user: User | None, db: Session) -> dict:
    if user is None:
        return dict(DEFAULT_WEIGHTS)
    w = db.get(WeightProfile, user.id)
    if w is None:
        return dict(DEFAULT_WEIGHTS)
    return {
        "savings": w.savings, "distance": w.distance, "suitability": w.suitability,
        "taste": w.taste, "quality": w.quality, "personalization": w.personalization,
        "wait": w.wait, "explore": bool(w.explore),
    }


def waits_of(db: Session, now_dt=None) -> dict:
    """最近兩小時的輪候回報：{店名: [分鐘, ...]}（新的在前）。"""
    from datetime import datetime as _dt

    now_dt = now_dt or _dt.utcnow()
    since = now_dt - timedelta(minutes=waitmod.REPORT_WINDOW_MIN)
    rows = (db.query(WaitReport)
            .filter(WaitReport.reported_at >= since)
            .order_by(WaitReport.reported_at.desc())
            .all())
    out: dict[str, list[int]] = {}
    for r in rows:
        out.setdefault(r.shop_name, []).append(int(r.minutes))
    return out


def visits_of(user: User | None, db: Session) -> dict:
    """近 90 天到訪：{店名: {"count": 次數, "last": 最後日期}}。"""
    if user is None:
        return {}
    since = datetime.utcnow() - timedelta(days=90)
    rows = (db.query(Visit)
            .filter(Visit.user_id == user.id, Visit.visited_at >= since)
            .all())
    out: dict[str, dict] = {}
    for r in rows:
        item = out.setdefault(r.shop_name, {"count": 0, "last": r.visited_at})
        item["count"] += 1
        if r.visited_at > item["last"]:
            item["last"] = r.visited_at
    return out


def _open_only(items: list[dict]) -> list[dict]:
    """附近餐廳只留此刻營業的；如果全部都未營業，留最前 3 間並讓前端標示。"""
    if not items:
        return items
    opened = [n for n in items if n.get("open_now") is not False]
    return opened or items[:3]


# 旅客常點的澳門菜式：不查單一店舖有沒有這道菜，
# 而是先判斷「這道菜通常出現在哪一類店」，再在那一類裡排序。
DISH_HINTS = [
    (("豬扒包", "猪扒包", "菠蘿包", "菠萝包", "蛋撻", "蛋挞", "葡撻", "葡挞",
      "奶茶", "西多士", "公仔麵", "公仔面", "出前一丁", "沙爹", "沙嗲", "沙丁", "沙丹",
      "牛肉麵", "牛肉面", "炒麵", "炒面", "炒河", "干炒牛河", "牛河", "碟頭飯", "碟头饭",
      "常餐", "茶餐", "通粉", "餐蛋", "多士"),
     "茶餐廳", "茶餐廳"),
    (("雲吞麵", "云吞面", "牛腩麵", "牛腩面", "竹昇麵", "竹升面", "撈麵", "捞面",
      "艇仔粥", "及第粥", "白粥", "生滾粥", "生滚粥", "粥"),
     "粥麵", "粥麵店"),
    (("燒鵝", "烧鹅", "燒鴨", "烧鸭", "叉燒", "叉烧", "燒味", "烧味", "油雞", "油鸡", "燒臘", "烧腊"),
     "燒臘", "燒臘店"),
    (("點心", "点心", "蝦餃", "虾饺", "燒賣", "烧卖", "早茶", "飲茶", "饮茶", "腸粉", "肠粉"),
     "點心", "酒樓／點心"),
    (("糖水", "燉奶", "炖奶", "雙皮奶", "双皮奶", "芒果", "甜品", "雪糕"),
     "甜品", "甜品店"),
    (("魚蛋", "鱼蛋", "牛雜", "牛杂", "雞蛋仔", "鸡蛋仔", "小食", "炸物"),
     "小食", "小食店"),
    (("葡國雞", "葡国鸡", "馬介休", "马介休", "非洲雞", "非洲鸡", "葡菜", "葡國菜", "葡国菜"),
     "葡國", "葡國菜"),
    (("壽司", "寿司", "刺身", "拉麵", "拉面", "天婦羅", "天妇罗"),
     "日本", "日本料理"),
    (("火鍋", "火锅", "打邊爐", "打边炉"),
     "火鍋", "火鍋店"),
    (("魚湯粉", "鱼汤粉", "緬甸", "缅甸"),
     "緬甸", "緬甸菜"),
]


def expand_dish(text: str) -> tuple[str, str, str] | None:
    """把「我想食豬扒包」變成（菜式, 搜尋關鍵字, 店類說明）。"""
    if not text:
        return None
    for keys, keyword, label in DISH_HINTS:
        for k in keys:
            if k in text:
                return k, keyword, label
    return None


def suggestions(need, picks=None):
    """回答之後給幾個可以「一按就問」的選項，讓使用者不用自己想下一句。"""
    people = int(need.get("people") or 0)
    out = []
    if not people:
        out = ["2 位", "4 位", "6 位", "10 位"]
    elif not (need.get("_origin") or need.get("area")):
        out = ["用我的位置", "議事亭前地附近", "氹仔官也街附近", "黑沙環附近"]
    elif picks:
        out.append("還有其他推薦")
        if not (need.get("diet") or []):
            out.append("有飲食禁忌嗎")
        if people > capacity.WALK_IN_MAX:
            out.append("可以包場嗎")
        elif people >= 7:
            out.append("要提前訂位嗎")
        elif (picks[0].get("walk") or 0) > 8:
            out.append("再近一點")
        out.append("便宜一點" if need.get("budget") else "預算 100 以內")
        if len(out) < 4:
            out.append("要有輪椅位")
    else:
        out = ["放寬預算", "換一個區", "想吃粥麵", "不要券也可以"]
    seen, uniq = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq[:4]


def build(need, wallet, weights=None, visits=None, top=2, now=None, only=None,
          waits=None, exclude_names=None):
    now = now or now_info()
    people = int(need.get("people") or 4)
    budget = float(need.get("budget") or 0)
    elders = int(need.get("elders") or 0)
    kids = int(need.get("kids") or 0)
    wheelchair = bool(need.get("wheelchair"))
    explicit_meal = bool(need.get("meal"))
    meal = need.get("meal") or coupon_meal(now["meal"])
    weekday = now["weekday"]
    # 用戶沒有說起點就不假設；沒有起點時不計算距離。
    pt = need.get("_origin")
    origin = (pt or {}).get("label") or resolve_origin(need.get("area"))
    if origin and not pt:
        lat, lng = LANDMARKS[origin]
        pt = {"label": origin, "lat": lat, "lng": lng}

    out, excluded, coupon_shops = [], [], []
    pool = shops()
    if exclude_names:
        pool = [s for s in pool if s["name"] not in exclude_names]
    if only:
        pool = [s for s in pool if s["name"] in only]
    keyword = need.get("keyword")
    if keyword and not only:
        filtered = [s for s in pool
                    if keyword in (s["name"] + s.get("why", "") + s.get("note", ""))]
        if filtered:
            pool = filtered

    # 用戶明確說「今晚」但現在已經 21:47，就用現在時間判斷，
    # 不要推薦一間 21:00 已關門的店；說「明天中午」則用午市核心時間。
    MEAL_WINDOW = {"lunch": (11 * 60, 15 * 60, 12 * 60 + 30),
                   "dinner": (17 * 60, 23 * 60 + 30, 19 * 60 + 30)}
    check_min = None
    if explicit_meal:
        win = MEAL_WINDOW.get(meal)
        if win and win[0] <= now["minutes"] <= win[1]:
            check_min = now["minutes"]
        elif win:
            check_min = win[2]
        else:
            check_min = now["minutes"]

    for s in pool:
        if weekday in (s.get("rest") or []):
            excluded.append((s["name"], "今日休息"))
            continue
        if explicit_meal:
            if not hours_ok(s, now_min=check_min):
                excluded.append((s["name"], "營業時間不吻合"))
                continue
        elif not hours_ok(s, now_min=now["minutes"]):
            excluded.append((s["name"], "現在已休息"))
            continue
        if meal in ("lunch", "dinner") and _is_snack(s) and not need.get("keyword"):
            excluded.append((s["name"], "非正餐（餅食／甜品）"))
            continue
        if (elders or wheelchair) and s.get("stairs_only"):
            excluded.append((s["name"], "只有樓梯"))
            continue
        if wheelchair and s.get("wheelchair") is False:
            excluded.append((s["name"], "輪椅不宜"))
            continue

        # 飲食禁忌：清真／不吃豬／素食，先把明顯不合的店剔除
        diets = need.get("diet") or []
        if diets:
            why = diet.block_reason(s, diets)
            if why:
                excluded.append((s["name"], why))
                continue

        # 人數與場地：10 人以下看座位；10 人以上只找可以訂位／包場的場地。
        if not need.get("takeaway"):
            if people > capacity.WALK_IN_MAX:
                if not capacity.bookable(s):
                    excluded.append((s["name"], "10 人以上要訂位，這間不設訂位"))
                    continue
            else:
                cap = capacity.seats(s)
                if cap == 0:
                    excluded.append((s["name"], "只做外賣，不適合堂食"))
                    continue
                if cap < people:
                    excluded.append((s["name"], f"座位不足（約 {cap} 人）"))
                    continue

        original = float(s["avg"]) * people
        got = best_for(s["name"], original, wallet, meal, weekday)
        if got:
            pay, save, cp = got
        else:
            pay, save, cp = _i(original), 0, None

        if pt:
            detail = travel_detail(pt["lat"], pt["lng"], s["lat"], s["lng"])
            if detail["km"] < 0.05:        # 與起點同一個點：座標不可信
                minutes, mode = None, ""
                detail = None
            elif detail["km"] <= 1.2:
                minutes, mode = detail["walk"], "步行"
            else:
                minutes, mode = detail["transit"], "車程"
        else:
            detail, minutes, mode = None, None, ""

        fits = fits_of(s)
        fit = (sum(1 for v in fits.values() if v) / len(fits)) if fits else 0.5

        taste_pref = str(need.get("taste") or "").strip()
        if taste_pref and s.get("taste"):
            taste = 1.0 if (taste_pref in s["taste"] or s["taste"] in taste_pref) else 0.15
        else:
            taste = 0.5

        rating = float(s.get("rating") or 0)
        quality = (rating / 5.0) if rating else 0.5

        wait_est = waitmod.estimate(s, now, (waits or {}).get(s["name"], []))

        info = (visits or {}).get(s["name"]) or {}
        times = int(info.get("count", 0))
        last = info.get("last")
        days_ago = (datetime.utcnow() - last).days if last else None

        travel_cost = time_cost(minutes)
        net = save - travel_cost

        # 常去的店加分，但未去過的店也有輕微優勢（否則永遠推同一批）
        freq = min(times, 5) / 5.0
        novelty = 1.0 if times == 0 else 0.0
        personal = 0.5 + 0.25 * freq + 0.15 * novelty
        if times and days_ago is not None and days_ago <= 14:
            personal -= 0.05   # 兩星期內剛去過，先讓其他店有機會

        parts = {
            "savings": value_part(net, original),
            "distance": distance_part(minutes),
            "suitability": fit,
            "taste": taste,
            "quality": quality,
            "personalization": personal,
            "wait": wait_part(wait_est["mid"]),
        }
        sc = score(parts, weights)

        if got and (origin is None or (minutes is not None and minutes <= 15)):
            coupon_shops.append({
                "name": s["name"],
                "area": s["area"],
                "text": coupon_text(cp, original),
            })

        out.append({
            "name": s["name"],
            "area": s["area"],
            "why": s.get("why", ""),
            "note": s.get("note", ""),
            "shop": s,
            "original": _i(original),
            "pay": pay,
            "save": save,
            "net": _i(net),
            "travel_cost": _i(travel_cost),
            "perPerson": _i(pay / people),
            "coupon_text": coupon_text(cp, original) if cp else "",
            "coupon_id": cp.get("id") if cp else None,
            "walk": minutes,
            "mode": mode,
            "times": detail,
            "visits": times,
            "last_days": days_ago,
            "fresh": times == 0,
            "wait": wait_est,
            "wait_text": waitmod.label(wait_est),
            "coord_source": s.get("coord_source", "estimate"),
            "links": maps_links(pt["lat"] if pt else None,
                                pt["lng"] if pt else None,
                                s["lat"], s["lng"]),
            "map": map_embed(pt["lat"] if pt else None,
                             pt["lng"] if pt else None,
                             s["lat"], s["lng"]),
            "score": sc,
            "score_parts": {k: round(v, 3) for k, v in parts.items()},
            "over": bool(budget and pay > budget),
            "gap": max(0, pay - int(budget)) if budget else 0,
            "google": google_link(s["lat"], s["lng"]),
            "amap": amap_link(s["lat"], s["lng"], s["name"]),
        })

    out.sort(key=lambda x: (x["over"], -x["score"]))

    # 超預算的不推薦：有符合預算的就只用那些；全部超預算就只留最接近的一間
    within = [x for x in out if not x["over"]]
    out = within if within else out[:1]

    picks = out[:top]

    # 附近優先：有起點時，只留「最接近那一批」的店，避免為省幾元走去 2.8 公里外。
    if origin and out:
        kms = [x["times"]["km"] for x in out if x.get("times")]
        if kms:
            nearest_km = min(kms)
            limit_km = max(nearest_km + 0.8, 1.2)
            near = [x for x in out
                    if not x.get("times") or x["times"]["km"] <= limit_km]
            if len(near) >= 2:
                out = near
                picks = out[:top]

    # 若首選要跑很遠、而券省下來的錢不夠抵銷路程，換成附近的一間。
    # 例：2 公里外減 MOP 4，來回 30 分鐘，不值得專程去。
    if origin and picks:
        first = picks[0]
        if first.get("net", 0) < 0 and (first["walk"] or 0) > 8:
            nearer = [x for x in out
                      if x["walk"] is not None and x["walk"] <= 8
                      and x["name"] != first["name"]]
            if nearer:
                best_near = max(nearer, key=lambda x: (not x["over"], x["score"]))
                picks = ([best_near] + [p for p in picks if p["name"] != best_near["name"]])[:top]

    # 首選很遠、但附近有超預算的店時，把附近那間升為主推，
    # 讓使用者自己決定「走近一點但超預算」還是「遠一點但在預算內」。
    if origin and picks and picks[0]["walk"] and picks[0]["walk"] > 15:
        near_over = [x for x in out
                     if x["over"] and x["walk"] is not None and x["walk"] <= 8
                     and x["name"] != picks[0]["name"]]
        if near_over:
            alt = min(near_over, key=lambda x: (x["walk"], -x["score"]))
            rest = [p for p in picks if p["name"] != alt["name"]]
            picks = ([alt] + rest)[:top]

    # 探索：開啟時，若推薦清單全是去過的店，就換一間「未去過但分數夠接近」的進備選，
    # 避免系統永遠只推同一批。
    if (weights or {}).get("explore", True) and len(picks) >= 2:
        fresh = [x for x in out if x.get("fresh") and not x["over"]]
        if fresh and all((p.get("visits") or 0) > 0 for p in picks):
            best_new = max(fresh, key=lambda x: x["score"])
            if (best_new["score"] >= picks[0]["score"] * 0.75
                    and best_new["name"] != picks[0]["name"]):
                picks = ([picks[0], best_new])[:top]

    seen, unique_coupons = set(), []
    for c in coupon_shops:
        if c["name"] not in seen:
            seen.add(c["name"])
            unique_coupons.append(c)
    return picks, excluded, origin, meal, people, budget, unique_coupons[:5]


# ------------------------------------------------------------------ 接口

@app.get("/api/geocode")
def api_geocode(q: str = ""):
    """把「我在哪」變成座標：先地標詞典，再 OpenStreetMap。"""
    got = geocode(q)
    if not got:
        return {"ok": False, "detail": "找不到這個地點，請試試更完整的名稱，例如「澳門旅遊塔」。"}
    return {"ok": True, **got}


@app.get("/api/geocode/reverse")
def api_reverse(lat: float, lng: float):
    """手機定位給的是座標，換成人看得懂的地名。"""
    got = reverse_geocode(lat, lng)
    if not got:
        return {"ok": False, "detail": "取不到附近地名，仍可用座標計算距離。",
                "lat": lat, "lng": lng}
    return {"ok": True, **got}


def _lan_ips() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127.") and not ip.startswith("169.254."))


@app.get("/api/qr")
def api_qr(url: str):
    """把網址變成 QR Code，手機掃一下就不用打 IP。"""
    import qrcode

    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@app.get("/qr", response_class=HTMLResponse)
def qr_page(request: Request):
    host = request.headers.get("host", "127.0.0.1:8000")
    name = host.split(":")[0]
    is_local = name in ("127.0.0.1", "localhost") or name.startswith(("192.168.", "10.", "172."))
    if is_local:
        port = host.split(":")[-1] if ":" in host else "8000"
        targets = [f"http://127.0.0.1:{port}"] + [f"http://{ip}:{port}" for ip in _lan_ips()]
        note = ("手機要與這台電腦在同一個網絡（同一個 Wi-Fi，或電腦連您手機的熱點）。<br>"
                "<strong>注意：</strong>用 <code>http://IP</code> 開啟時，手機的定位功能會被瀏覽器封鎖；"
                "要用手機定位，請改用 HTTPS 通道（<code>tunnel.ps1</code>）。")
    else:
        targets = [f"https://{host}"]
        note = "這是線上版本，手機掃碼即可開啟（需要網絡）。"
    cards = "".join(
        f'<div style="margin:0 0 22px"><div style="font-size:13px;color:#666">{u}</div>'
        f'<img src="/api/qr?url={urllib.parse.quote(u, safe="")}" width="200" height="200" alt="QR" '
        f'style="border:1px solid #e3ddd4;border-radius:10px;background:#fff;padding:6px"></div>'
        for u in targets
    )
    return HTMLResponse(f"""<!doctype html><html lang="zh-Hant"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>惠食通｜手機掃碼開啟</title></head>
<body style="font-family:'Microsoft JhengHei',sans-serif;max-width:720px;margin:0 auto;padding:18px;background:#faf7f2">
<h1 style="font-size:20px;color:#8a1c1c">用手機掃碼開啟</h1>
<p style="font-size:13px;color:#666;line-height:1.7">{note}</p>
{cards}
<p style="font-size:12px;color:#999">掃不到就把上面的網址直接打在手機瀏覽器。</p>
</body></html>""")


class Msg(BaseModel):
    message: str
    history: list[dict] = []
    need: dict | None = None
    only_coupon: bool = False
    seen: list[str] = []          # 之前推薦過的店名
    weights: dict | None = None   # 前端目前的七條權重
    origin_lat: float | None = None
    origin_lng: float | None = None
    origin_label: str | None = None


@app.get("/")
def index():
    return FileResponse(FRONT)


@app.get("/coupons")
def coupons_page():
    return FileResponse(COUPONS_PAGE)


@app.get("/api/health")
@app.get("/health")
def health(user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    wallet = wallet_of(user, db)
    return {
        "llm": llm.health(),
        "kb": stats(),
        "shops": len(shops()),
        "coupons": len(wallet),
        "logged_in": user is not None,
        "email": user.email if user else None,
        "ocr": os.environ.get("OCR_ENABLED", "1").strip() not in ("0", "false", "False"),
        "now": now_info(),
    }


@app.get("/api/now")
def api_now():
    """伺服器的澳門時間，前端用來校正裝置時鐘。"""
    return now_info()


class VisitIn(BaseModel):
    shop_name: str
    people: int | None = None
    spend: float | None = None


class ReviewIn(BaseModel):
    shop_name: str
    rating: int
    comment: str | None = None


@app.get("/api/llm-test")
def llm_test():
    """檢查模型是否真的連得上（華為雲／Ollama 都用這個驗）。"""
    info = llm.health()
    try:
        reply = llm.chat([{"role": "user", "content": "只回覆兩個字：正常"}],
                         task="chat", temperature=0, timeout=40)
        return {"ok": True, "health": info, "reply": (reply or "")[:200]}
    except Exception as e:
        return {"ok": False, "health": info,
                "error": f"{type(e).__name__}: {str(e)[:400]}"}


@app.get("/api/reminders")
def reminders(
    days: int = 7,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """快將到期的券（預設 7 天內），登入後提示用。"""
    today = date.today()
    rows = db.query(DBCoupon).filter(DBCoupon.user_id == user.id).all()
    items = []
    for c in rows:
        if not c.expiry:
            continue
        try:
            exp = date.fromisoformat(str(c.expiry)[:10])
        except ValueError:
            continue
        left = (exp - today).days
        if 0 <= left <= max(0, min(days, 60)):
            items.append({
                "id": c.id,
                "title": c.title,
                "shop": c.shop,
                "platform": c.platform,
                "value": c.value,
                "type": c.type,
                "expiry": c.expiry,
                "days_left": left,
            })
    items.sort(key=lambda x: x["days_left"])
    return {"days": days, "count": len(items), "items": items}


@app.post("/api/reviews")
def add_review(
    body: ReviewIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """用餐後評分（可略過）。1–5 星，可留一句話。"""
    name = body.shop_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="請提供店名")
    if not 1 <= body.rating <= 5:
        raise HTTPException(status_code=400, detail="評分請填 1 到 5")

    last_visit = (db.query(Visit)
                  .filter(Visit.user_id == user.id, Visit.shop_name == name)
                  .order_by(Visit.id.desc()).first())

    db.add(Review(
        user_id=user.id,
        visit_id=last_visit.id if last_visit else None,
        shop_name=name,
        rating=body.rating,
        comment=(body.comment or "").strip()[:300] or None,
        verified=last_visit is not None,
    ))
    db.commit()

    avg = (db.query(func.avg(Review.rating))
           .filter(Review.shop_name == name).scalar())
    n = db.query(Review).filter(Review.shop_name == name).count()
    return {"ok": True, "shop": name, "count": n,
            "average": round(float(avg), 2) if avg else None}


class WaitIn(BaseModel):
    shop_name: str
    minutes: int


@app.post("/api/waits")
def add_wait(
    body: WaitIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """回報現場排隊時間（分鐘）。只用最近兩小時的回報。"""
    name = body.shop_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="請提供店名")
    if not 0 <= body.minutes <= 180:
        raise HTTPException(status_code=400, detail="分鐘請填 0 到 180")

    db.add(WaitReport(user_id=user.id, shop_name=name, minutes=body.minutes))
    db.commit()

    shop = next((s for s in shops() if s["name"] == name), None)
    reports = waits_of(db).get(name, [])
    est = waitmod.estimate(shop or {"name": name}, now_info(), reports)
    return {"ok": True, "samples": len(reports), "wait": est,
            "text": waitmod.label(est)}


@app.post("/api/visits")
def add_visit(
    body: VisitIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """打卡：記錄一次到訪，用於個人化排序。"""
    name = body.shop_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="請提供店名")
    db.add(Visit(user_id=user.id, shop_name=name,
                 people=body.people, spend=body.spend))
    db.commit()
    counts = visits_of(user, db)
    info = counts.get(name) or {"count": 0}
    return {"ok": True, "times": int(info.get("count", 0))}


@app.post("/api/coupons/read")
async def coupon_read(file: UploadFile = File(...)):
    info = read_coupon(await file.read(), file.content_type or "image/jpeg")
    return {"coupon": info, "need_confirm": True}


@app.post("/api/coupons/confirm")
def coupon_confirm(coupon: dict):
    db = coupons()
    coupon["id"] = f"U{len(db) + 1:03d}"
    db.append(coupon)
    (DATA / "coupons.json").write_text(
        json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "id": coupon["id"], "total": len(db)}


@app.get("/api/coupons")
def coupon_list():
    return {"items": coupons()}


@app.post("/api/chat")
def api_chat(
    m: Msg,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    # 0) 用戶問「這些券是真的嗎」→ 如實說明（這是唯一會提到示範資料的情況）
    if re.search(r"(真|假|模擬|模拟|示範|示范).{0,6}(券|優惠|优惠)|券.{0,6}(真|假)|邊度.*券|從哪.*券", m.message):
        return {
            "answer": ("這些券是示範資料，不是您真實領取的券；"
                       "真實優惠與使用條款請以商戶當日公告為準。\n\n"
                       "系統判斷金額的方法不變：用券面條件與餐廳人均計算，"
                       "所以您換成自己的真實券，結果同樣成立。"),
            "mode": llm.PROVIDER,
            "shops": [],
            "now": now_info(),
            "need": {},
        }
    # 1) 抽取條件：先試模型，失敗或漏欄位就用本機規則補上
    naive = llm.naive_extract(m.message)
    try:
        raw = llm.chat([{"role": "system", "content": EXTRACT_PROMPT},
                        {"role": "user", "content": m.message}],
                       task="extract", temperature=0, max_tokens=300, timeout=45)
        got = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    except Exception:
        got = {}
    if not isinstance(got, dict):
        got = {}

    # 沿用上一輪已確認的條件，新說的條件覆蓋舊的（多輪對話順著下去）
    prev = m.need if isinstance(m.need, dict) else {}
    need = {k: v for k, v in prev.items() if not str(k).startswith("_") and v is not None}
    for k, v in got.items():
        if v not in (None, "", 0, [], {}):
            need[k] = v
    for k, v in naive.items():
        if need.get(k) in (None, "", 0):
            need[k] = v
    # 「今晚」「午餐」這類關鍵詞比模型可靠；模型常亂填時段，所以一律以規則為準。
    need["meal"] = naive.get("meal")

    # 2) 起點：這句明確講了區域 → 用那個；否則用頁面設定的位置；再不然用上一輪的區域
    said_area = got.get("area") or naive.get("area")
    if said_area:
        need["area"] = said_area
        got_area = geocode(str(said_area))
        if got_area:
            need["_origin"] = got_area
    elif m.origin_lat is not None and m.origin_lng is not None:
        label = (m.origin_label or "您的位置").replace("附近", "")
        need["_origin"] = {
            "label": m.origin_label or "您的位置",
            "lat": m.origin_lat, "lng": m.origin_lng,
        }
        # 位置卡已經設定了起點，就等於已知區域，不用再問「你喺邊一區」
        need["area"] = label
    elif need.get("area"):
        got_area = geocode(str(need["area"]))
        if got_area:
            need["_origin"] = got_area

    # 1.5) 真的缺資料才追問：人數一定要；沒有起點也沒有區域才問區域。
    has_place = bool(need.get("_origin")) or bool(need.get("area"))
    must_ask = (not need.get("people")) or (not has_place)
    if must_ask:
        # 只問「必要」的兩項：人數與位置。預算本來就寫「不說也可以」，
        # 不能再拿它來追問，否則使用者答「不知道」就會被無限重問。
        missing = []
        said_dont_know = any(w in m.message for w in ("不知道", "都可以", "隨便", "你決定", "唔知", "無所謂", "沒所謂"))
        asked_before = any("請問" in str(x.get("content", "")) and "幾位" in str(x.get("content", ""))
                           for x in (m.history or []) if isinstance(x, dict))
        if not need.get("people") and not said_dont_know and not asked_before:
            missing.append("幾位用餐")
        if not has_place and not asked_before:
            missing.append("想在哪一區或哪個地標附近（也可以按上面的「用我的位置」）")
        if missing:
            return {
                "answer": "請問" + "、".join(missing) + "？",
                "mode": llm.PROVIDER,
                "need": {k: v for k, v in need.items() if not k.startswith("_")},
                "shops": [],
                "ask": True,
                "suggestions": suggestions(need),
            }
        # 使用者說「不知道」或已經問過一次：用預設值繼續，不再追問
        need["people"] = need.get("people") or 1
        need["budget"] = need.get("budget") or 0

    # 1.6) 使用者指定了想吃的東西（壽司、火鍋）或某一間店名：
    # 有就只在那批裡挑；沒有就老實說沒有，不要推薦無關的店。
    only = None
    named = [s["name"] for s in shops() if len(s["name"]) >= 3 and s["name"] in m.message]
    if named:
        only = {max(named, key=len)}

    # 「每人 100」要換成總預算，但不能重複乘：模型有時已經自己乘好了。
    # 做法是從原句抽出「每人 X」，只有當預算數字剛好等於 X 時才乘人數。
    mm_per = re.search(r"(?:每人|每位|人均|一個人|一人|人均消費)\s*(?:MOP|mop|\$)?\s*(\d+(?:\.\d+)?)",
                       m.message)
    if mm_per:
        try:
            per = float(mm_per.group(1))
            ppl = max(1, int(need.get("people") or 1))
            cur = need.get("budget")
            if not cur or abs(float(cur) - per) < 0.01:
                need["budget"] = round(per * ppl, 2)
            need["_per_person"] = per
        except (TypeError, ValueError):
            pass

    if re.search(r"外賣|外送|外帶|拎走|帶走|takeaway|take-away", m.message):
        need["takeaway"] = True
    elif re.search(r"堂食|到店|坐低|店內|內用", m.message):
        need["takeaway"] = False

    diets = diet.parse(m.message)
    if diets:
        merged = list(need.get("diet") or []) + diets
        need["diet"] = list(dict.fromkeys(merged))
        # 「想吃素」「清真」不是菜式，不要拿去做店名／菜式過濾
        for key in ("cuisine", "keyword"):
            val = str(need.get(key) or "")
            if val and any(w in val for w in ("素", "清真", "回", "豬", "猪")):
                need[key] = None


    want = str(need.get("cuisine") or need.get("keyword") or "").strip()
    dish = expand_dish(m.message + " " + want)
    dish_note = ""
    if dish:
        hit, keyword, label = dish
        # 「沙爹牛肉公仔麵」這種具體菜式，改成找「茶餐廳」這一類店
        if not want or not [s for s in shops() if _shop_matches(s, want)]:
            want = keyword
            mm = re.search(r"(?:想吃|想食|要食|食|吃)\s*([^\s，。！？]{2,14})", m.message)
            disp = mm.group(1) if mm else hit
            dish_note = f"想吃「{disp}」，我以「{label}」這一類幫您找。"
    if want and not only:
        matched = [s for s in shops() if _shop_matches(s, want)]
        if not matched:
            ptx = need.get("_origin")
            items = []
            if ptx:
                items = osm.nearby(ptx["lat"], ptx["lng"], 1500, 8,
                                   exclude={s["name"] for s in shops()},
                                   keywords=[want, dish[2]] if dish else [want])
                ppl_now = max(1, int(need.get("people") or 1))
                items = [n for n in _open_only(items)
                         if capacity.osm_ok(n, ppl_now)]
            return {
                "answer": no_match_answer(want, items, need.get("area"), now_info()["label"]),
                "mode": llm.PROVIDER,
                "suggestions": suggestions(need),
                "shops": [],
                "nearby": items,
                "no_match": want,
                "now": now_info(),
                "need": {k: v for k, v in need.items() if not k.startswith("_")},
            }
        only = {s["name"] for s in matched}

    # 3) 篩選＋計算＋排序（確定性）
    wallet = wallet_of(user, db)
    if isinstance(m.weights, dict) and m.weights:
        weights = m.weights          # 用前端即時權重，避免剛拉完滑桿仍用舊值
    else:
        weights = weights_of(user, db)

    # 「只推薦券包裡的店」：示範時可以只展示真的有券的店
    if m.only_coupon and wallet:
        named_shops = {c["shop"] for c in wallet if c.get("shop")}
        if named_shops:
            only = (only & named_shops) if only else named_shops

    # 「還有其他推薦嗎」→ 排除這次對話已經推薦過的店，避免重複推同一間
    MORE_WORDS = ("其他", "還有", "還有呢", "再推薦", "換一間", "下一間", "別的",
                  "另一間", "再找", "不要這間", "換個")
    asked_more = any(w in m.message for w in MORE_WORDS)
    seen = {x.strip() for x in (m.seen or []) if isinstance(x, str) and x.strip()}
    exclude_names = seen if asked_more else set()

    now = now_info()
    picks, excluded, origin, meal, people, budget, coupon_shops = build(
        need, wallet, weights, visits_of(user, db), now=now, only=only,
        waits=waits_of(db), exclude_names=exclude_names)

    if not picks and exclude_names:
        tried = "、".join(list(seen)[:3])
        return {
            "answer": (
                f"剛才推薦的（{tried}）已經是這區最合適的了，暫時沒有第二間符合條件。\n\n"
                "可以試：① 放寬預算；② 換一個區或說遠一點也可以；③ 告訴我想吃甚麼（粥、麵、壽司）。"
            ),
            "mode": llm.PROVIDER, "shops": [], "nearby": [],
            "now": now, "need": {k: v for k, v in need.items() if not k.startswith("_")},
        }

    if not picks:
        if only and m.only_coupon:
            known = {s["name"] for s in shops()}
            missing = sorted(n for n in only if n not in known)
            if missing:
                return {
                    "answer": (
                        "您的券包有「" + "、".join(missing[:3]) + "」的券，"
                        "但我的 90 間資料庫沒有這幾間的價位與營業時間，"
                        "算不出實付與人均，所以不會硬推。\n\n"
                        "可以：① 上傳這幾間店的資料（人均、營業時間）；"
                        "② 或者把「只推薦券包裡的店」關掉，我用資料庫的店幫您配券；"
                        "③ 或上傳其他店（例如黃枝記、誠昌飯店）的券。"
                    ),
                    "mode": llm.PROVIDER, "shops": [], "now": now_info(),
                    "need": {k: v for k, v in need.items() if not k.startswith("_")},
                }
        if only:
            name0 = max(only, key=len)
            shop0 = next((s for s in shops() if s["name"] == name0), None)
            reason = next((r for n, r in excluded if n == name0), "現在不符合您的條件")
            detail = ""
            if shop0:
                detail = f"（營業時間 {shop0.get('open', '?')}-{shop0.get('close', '?')}"
                if shop0.get("rest"):
                    days = "".join("一二三四五六日"[d] for d in shop0["rest"])
                    detail += f"，週{days}休息"
                detail += "）"
            ptx = need.get("_origin")
            items = []
            if ptx:
                items = osm.nearby(ptx["lat"], ptx["lng"], 600, 5,
                                   exclude={s["name"] for s in shops()})
                items = _open_only(items)
            return {
                "answer": no_match_answer(name0, items, need.get("area"),
                                          now_info()["label"], reason=reason, detail=detail),
                "mode": llm.PROVIDER, "shops": [], "nearby": items,
                "now": now_info(),
                "need": {k: v for k, v in need.items() if not k.startswith("_")},
            }
        return {"answer": "我手上的資料沒有符合條件的餐廳，建議放寬預算或改為附近其他區域。",
                "mode": llm.PROVIDER, "shops": [], "now": now,
                "suggestions": suggestions(need),
                "need": {k: v for k, v in need.items() if not k.startswith("_")}}

    # 3.5) 沒有券、全部超預算、或首選很遠時，順便問地圖「這附近還有甚麼吃的」
    pt_now = need.get("_origin")
    nearby_list: list[dict] = []
    cuisine_label = ""
    need_nearby = (
        not coupon_shops
        or all(p["over"] for p in picks)
        or (picks and picks[0]["walk"] is not None and picks[0]["walk"] > 6)
        or (picks and picks[0].get("net", 0) < 0 and (picks[0].get("save") or 0) > 0)
    )
    # 只要有起點就查一次附近（結果會快取兩小時），
    # 否則「你身邊的餐廳」在有券的情況下永遠是空的。
    if pt_now:
        # 只有在使用者說「還有其他」時才排除看過的店；
        # 否則每次提問都會把附近餐廳越篩越少，最後變成「500 米內我認得的店不多」。
        known = {s["name"] for s in shops()} | exclude_names
        nearby_list = osm.nearby(pt_now["lat"], pt_now["lng"], 600, 15, exclude=known)
        nearby_list = [n for n in _open_only(nearby_list)
                       if capacity.osm_ok(n, people)]

        # 使用者明確講了菜式（例如「想食印度菜」）：另外找同一菜式的店，
        # 不受 600 米與 8 間上限限制，再把結果放到附近清單最前面。
        CUISINE_WORDS = (("印度", "印度菜"), ("咖喱", "咖喱"), ("泰國", "泰國菜"),
                         ("日本", "日本菜"), ("葡國", "葡國菜"), ("火鍋", "火鍋"),
                         ("點心", "點心"), ("素食", "素食"))
        for term, label in CUISINE_WORDS:
            if term in m.message:
                cuisine_list = osm.nearby_cuisine(pt_now["lat"], pt_now["lng"], term, 2500, 4)
                if cuisine_list:
                    names = {c["name"] for c in cuisine_list}
                    nearby_list = cuisine_list + [n for n in nearby_list if n["name"] not in names]
                    cuisine_label = label
                break

    # 午市／晚市不要把咖啡店、餅店當成正餐選擇
    if meal in ("lunch", "dinner") and nearby_list:
        DRINK = {"cafe", "bakery", "ice_cream", "beverages"}
        filtered = [n for n in nearby_list
                    if n.get("type") not in DRINK
                    and "星巴克" not in n["name"] and "Starbucks" not in n["name"]]
        if filtered:
            nearby_list = filtered

    # 4) 生成文字：一律用固定模板，金額與店名不會被模型改寫。
    #    模型只負責聽懂條件（抽取），這也是「核心功能用華為雲」的部分。
    #    想讓模型自己寫回覆，可設 ANSWER_BY_MODEL=1（預設不建議）。
    if os.environ.get("ANSWER_BY_MODEL", "0") == "1":
        ctx = render(search(m.message + " " + json.dumps(need, ensure_ascii=False)))
        facts = []
        for p in picks:
            item = {
                "店": p["name"], "區域": p["area"], "實付": p["pay"],
                "節省": p["save"], "人均": p["perPerson"],
                "優惠": p["coupon_text"] or "無可用券，按原價",
                "注意": p["note"],
            }
            if p["walk"] is not None:
                item["距離"] = f"{p['mode']}約 {p['walk']} 分鐘"
            facts.append(item)
        if nearby_list:
            facts.append({"周邊其他餐廳（無券）": [
                {"店": n["name"], "步行": n["walk"], "菜系": n["cuisine"]}
                for n in nearby_list[:5]
            ]})
        sys = (ANSWER_PROMPT
               + "\n\n# 檢索到的資料\n" + ctx
               + "\n\n# 計算結果（必須原樣使用，不可重算）\n"
               + json.dumps(facts, ensure_ascii=False))
        try:
            answer = llm.chat([{"role": "system", "content": sys},
                               *m.history[-6:],
                               {"role": "user", "content": m.message}],
                              max_tokens=400, timeout=60)
        except Exception:
            answer = fallback_answer(picks, budget, people, coupon_shops, origin,
                                     now_label=None if need.get("meal") else now["label"],
                                     nearby=nearby_list, excluded=excluded,
                                     takeaway=bool(need.get("takeaway")),
                                     booking=capacity.booking_note(people),
                                     diet_note=diet.note(need.get("diet") or []),
                                     cuisine_label=cuisine_label)
    else:
        answer = fallback_answer(picks, budget, people, coupon_shops, origin,
                                 now_label=None if need.get("meal") else now["label"],
                                 nearby=nearby_list, excluded=excluded,
                                 takeaway=bool(need.get("takeaway")),
                                 booking=capacity.booking_note(people),
                                 diet_note=diet.note(need.get("diet") or []),
                                 cuisine_label=cuisine_label)
    # 若使用者講的是「每人 X」，在回覆開頭寫明換算，避免被誤會成總預算
    prefix = []
    per = need.get("_per_person")
    if per and budget and answer:
        per_txt = int(per) if float(per) == int(per) else per
        prefix.append(f"預算按每人 MOP {per_txt} × {people} 人 = MOP {int(budget)} 計算。")
    if dish_note:
        prefix.append(dish_note)
    if prefix and answer:
        answer = "\n".join(prefix) + "\n\n" + answer

    pt = need.get("_origin")
    return {
        "answer": answer,
        "mode": llm.PROVIDER,
        "now": now,
        "nearby": nearby_list,
        "suggestions": suggestions(need, picks),
        "nearby_google": (("https://www.google.com/maps/search/restaurant/"
                           f"@{pt['lat']},{pt['lng']},17z") if pt else None),
        "need": {k: v for k, v in need.items() if not k.startswith("_")},
        "origin": ({
            "label": pt["label"], "lat": pt["lat"], "lng": pt["lng"],
        } if pt else None),
        "meal": meal,
        "wallet": len(wallet),
        "weights": weights,
        "shops": [{
            "name": p["name"], "area": p["area"], "pay": p["pay"],
            "save": p["save"], "net": p.get("net"), "perPerson": p["perPerson"],
            "visits": p.get("visits"), "fresh": p.get("fresh"),
            "walk": p["walk"], "mode": p["mode"], "times": p["times"],
            "wait": p.get("wait_text"),
            "coord_source": p["coord_source"],
            "coupon": p["coupon_text"], "google": p["google"], "amap": p["amap"],
            "wheelchair": p["shop"].get("wheelchair"),
            "stairs_only": bool(p["shop"].get("stairs_only")),
            "links": p["links"], "map": p["map"],
        } for p in picks],
    }
