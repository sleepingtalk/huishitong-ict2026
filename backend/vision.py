"""讀券：圖片 → 結構化 JSON。

本機 Ollama 用原生 /api/chat（支援 images），
雲端 MaaS/OpenAI 用 OpenAI 兼容的 image_url。
"""

import base64
import json
import os

import requests

from . import llm
from .prompt import COUPON_PROMPT


def _ollama_base() -> str:
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return base


def _read_with_ollama(image_bytes: bytes) -> str:
    model = os.environ.get("OLLAMA_VISION_MODEL", "")
    if not model:
        raise RuntimeError("未設定 OLLAMA_VISION_MODEL")
    b64 = base64.b64encode(image_bytes).decode()
    r = requests.post(
        f"{_ollama_base()}/api/chat",
        json={
            "model": model,
            "messages": [{
                "role": "user",
                "content": COUPON_PROMPT,
                "images": [b64],
            }],
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=300,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def _read_with_openai(image_bytes: bytes, mime: str) -> str:
    b64 = base64.b64encode(image_bytes).decode()
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": COUPON_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ],
    }]
    return llm.chat(messages, task="coupon", temperature=0, timeout=300)


def _fence_strip(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        if raw.endswith("```"):
            raw = raw[:-3]
    return raw


def _normalise(c: dict) -> dict:
    if not isinstance(c, dict):
        return {}
    ctype = str(c.get("type") or "").lower()
    try:
        value = float(c.get("value"))
    except Exception:
        value = 0.0
    try:
        min_spend = float(c.get("minSpend") or 0)
    except Exception:
        min_spend = 0.0

    # 滿減券的減免金額一定大於 1；折扣一定小於 1。
    if ctype == "discount" and value > 1:
        ctype = "minus"
    if ctype not in ("minus", "discount"):
        ctype = "unknown"

    shop = c.get("shop")
    if isinstance(shop, str):
        shop = shop.strip()
        if not shop or any(k in shop for k in (
            "滿減券", "满减券", "平台券", "優惠券", "优惠券", "全線", "全線通用",
            "指定商戶", "指定商户", "指定商家", "平台通用", "通用券",
        )):
            shop = None
    else:
        shop = None

    expiry = c.get("expiry")
    if isinstance(expiry, str):
        expiry = expiry.replace("/", "-")
        expiry = expiry[:10] if len(expiry) >= 10 else expiry
    else:
        expiry = None

    stackable = c.get("stackable")
    if stackable not in (True, False, None):
        stackable = None
    if stackable is True:
        stackable = None   # 模型常把「未寫明」猜成可疊加；交給使用者確認

    confidence = c.get("confidence")
    if confidence not in ("high", "medium", "low"):
        confidence = "low"

    note = c.get("note")
    if note in ("無", "无", "none", "None"):
        note = ""

    platform = c.get("platform") or "未知"
    if isinstance(platform, str) and "|" in platform:
        platform = platform.split("|")[0].strip() or "未知"

    title = c.get("title")
    if isinstance(title, str):
        title = title.strip()
        if title in ("", "無", "无", "null", "None"):
            title = None
        else:
            title = title[:140]
    else:
        title = None

    return {
        "title": title,
        "platform": platform,
        "shop": shop,
        "type": ctype,
        "value": value,
        "minSpend": min_spend,
        "period": c.get("period") or "all",
        "weekdays": c.get("weekdays") or "all",
        "expiry": expiry,
        "branches": c.get("branches") or "全線",
        "stackable": stackable,
        "confidence": confidence,
        "note": note or "",
    }


def read_coupon(image_bytes, mime="image/jpeg", engine="auto", known_shops=None):
    """讀券。

    engine：
        "rapid" 只用文字辨識（約 2 秒，可一次讀多張）
        "llm"   只用視覺模型（慢，但對複雜版面較準）
        "auto"  先文字辨識，讀不到任何券才改用視覺模型
    """
    known_shops = known_shops or []

    if engine in ("auto", "rapid"):
        try:
            from .ocr import rapid_read

            out = rapid_read(image_bytes, known_shops)
            if out.get("coupons"):
                out["method"] = "rapidocr"
                out["coupon"] = out["coupons"][0]
                out["confidence"] = out["coupons"][0].get("confidence", "low")
                return out
            if engine == "rapid":
                return {
                    "error": out.get("error", "讀不到券"),
                    "coupons": [],
                    "method": "rapidocr",
                    "note": "圖裡找不到券的文字。可改用視覺模型，或手動輸入。",
                }
        except Exception as exc:  # 缺套件、模型損壞等
            if engine == "rapid":
                return {
                    "error": "文字辨識不可用",
                    "coupons": [],
                    "method": "rapidocr",
                    "note": f"{type(exc).__name__}：請改用視覺模型或手動輸入。",
                }

    return _read_with_model(image_bytes, mime)


def _read_with_model(image_bytes, mime="image/jpeg"):
    raw = None
    try:
        if llm.is_local() and os.environ.get("OLLAMA_VISION_MODEL"):
            raw = _read_with_ollama(image_bytes)
        else:
            raw = _read_with_openai(image_bytes, mime)
    except Exception:
        return {
            "error": "無法讀取",
            "coupons": [],
            "confidence": "low",
            "note": "目前模型無法讀圖，請用下方手動輸入，或確認視覺模型已啟動。",
        }

    text = _fence_strip(raw or "")
    data = None
    candidates = [text]
    if "[" in text and "]" in text:
        candidates.append(text[text.find("["): text.rfind("]") + 1])
    if "{" in text and "}" in text:
        candidates.append(text[text.find("{"): text.rfind("}") + 1])
    for s in candidates:
        try:
            data = json.loads(s)
            break
        except Exception:
            continue

    if data is None:
        return {"error": "格式錯誤", "confidence": "low",
                "note": "模型回覆不是有效 JSON，請改為手動輸入"}

    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("coupons")
        if not isinstance(items, list):
            items = [data]
    else:
        items = []

    coupons = [n for n in (_normalise(c) for c in items if isinstance(c, dict)) if n]

    if not coupons:
        return {"error": "無法讀取", "confidence": "low", "note": "請改為手動輸入"}

    return {
        "coupons": coupons,
        "coupon": coupons[0],
        "confidence": coupons[0].get("confidence", "low"),
        "method": "llm",
    }
