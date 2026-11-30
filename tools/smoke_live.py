"""線上版煙霧測試：註冊 → 加券 → 推薦 → 打卡 → 輪候。"""

import json
import urllib.error
import urllib.request

BASE = "https://huishitong.onrender.com"
EMAIL = "smoke@huishitong.local"
PASSWORD = "smoke12345"


def call(path, body=None, token=None, method="GET"):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        return e.code, raw[:200]


code, reg = call("/api/auth/register", {"email": EMAIL, "password": PASSWORD}, method="POST")
if code != 200:
    code, reg = call("/api/auth/login", {"email": EMAIL, "password": PASSWORD}, method="POST")
print("register/login:", code, (reg if isinstance(reg, str) else reg.get("email")))
token = reg["token"] if isinstance(reg, dict) else None

code, c = call("/api/coupons", {
    "title": "黃枝記粥麵優惠券", "platform": "商戶優惠", "shop": "黃枝記粥麵",
    "type": "discount", "value": 0.9, "minSpend": 150,
    "period": "all", "weekdays": "all", "expiry": "2026-12-31",
}, token, method="POST")
print("add coupon:", code, (c.get("coupon", {}).get("id") if isinstance(c, dict) else c))

code, j = call("/api/chat", {
    "message": "中午四個人，預算四百，議事亭前地附近",
    "history": [],
    "origin_lat": 22.1936, "origin_lng": 113.5394, "origin_label": "議事亭前地",
}, token, method="POST")
print("chat:", code)
print("  picks:", [(s["name"], s["pay"], s["save"], s.get("wait")) for s in j.get("shops", [])])
print("  answer:", j.get("answer", "")[:260].replace("\n", " | "))

if j.get("shops"):
    name = j["shops"][0]["name"]
    code, v = call("/api/visits", {"shop_name": name}, token, method="POST")
    print("visit:", code, v if isinstance(v, str) else v.get("times"))
    code, w = call("/api/waits", {"shop_name": name, "minutes": 15}, token, method="POST")
    print("wait:", code, w.get("text") if isinstance(w, dict) else w)
