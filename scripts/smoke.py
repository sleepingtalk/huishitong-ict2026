"""離線自測：不啟動伺服器，直接跑完整流程。

    python scripts/smoke.py
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

CASES = [
    ("T01 王牌場景", "今晚四個人，有婆婆和一個六歲小朋友，預算四百，議事亭前地附近"),
    ("T29 最近", "四個人，議事亭前地附近，想食最近嘅一間"),
    ("T16 追問", "我想食飯"),
    ("T06 休息日", "今晚去媽閣船屋食葡國菜，四個人"),
]


def main():
    c = TestClient(app)

    h = c.get("/api/health").json()
    print("health:", json.dumps(h, ensure_ascii=False))
    if h["llm"]["provider"] == "mock":
        print("\n注意：目前是 mock 模式，回覆由規則產生，不可作為提交示範。\n")

    for name, q in CASES:
        r = c.post("/api/chat", json={"message": q})
        j = r.json()
        print("=" * 60)
        print(name, "→", q)
        print("-" * 60)
        print(j.get("answer", "")[:600])
        if j.get("shops"):
            for s in j["shops"]:
                print(f"  [{s['name']}] 實付 {s['pay']} 節省 {s['save']} "
                      f"人均 {s['perPerson']} {s['mode']} {s['walk']} 分鐘")
        print()

    # 基本斷言
    r = c.post("/api/chat", json={"message": CASES[0][1]}).json()
    assert r["shops"], "T01 應有推薦"
    main_shop = r["shops"][0]
    assert main_shop["name"] == "黃枝記粥麵", f"T01 應推薦黃枝記，實得 {main_shop['name']}"
    assert main_shop["pay"] == 270, f"T01 實付應為 270，實得 {main_shop['pay']}"
    assert main_shop["save"] == 30, f"T01 節省應為 30，實得 {main_shop['save']}"
    assert main_shop["perPerson"] == 68, f"T01 人均應為 68，實得 {main_shop['perPerson']}"
    print("斷言通過：T01 = 270 / 30 / 68 ✓")

    r16 = c.post("/api/chat", json={"message": "我想食飯"}).json()
    assert r16.get("ask") is True and not r16.get("shops"), "T16 條件不足時應追問而非推薦"
    print("斷言通過：T16 條件不足時追問 ✓")


if __name__ == "__main__":
    main()
