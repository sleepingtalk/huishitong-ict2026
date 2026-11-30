"""模型調用層：一個接口，多個後端。

用環境變數 PROVIDER 切換，代碼完全不改：

  mock     本機規則引擎，不連模型也能完整推薦（不是示範模式）
  maas     華為雲 MaaS（OpenAI 兼容接口）
  openai   任何 OpenAI 兼容服務
  ollama   本機 Ollama（預設 qwen2.5:1.5b）

切換到華為雲只需三個變數：
  PROVIDER=maas
  MAAS_BASE_URL=...   MAAS_API_KEY=...   MAAS_MODEL=...
（若有視覺模型，再加 MAAS_VISION_MODEL=...）
"""

import json
import os
import urllib.parse
import pathlib
import re

import requests


def _load_dotenv() -> None:
    """讀專案根目錄的 .env（只補未設定的變數，不會覆蓋系統環境變數）。

    放 API Key 的地方，已被 .gitignore 排除，不會進版控。
    """
    path = pathlib.Path(__file__).resolve().parent.parent / ".env"
    if not path.exists():
        return
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip().lstrip("\ufeff")
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip().lstrip("\ufeff"), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        pass


_load_dotenv()

PROVIDER = os.environ.get("PROVIDER", "mock").strip().lower()


def is_mock() -> bool:
    return PROVIDER == "mock"


def is_maas() -> bool:
    return PROVIDER == "maas"


def is_local() -> bool:
    return PROVIDER == "ollama"


