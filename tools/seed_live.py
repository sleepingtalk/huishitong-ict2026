"""把本機的示範券（由餐廳總庫轉出來那 30 張）複製到線上版。

用法（部署完成後）：
    python tools/seed_live.py https://你的服務.onrender.com 你的Email 你的密碼

它會：
1. 登入（沒有帳號就自動註冊）
2. 讀 data/shops.json 的優惠記錄，逐張 POST 到線上券包
3. 已存在的（同店、同類型、同數值）會跳過

不需要安裝 PostgreSQL 驅動，全部走網站 API。
"""

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def request(base, path, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def parse(hint: str):
    text = hint.replace("有｜", "").strip()
    period = "all"
    if any(k in text for k in ("午市", "早餐", "11:00 前", "12:00 前")):
        period = "lunch"
    elif "晚市" in text or "18:00 後" in text:
        period = "dinner"

    weekdays = "all"
    if "星期一至五" in text or "平日" in text:
        weekdays = "weekday"
    elif "星期一至四" in text:
        weekdays = "mon_thu"
    elif "週末" in text and "不可用" not in text:
        weekdays = "weekend"

    m = re.search(r"滿\s*MOP\s*(\d+)\s*減\s*MOP\s*(\d+)", text)
    if m:
        return {"type": "minus", "value": float(m.group(2)),
                "minSpend": float(m.group(1)), "period": period, "weekdays": weekdays}

    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*折", text)
    if m:
        raw = float(m.group(1))
        value = raw / 100 if raw > 10 else raw / 10
        if not 0 < value < 1:
            return None
        ms = re.search(r"最低消費\s*MOP\s*(\d+)", text)
        return {"type": "discount", "value": round(value, 3),
                "minSpend": float(ms.group(1)) if ms else 0.0,
                "period": period, "weekdays": weekdays}
    return None


def main():
    args = sys.argv[1:]
    if len(args) >= 3:
        base, email, password = args[0].rstrip("/"), args[1], args[2]
    else:
        print("=== 把示範券加入線上帳號 ===")
        print("直接按 Enter 用預設網址。")
        url = input("網站網址（預設 https://huishitong.onrender.com）: ").strip()
        base = (url or "https://huishitong.onrender.com").rstrip("/")
        email = input("Email: ").strip()
        import getpass

        password = getpass.getpass("密碼（輸入時不顯示）: ")
        if not email or not password:
            print("Email 或密碼不可留空。")
            return

    try:
        token = request(base, "/api/auth/login", "POST",
                        {"email": email, "password": password})["token"]
        print("已登入：", email)
    except urllib.error.HTTPError:
        reg = request(base, "/api/auth/register", "POST",
                      {"email": email, "password": password})
        token = reg["token"]
        print("已註冊：", email, "｜復原碼：", reg.get("recovery_code"))

    existing = {(c.get("shop"), c.get("type"), c.get("value"))
                for c in request(base, "/api/coupons", token=token)["items"]}

    shops = json.loads((ROOT / "data" / "shops.json").read_text(encoding="utf-8"))
    added = skipped = failed = 0

    for s in shops:
        hint = s.get("coupon_hint", "")
        if not hint.startswith("有"):
            continue
        parsed = parse(hint)
        if not parsed:
            continue
        key = (s["name"], parsed["type"], parsed["value"])
        if key in existing:
            skipped += 1
            continue
        try:
            request(base, "/api/coupons", "POST", {
                "title": f"{s['name']}優惠券"[:140],
                "platform": "商戶優惠",
                "shop": s["name"],
                "type": parsed["type"],
                "value": parsed["value"],
                "minSpend": parsed["minSpend"],
                "period": parsed["period"],
                "weekdays": parsed["weekdays"],
                "expiry": "2026-12-31",
                "branches": "全線",
                "confidence": "high",
                "note": "示範資料｜來源：題目一餐廳總庫",
            }, token)
            added += 1
        except Exception as e:
            failed += 1
            print("  失敗：", s["name"], e)

    print(f"完成：新增 {added} 張、已存在 {skipped} 張、失敗 {failed} 張")


if __name__ == "__main__":
    main()
