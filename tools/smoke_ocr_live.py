"""在線上版測試讀券，觀察 512MB 會不會不夠。"""

import json
import time
import urllib.request
import uuid

BASE = "https://huishitong.onrender.com"
EMAIL, PASSWORD = "smoke@huishitong.local", "smoke12345"
IMG = "test_coupons_list.png"


def post_json(path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


token = post_json("/api/auth/login", {"email": EMAIL, "password": PASSWORD})["token"]

boundary = "----huishitong" + uuid.uuid4().hex
with open(IMG, "rb") as f:
    data = f.read()

body = (
    f"--{boundary}\r\n"
    f'Content-Disposition: form-data; name="file"; filename="coupon.png"\r\n'
    f"Content-Type: image/png\r\n\r\n"
).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")

req = urllib.request.Request(
    BASE + "/api/coupons/ocr?engine=auto",
    data=body,
    headers={
        "Authorization": "Bearer " + token,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    },
)
start = time.time()
try:
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read().decode("utf-8"))
    print("HTTP", r.status, "SECONDS", round(time.time() - start, 1))
    print("method:", out.get("method"), "error:", out.get("error"), "note:", out.get("note"))
    for c in out.get("coupons", []):
        print("  ", c.get("title"), c.get("shop"), c.get("value"), c.get("minSpend"), c.get("expiry"))
except Exception as e:
    print("FAILED after", round(time.time() - start, 1), "s:", type(e).__name__, str(e)[:200])
