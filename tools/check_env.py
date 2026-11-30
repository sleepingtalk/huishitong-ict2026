"""先檢查 .env 的格式，不會發送任何請求。"""

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import llm  # noqa: E402


def mask(v):
    if not v:
        return "（空白）"
    return v if len(v) <= 8 else v[:4] + "…" + v[-4:]


print("PROVIDER      :", os.environ.get("PROVIDER"))
print("MAAS_BASE_URL :", os.environ.get("MAAS_BASE_URL") or "（空白）")
print("  → 實際使用  :", llm._base_url(os.environ.get("MAAS_BASE_URL", "")) if os.environ.get("MAAS_BASE_URL") else "（空白）")
print("MAAS_MODEL    :", os.environ.get("MAAS_MODEL") or "（空白）")
print("MAAS_API_KEY  :", mask(os.environ.get("MAAS_API_KEY", "")))
print()

problems = []
base = os.environ.get("MAAS_BASE_URL", "")
key = os.environ.get("MAAS_API_KEY", "")
model = os.environ.get("MAAS_MODEL", "")

if base and not base.startswith("http"):
    problems.append("MAAS_BASE_URL 應該以 https:// 開頭")
if key.startswith("http"):
    problems.append("MAAS_API_KEY 現在是一個網址，應該貼「API Key 管理」產生的金鑰字串")
if model and ("/" in model or model.startswith("http")):
    problems.append("MAAS_MODEL 應該只是模型名稱，不要含網址")
if base and "chat/completions" in base:
    print("（提示：Base URL 含 /chat/completions，程式已自動去掉，仍然可用）")

if problems:
    print("發現問題：")
    for p in problems:
        print(" -", p)
else:
    print("格式看起來正常，可以執行 tools\\test_maas.py 真正連線。")
