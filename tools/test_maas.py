"""測試華為雲 MaaS 連線（不必啟動網站）。

用法：
    .\\.venv\\Scripts\\python.exe tools\\test_maas.py

會讀專案根目錄的 .env，顯示設定了甚麼（金鑰只顯示末四碼），
然後發一個最短的請求，成功會印出模型回覆，失敗會印出 HTTP 狀態與原因。
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import llm  # noqa: E402


def mask(v: str) -> str:
    if not v:
        return "（未設定）"
    return v if len(v) <= 8 else v[:4] + "…" + v[-4:]


def main():
    print("PROVIDER      :", llm.PROVIDER)
    print("MAAS_BASE_URL :", llm.os.environ.get("MAAS_BASE_URL") or "（未設定）")
    print("MAAS_MODEL    :", llm.os.environ.get("MAAS_MODEL") or "（未設定）")
    print("MAAS_API_KEY  :", mask(llm.os.environ.get("MAAS_API_KEY", "")))
    print("VISION        :", llm.os.environ.get("MAAS_VISION_MODEL") or "（未設定）")
    print()

    if llm.PROVIDER != "maas":
        print("提示：.env 裡的 PROVIDER 不是 maas，現在是", llm.PROVIDER)
        return

    missing = [k for k in ("MAAS_BASE_URL", "MAAS_API_KEY", "MAAS_MODEL")
               if not llm.os.environ.get(k)]
    if missing:
        print("還缺：", "、".join(missing), "→ 請先在 .env 填好再執行")
        return

    try:
        reply = llm.chat([{"role": "user", "content": "只回覆兩個字：正常"}],
                         task="chat", temperature=0, timeout=40)
        print("成功。模型回覆：", reply[:200])
    except Exception as e:
        print("失敗：", type(e).__name__)
        print(str(e)[:800])


if __name__ == "__main__":
    main()
