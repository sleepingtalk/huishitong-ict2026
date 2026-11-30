"""互動式填寫華為雲 MaaS 設定，避免記事本存錯檔名或編碼。

用法（在專案資料夾）：
    .\\.venv\\Scripts\\python.exe tools\\set_maas.py

輸入 API Key 時不會顯示在畫面上。
"""

import getpass
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"


def current() -> dict:
    data = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def ask(label: str, key: str, old: str, secret: bool = False) -> str:
    hint = f"（現在：{old}）" if old else ""
    while True:
        if secret:
            val = getpass.getpass(f"{label} {hint}: ").strip()
        else:
            val = input(f"{label} {hint}: ").strip()
        if not val and old:
            return old
        if not val:
            print("  不可留空，請再輸入。")
            continue
        if key == "MAAS_BASE_URL" and not val.startswith("http"):
            print("  要貼 https:// 開頭的地址。")
            continue
        if key == "MAAS_API_KEY" and val.startswith("http"):
            print("  這是網址，不是金鑰。金鑰要在 MaaS 左邊「API Key 管理」建立。")
            continue
        return val


def main():
    old = current()
    print("=== 華為雲 MaaS 設定 ===")
    print("直接按 Enter 可以保留目前的值。")
    print()

    base = ask("API 地址（例如 https://api.modelarts-maas.com/v2）", "MAAS_BASE_URL",
               old.get("MAAS_BASE_URL", ""))
    model = ask("模型名稱（例如 deepseek-v4.1-flash-1017）", "MAAS_MODEL",
                old.get("MAAS_MODEL", ""))
    key = ask("API Key（輸入時不顯示）", "MAAS_API_KEY", old.get("MAAS_API_KEY", ""),
              secret=True)

    text = f"""# 惠食通｜華為雲 MaaS 設定（由 tools/set_maas.py 寫入）
# 這個檔案已被 .gitignore 排除，不會上傳到 GitHub。

PROVIDER=maas
MAAS_BASE_URL={base}
MAAS_API_KEY={key}
MAAS_MODEL={model}
MAAS_VISION_MODEL={old.get("MAAS_VISION_MODEL", "")}
"""
    ENV.write_text(text, encoding="utf-8")
    print()
    print("已寫入", ENV)
    print("下一步： .\\.venv\\Scripts\\python.exe tools\\test_maas.py")


if __name__ == "__main__":
    main()
