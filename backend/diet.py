"""飲食禁忌：清真、不吃豬肉、素食、常見過敏。

資料庫沒有清真認證、菜單或過敏原標記，所以這裡只做兩件事：
1. 把明顯以豬肉為主的店剔除（燒臘、豬扒、肉乾、臘味等）；
2. 其餘如實說明「未經核實，建議先致電」，不假裝有清真認證或素食菜單。
"""

HALAL_HINTS = ("清真", "回族", "回教", "穆斯林", "halal")
NO_PORK_HINTS = ("不吃豬", "唔食豬", "戒豬", "豬肉", "猪肉", "唔食猪", "不吃猪")
VEG_HINTS = ("素食", "吃素", "食素", "全素", "vegan", "vegetarian")

ALLERGY_WORDS = {
    "海鮮": ("海鮮過敏", "海鮮敏感", "蝦敏感", "蝦過敏", "蟹敏感", "蟹過敏", "貝類過敏"),
    "花生": ("花生過敏", "花生敏感", "nuts allergy"),
    "奶": ("乳糖不耐", "奶類敏感", "奶過敏", "lactose"),
    "蛋": ("蛋過敏", "蛋敏感"),
    "麩質": ("麩質", "gluten"),
}

PORK_WORDS = (
    "豬", "猪", "燒臘", "烧腊", "叉燒", "叉烧", "燒肉", "烧肉", "肉乾", "肉干",
    "臘味", "腊味", "火腿", "煙肉", "烟肉", "豚",
)

MEAT_ONLY = (
    "燒臘", "烧腊", "牛雜", "牛杂", "豬扒", "猪扒", "炸雞", "炸鸡", "烤肉",
    "海鮮酒家", "海鲜酒家", "雞煲", "鸡煲", "羊腩", "牛腩",
)


def parse(text: str) -> list[str]:
    """從一句話抽出飲食限制。回傳如 ['halal'] / ['no_pork'] / ['veg','allergy_海鮮']。"""
    t = text or ""
    out = []
    if any(w in t for w in HALAL_HINTS):
        out.append("halal")
    if any(w in t for w in NO_PORK_HINTS):
        out.append("no_pork")
    if any(w in t for w in VEG_HINTS):
        out.append("veg")
    for name, words in ALLERGY_WORDS.items():
        if any(w in t for w in words):
            out.append("allergy_" + name)
    # 清真本身已包含不吃豬
    if "halal" in out and "no_pork" not in out:
        out.append("no_pork")
    seen, uniq = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


HALAL_AVOID = (
    "燒臘", "烧腊", "粥麵", "粥面", "茶餐", "點心", "点心", "牛雜", "牛杂",
    "小食", "火鍋", "火锅", "叉燒", "叉烧", "豬", "猪", "肉骨", "骨煲",
    "潮州", "潮式", "粵菜", "粤菜", "順德", "顺德", "家常", "小菜",
    "雞煲", "鸡煲", "滷味", "卤味", "街市", "熟食中心", "小販", "粥",
)

VEG_AVOID = (
    "燒臘", "烧腊", "牛雜", "牛杂", "豬扒", "猪扒", "炸雞", "炸鸡", "烤肉",
    "海鮮酒家", "海鲜酒家", "雞煲", "鸡煲", "茶餐", "火鍋", "火锅",
    "滷味", "卤味", "肉骨", "翅", "魚", "鱼", "蝦", "虾", "蟹", "肉",
    "雞", "鸡", "牛", "羊", "海鮮", "海鲜",
)


def block_reason(shop: dict, diets) -> str | None:
    text = " ".join(str(shop.get(k) or "") for k in ("name", "cuisine", "why", "note"))
    if "halal" in diets:
        if any(w in text for w in HALAL_AVOID):
            return "清真：豬肉或未能確認的菜系"
    if any(d in ("halal", "no_pork") for d in diets):
        if any(w in text for w in PORK_WORDS):
            return "以豬肉為主"
    if "veg" in diets:
        if any(w in text for w in VEG_AVOID):
            return "以肉類為主"
    return None


def note(diets) -> str:
    """回覆要如實講清楚：已避開甚麼、還有甚麼未核實。"""
    bits = []
    if "halal" in diets:
        bits.append("清真：只避開以豬肉為主的店；本資料庫沒有清真認證標記，"
                    "請先致電確認廚房是否分開處理、是否有酒精或豬油")
    if "no_pork" in diets and "halal" not in diets:
        bits.append("不吃豬肉：已避開燒臘、豬扒等以豬肉為主的店；"
                    "其他菜式是否含豬肉或豬油，仍需致電確認")
    if "veg" in diets:
        bits.append("素食：已避開燒臘、牛雜等以肉為主的店；"
                    "是否有全素菜式未經核實，建議先致電")
    for d in diets:
        if d.startswith("allergy_"):
            bits.append(f"{d.split('_', 1)[1]}過敏：本系統無法核實食材，"
                        "點菜前請直接告知餐廳")
    return "；".join(bits)


def ask(diets) -> str:
    if diets:
        return ""
    return "有飲食禁忌嗎（例如不吃豬肉、清真、素食、海鮮過敏）？"
