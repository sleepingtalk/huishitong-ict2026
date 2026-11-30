"""檢查金鑰的字元組成（不顯示內容）。"""

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import llm  # noqa: E402

key = os.environ.get("MAAS_API_KEY", "")
print("長度:", len(key))
print("開頭 eyJ:", key.startswith("eyJ"))
print("開頭 sk-:", key.startswith("sk-"))
print("點的數量:", key.count("."))
print("連字號:", key.count("-"))
print("底線:", key.count("_"))
print("空白或換行:", sum(1 for c in key if c.isspace()))
print("非 ASCII:", sum(1 for c in key if ord(c) > 127))
print("零寬或控制字元:", sum(1 for c in key if ord(c) < 32 or c in "\u200b\u200c\u200d\ufeff"))
print("大寫:", sum(1 for c in key if c.isupper()), "小寫:", sum(1 for c in key if c.islower()),
      "數字:", sum(1 for c in key if c.isdigit()))
print("包含 = :", "=" in key, "| 包含 + :", "+" in key, "| 包含 / :", "/" in key)