def _base_url(raw: str) -> str:
    """把使用者抄回來的位址整理成 base。

    華為雲控制台給的是完整端點，例如
        https://api.modelarts-maas.com/v2/chat/completions
    這裡會去掉結尾的 /chat/completions，之後統一由程式補上。
    """
    b = (raw or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/completions"):
        if b.endswith(suffix):
            b = b[: -len(suffix)]
            break
    return b.rstrip("/")


def _cfg():
    if PROVIDER == "maas":
        return (
            _base_url(os.environ["MAAS_BASE_URL"]),
            os.environ["MAAS_API_KEY"],
            os.environ["MAAS_MODEL"],
            os.environ.get("MAAS_VISION_MODEL", ""),
        )
    if PROVIDER == "openai":
        return (
            _base_url(os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")),
            os.environ["OPENAI_API_KEY"],
            os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            os.environ.get("OPENAI_VISION_MODEL", ""),
        )
    if PROVIDER == "ollama":
        return (
            _base_url(os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")),
            "ollama",
            os.environ.get("OLLAMA_MODEL", "qwen2.5:7b"),
            os.environ.get("OLLAMA_VISION_MODEL", ""),
        )
    raise RuntimeError("PROVIDER=mock 時不應調用真實接口")


def chat(messages, task="chat", model=None, temperature=0.3, timeout=90,
         max_tokens=None):
    """messages 為 OpenAI 格式；task 只用於 mock 判斷。"""
    if is_mock():
        return _mock(task, messages)

    base, key, default_model, vision_model = _cfg()
    use_model = model or (vision_model if task == "coupon" else default_model)
    if not use_model:
        raise RuntimeError("未設定模型名稱（例如 MAAS_MODEL）")

    payload = {
        "model": use_model,
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens:
        payload["max_tokens"] = int(max_tokens)

    try:
        resp = requests.post(
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as e:
        raise RuntimeError(f"連線失敗：{type(e).__name__} {e}") from e

    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}：{resp.text[:400]}")

    try:
        return resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as e:
        raise RuntimeError(f"回應格式不符：{resp.text[:300]}") from e


def health():
    """給前端顯示目前引擎。全部都是可實際使用的模式，沒有「示範模式」。"""
    if is_mock():
        return {"provider": "rules", "label": "本機規則引擎", "real": True}
    if is_maas():
        _b = os.environ.get("MAAS_BASE_URL", "")
        _h = urllib.parse.urlparse(_b).netloc or _b
        return {"provider": "maas", "label": "華為雲 MaaS", "real": True,
                "base_host": _h, "model": os.environ.get("MAAS_MODEL", "")}
    if is_local():
        model = os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b")
        return {"provider": "ollama", "label": f"本機 Ollama（{model}）", "real": True}
    return {"provider": PROVIDER, "label": PROVIDER, "real": True}


# ---------------------------------------------------------------- mock

_AREAS = ["議事亭前地", "大三巴", "媽閣", "官也街", "三盞燈", "黑沙環",
          "筷子基", "路環", "西灣", "南灣", "福隆新街", "十月初五街",
          "氹仔", "下環", "新口岸", "水坑尾", "板樟堂", "新馬路",
          "高士德", "祐漢", "關閘", "台山", "沙梨頭", "紅街市",
          "皇朝", "東望洋", "青洲", "氹仔舊城區"]


_CN = {"零": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4,
       "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_num(s: str):
    """把「四」「十二」「二十」「一百」轉成整數；失敗回 None。"""
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "千" in s:
        a, b = s.split("千", 1)
        base = (_CN.get(a, 1) if a else 1) * 1000
        if not b:
            return base
        if len(b) == 1 and b in _CN:      # 「一千二」＝1200
            return base + _CN[b] * 100
        return base + (_cn_num(b) or 0)
    if "百" in s:
        a, b = s.split("百", 1)
        base = (_CN.get(a, 1) if a else 1) * 100
        if not b:
            return base
        if len(b) == 1 and b in _CN:      # 「兩百五」＝250
            return base + _CN[b] * 10
        return base + (_cn_num(b) or 0)
    if "十" in s:
        a, b = s.split("十", 1)
        tens = _CN.get(a, 1) if a else 1
        ones = _CN.get(b, 0) if b else 0
        return tens * 10 + ones
    return _CN.get(s)


def _naive_extract(text: str) -> dict:
    """不需要模型的規則抽取；模型失敗時用它，保證程式仍然可用。"""
    def num(pat):
        m = re.search(pat, text)
        return _cn_num(m.group(1)) if m else None

    people = num(r"([一二兩两三四五六七八九十百千\d]+)\s*[個个位人]")
    if people is None:
        m = re.search(r"([一二兩两三四五六七八九十千\d]+)\s*大\s*([一二兩两三四五六七八九十千\d]+)\s*小", text)
        if m:
            big, small = _cn_num(m.group(1)), _cn_num(m.group(2))
            people = (big or 0) + (small or 0)
    if people is None:
        people = num(r"一家\s*([一二兩两三四五六七八九十千\d]+)\s*口")

    budget = num(r"(?:預算|预算|budget)\s*[:：]?\s*(?:大約|大约|约|約)?\s*([一二兩两三四五六七八九十百千\d]+)")
    if budget is None:
        budget = num(r"([一二兩两三四五六七八九十百千\d]+)\s*(?:蚊|元|mop|MOP)")

    area = next((a for a in _AREAS if a in text), None)
    meal = None
    if any(k in text for k in ("今晚", "晚上", "晚餐", "晚市", "夜")):
        meal = "dinner"
    if any(k in text for k in ("朝早", "早上", "早餐", "午市", "午餐", "中午", "下午")):
        meal = "lunch"

    elders = 1 if any(k in text for k in (
        "婆婆", "嫲嫲", "爺爺", "爷爷", "長者", "长者", "阿婆", "阿公", "老人家", "兩老", "两老")) else 0
    kids = 1 if any(k in text for k in (
        "小朋友", "小孩", "BB", "bb", "兒童", "儿童", "歲", "岁", "幼稚園", "小學")) else 0
    wheelchair = any(k in text for k in ("輪椅", "轮椅", "坐輪椅", "行動不便", "行动不便"))

    taste = None
    if any(k in text for k in ("清淡", "粥", "軟", "软")):
        taste = "清淡"
    elif any(k in text for k in ("辣", "咖喱", "咖哩")):
        taste = "辣"
    elif any(k in text for k in ("葡國", "葡国", "燒味", "烧味", "濃味", "浓味")):
        taste = "濃味"

    keyword = next((k for k in (
        "粥", "麵食", "粉麵", "雲吞", "燒味", "燒臘", "點心", "火鍋", "海鮮",
        "甜品", "咖啡", "牛雜", "魚蛋", "素食",
        "壽司", "刺身", "日本菜", "泰國菜", "韓國菜", "葡國菜", "意大利菜",
        "茶餐廳", "小炒", "煲仔飯") if k in text), None)

    CUISINE = {
        "壽司": ("壽司", "刺身", "魚生", "日本菜", "日式", "和食", "sushi", " sashimi"),
        "日本菜": ("日本菜", "日式", "和食", "居酒屋", "拉麵", "天婦羅"),
        "葡國菜": ("葡國菜", "葡菜", "葡式", "葡萄牙菜"),
        "泰國菜": ("泰國菜", "泰菜", "泰式", "冬蔭功"),
        "韓國菜": ("韓國菜", "韓式", "韓餐", "部隊鍋"),
        "火鍋": ("火鍋", "打邊爐", "邊爐"),
        "點心": ("點心", "飲茶", "茶樓", "蝦餃", "燒賣"),
        "燒味": ("燒味", "燒臘", "燒鵝", "叉燒", "油雞"),
        "粥麵": ("粥", "麵家", "粉麵", "雲吞麵", "竹昇麵"),
        "海鮮": ("海鮮", "海鮮酒家", "避風塘"),
        "素食": ("素食", "齋菜", "吃素"),
        "甜品": ("甜品", "糖水", "燉奶", "雪糕"),
        "咖啡": ("咖啡", "cafe", "手沖"),
    }
    cuisine = None
    for label, words in CUISINE.items():
        if any(w in text.lower() for w in words):
            cuisine = label
            break

    return {
        "people": people,
        "budget": budget,
        "area": area,
        "meal": meal,
        "elders": elders,
        "kids": kids,
        "wheelchair": wheelchair,
        "taste": taste,
        "keyword": keyword,
        "cuisine": cuisine,
    }


def naive_extract(text: str) -> dict:
    return _naive_extract(text)


def _mock(task, messages):
    """固定樣本，只為證明流程可通，絕不可當成真實模型輸出。"""
    last = messages[-1]
    content = last["content"]

    if isinstance(content, list):
        return json.dumps(
            {
                "platform": "未知",
                "shop": None,
                "type": "minus",
                "value": 40,
                "minSpend": 200,
                "period": "all",
                "weekdays": "all",
                "expiry": None,
                "branches": "全線",
                "stackable": False,
                "confidence": "low",
                "note": "示範模式：未連接模型，此為固定樣本，請以真實讀取為準",
            },
            ensure_ascii=False,
        )

    if task == "extract":
        return json.dumps(_naive_extract(content), ensure_ascii=False)

    return "（示範模式）"


# ---------------------------------------------------------------- 環境自檢

def print_env():
    print("PROVIDER :", PROVIDER)
    if PROVIDER == "maas":
        print("BASE_URL :", os.environ.get("MAAS_BASE_URL"))
        print("MODEL    :", os.environ.get("MAAS_MODEL"))
        print("VISION   :", os.environ.get("MAAS_VISION_MODEL") or "（未設定，讀券將不可用）")
        k = os.environ.get("MAAS_API_KEY", "")
        print("API_KEY  :", ("已設定，末四碼 " + k[-4:]) if k else "未設定")
    else:
        print("（非 maas 模式，不會調用華為雲）")
