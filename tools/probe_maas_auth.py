"""診斷華為雲 MaaS 的鑑權方式（不印出金鑰）。"""

import json
import os
import pathlib
import sys

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import llm  # noqa: E402

key = os.environ.get("MAAS_API_KEY", "")
base = llm._base_url(os.environ.get("MAAS_BASE_URL", ""))
model = os.environ.get("MAAS_MODEL", "")

print("金鑰長度:", len(key))
print("金鑰樣式:", "JWT" if key.count(".") == 2 and key.startswith("ey") else "一般字串")
print("前後有空白:", key != key.strip())
print("端點:", f"{base}/chat/completions")
print()

payload = {"model": model, "messages": [{"role": "user", "content": "ping"}],
           "max_tokens": 5, "temperature": 0}

variants = {
    "Authorization: Bearer": {"Authorization": f"Bearer {key}"},
    "Authorization 原值": {"Authorization": key},
    "X-Auth-Token": {"X-Auth-Token": key},
    "api-key": {"api-key": key},
    "x-api-key": {"x-api-key": key},
    "Authorization: Token": {"Authorization": f"Token {key}"},
}

for name, headers in variants.items():
    try:
        r = requests.post(f"{base}/chat/completions",
                          headers={**headers, "Content-Type": "application/json"},
                          json=payload, timeout=20)
        body = r.text[:200].replace("\n", " ")
        print(f"{name:22} -> {r.status_code}  {body}")
    except Exception as e:
        print(f"{name:22} -> ERR {type(e).__name__} {str(e)[:120]}")
