"""把題目一餐廳總庫裡的 34 間商戶優惠，建成示範用的券，加入指定帳號的券庫。

注意：
- 這些是競賽資料庫記錄的優惠內容，屬示範資料；真實優惠仍以商戶公告為準。
- 只建立資料完整的項目（「第二球半價」「買二送一」這類無法換算成整單折扣的會跳過）。
- 已存在的同店同類型券不會重複加入。
"""

import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOPS = json.loads((ROOT / "data" / "shops.json").read_text(encoding="utf-8"))
DB = ROOT / "data" / "app.db"
TARGET_EMAIL = sys.argv[1] if len(sys.argv) > 1 else "demo@example.com"
EXPIRY = "2026-12-31"


def parse(hint: str):
    """回傳 dict 或 None（無法換算就 None）。"""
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
                "minSpend": float(m.group(1)), "period": period,
                "weekdays": weekdays, "raw": text}

    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*折", text)
    if m:
        try:
            raw_value = float(m.group(1))
        except ValueError:
            return None
        if raw_value > 10:
            value = raw_value / 100
        elif raw_value >= 1:
            value = raw_value / 10
        else:
            value = raw_value
        if not 0 < value < 1:
            return None
        ms = re.search(r"最低消費\s*MOP\s*(\d+)", text)
        return {"type": "discount", "value": round(value, 3),
                "minSpend": float(ms.group(1)) if ms else 0.0,
                "period": period, "weekdays": weekdays, "raw": text}

    return None


def main():
    conn = sqlite3.connect(DB, timeout=20)
    conn.execute("PRAGMA busy_timeout=20000")
    row = conn.execute("SELECT id FROM users WHERE email = ?", (TARGET_EMAIL,)).fetchone()
    if not row:
        print("找不到帳號", TARGET_EMAIL)
        return
    uid = row[0]

    existing = {
        (r[0], r[1], r[2])
        for r in conn.execute(
            "SELECT shop, type, value FROM coupons WHERE user_id = ?", (uid,))
    }

    added, skipped, dup = [], [], []
    now = datetime.utcnow().isoformat(sep=" ")

    for s in SHOPS:
        hint = s.get("coupon_hint", "")
        if not hint.startswith("有"):
            continue
        parsed = parse(hint)
        if not parsed:
            skipped.append((s["name"], hint.replace("有｜", "")))
            continue
        key = (s["name"], parsed["type"], parsed["value"])
        if key in existing:
            dup.append(s["name"])
            continue

        title = f"{s['name']}優惠券"[:140]
        conn.execute(
            """INSERT INTO coupons
               (user_id, upload_id, title, platform, shop, type, value, min_spend,
                period, weekdays, expiry, branches, stackable, confidence, note, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (uid, None, title, "商戶優惠", s["name"], parsed["type"], parsed["value"],
             parsed["minSpend"], parsed["period"], parsed["weekdays"], EXPIRY,
             "全線", None, "high",
             f"示範資料｜來源：題目一餐廳總庫｜原文：{parsed['raw'][:60]}", now),
        )
        added.append((s["name"], parsed["type"], parsed["value"],
                      parsed["minSpend"], parsed["period"], parsed["weekdays"]))

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM coupons WHERE user_id = ?", (uid,)).fetchone()[0]

    print(f"新增 {len(added)} 張；帳號現有 {total} 張")
    for a in added:
        print(f"  {a[0]:18} {a[1]:8} {a[2]:>6} 滿{a[3]:>5} {a[4]:6} {a[5]}")
    if dup:
        print("已存在略過：", "、".join(dup))
    if skipped:
        print("無法換算（未加入）：")
        for n, h in skipped:
            print(f"  {n}：{h}")


if __name__ == "__main__":
    main()
