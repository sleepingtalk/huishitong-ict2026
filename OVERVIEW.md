# 惠食通：附近可用餐券智能選店助手

華為 ICT 大賽 2026-2027（澳門站）· 中學生組 · 題目二 · 隊伍編號 583902

以優惠券為起點的餐廳推薦系統：用一句話說出人數、預算、同行長幼與位置，
系統計算用券後實付、步行時間與輪候，依七條可調權重排序，給出主推薦與備選。

- 線上體驗：https://huishitong.onrender.com
- 方案書：`docs/惠食通_題目二_方案書.pdf`
- 開發日誌：`ENGINEERING_LOG.md`
- 後端：`backend/`（FastAPI；`rank.py` 七維排序、`llm.py` 華為雲 MaaS、`ocr.py` 讀券）
- 前端：`frontend/`（原生 HTML/CSS/JS）
- 資料：`data/shops.json`（90 間餐廳）

## 本地執行

```bash
pip install -r requirements.txt
cp .env.example .env       # 填入 PROVIDER=maas 與 MAAS_* 環境變數
python -m uvicorn backend.main:app --port 8000
```

沒有華為雲金鑰時，可用 `PROVIDER=mock` 作離線示範。

## 授權

MIT，見 `LICENSE`。
