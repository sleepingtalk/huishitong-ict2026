# -*- coding: utf-8 -*-
"""判斷 OpenStreetMap 的 opening_hours 字串「此刻是否營業」。

只支援常見寫法，看不懂就回 None（表示未知，不要當成關門）：
    Mo-Su 07:00-19:00
    Tu-Su 18:00-03:00          （跨午夜）
    Mo-Su 12:00-15:00, 18:00-23:00
    Sa,Su 10:00-22:00
    24/7
"""

import re

DAY_INDEX = {"mo": 0, "tu": 1, "we": 2, "th": 3, "fr": 4, "sa": 5, "su": 6}
DAY_RE = re.compile(r"([A-Za-z]{2})(?:\s*-\s*([A-Za-z]{2}))?")


def _days(spec: str) -> set[int] | None:
    """把 'Mo-Fr' / 'Sa,Su' / 'Tu-Su' 轉成 {0..6}；看不懂回 None。"""
    out: set[int] = set()
    for part in spec.split(","):
        m = DAY_RE.fullmatch(part.strip())
        if not m:
            return None
        a = DAY_INDEX.get(m.group(1).lower())
        b = DAY_INDEX.get(m.group(2).lower()) if m.group(2) else a
        if a is None or b is None:
            return None
        if a <= b:
            out.update(range(a, b + 1))
        else:                      # 例如 Fr-Mo
            out.update(list(range(a, 7)) + list(range(0, b + 1)))
    return out or None


def open_now(hours: str | None, weekday: int, minutes: int) -> bool | None:
    """weekday: 0=星期一；minutes: 當日 0 時起算的分鐘。

    回傳 True 營業中、False 已關門、None 無法判斷（例如沒有營業時間）。
    """
    if not hours:
        return None
    text = hours.strip()
    if not text:
        return None

    low = text.lower()
    if low in ("24/7", "24/7 open"):
        return True
    if low in ("off", "closed"):
        return False

    found_any_rule = False
    for rule in text.split(";"):
        rule = rule.strip()
        if not rule:
            continue
        m = re.match(r"^([A-Za-z,\s\-]+?)\s+([0-9].*)$", rule)
        if not m:
            continue
        days = _days(m.group(1))
        if days is None:
            continue
        found_any_rule = True
        for seg in m.group(2).split(","):
            seg = seg.strip()
            if seg.lower() == "off":
                continue
            t = re.match(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$", seg)
            if not t:
                continue
            start = int(t.group(1)) * 60 + int(t.group(2))
            end = int(t.group(3)) * 60 + int(t.group(4))
            if start == end:
                continue
            if end > start:
                if weekday in days and start <= minutes < end:
                    return True
            else:                          # 跨午夜，例如 18:00-03:00
                if weekday in days and minutes >= start:
                    return True
                prev = (weekday - 1) % 7
                if prev in days and minutes < end:
                    return True

    return False if found_any_rule else None
