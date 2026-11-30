# 部署到 Render + Neon（永久 HTTPS 網址）

目的：手機、評審、任何電腦都可以開，網址固定，不用每次開 tunnel。

---

## 0. 前置

| 需要 | 說明 |
|---|---|
| GitHub 帳號 | 免費 |
| Render 帳號 | 用 GitHub 登入，免費層即可 |
| Neon 帳號 | 免費 PostgreSQL（Render 免費 Postgres 只有 30 天，所以不用它） |

---

## 1. 推上 GitHub

```powershell
cd huishitong-web
git remote add origin https://github.com/你的帳號/huishitong.git
git push -u origin master
git push origin v2
```

> `data/app.db`、`.env`、`tools/cloudflared.exe` 已在 `.gitignore`，不會被推上去（本機帳號與券不會外流）。

---

## 2. 建 Neon 資料庫

1. <https://neon.tech> → New Project
2. Region 揀 **Singapore**（離澳門最近）
3. 建好後複製 **Connection string**，長這樣：

```
postgresql://user:password@ep-xxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
```

4. 貼進一個文字檔備用（這就是 `DATABASE_URL`）

程式會自動把 `postgresql://` 改成 `postgresql+psycopg://`，不用手改。

---

## 3. Render 建服務

1. <https://dashboard.render.com> → **New → Blueprint**
2. 揀你的 repo（有 `render.yaml` 會自動讀）
3. 填入三個環境變數：

| Key | Value |
|---|---|
| `DATABASE_URL` | 步驟 2 的 Neon 連線字串 |
| `SECRET_KEY` | 隨便一串長隨機字（例如 40 個英數） |
| `PROVIDER` | 先填 `mock`（規則引擎） |

4. 按 **Deploy**，等 3–5 分鐘
5. 成功後網址會像 `https://huishitong.onrender.com`

打開 `/api/health` 應該看到：

```json
{"llm":{"provider":"rules","label":"本機規則引擎","real":true}, "shops":90, ...}
```

---

## 4. 之後切華為雲

有 MaaS 的 Key、端點、模型名之後，在 Render 的 **Environment** 加：

| Key | Value |
|---|---|
| `PROVIDER` | `maas` |
| `MAAS_BASE_URL` | 例如 `https://xxx.modelarts.huaweicloud.com/v1` |
| `MAAS_API_KEY` | 你的 Key |
| `MAAS_MODEL` | 例如 `deepseek-v4.1-flash` |

存檔後 Render 會自動重新部署，`/api/health` 會變成「華為雲 MaaS」，同時「呼叫統計」就有紀錄，可以截圖做證據。

---

## 5. 上線後的已知限制（要如實講）

| 項目 | 免費層的情況 |
|---|---|
| 記憶體 | 512 MB。**讀券（RapidOCR）可能不足**，失敗時會提示改用手動輸入；推薦功能不受影響 |
| 閒置 | 15 分鐘沒人用會睡，第一次打開要等 30–60 秒 |
| 本機 Ollama | 連不到。所以 `PROVIDER=mock`（規則引擎）或 `maas` |
| 檔案儲存 | 每次部署會重置；本專案把券截圖存在資料庫，所以不受影響 |
| 資料庫 | Neon 免費層 0.5 GB，足夠這個專案 |

---

## 6. 部署前自我檢查

```powershell
# 本機先確認規則引擎能完整跑（模擬 Render 環境）
$env:PROVIDER="mock"
python -m uvicorn backend.main:app --port 8010
```

打開 <http://127.0.0.1:8010> 問一句，確認：

- 有推薦、有金額、有距離
- `/api/health` 顯示「本機規則引擎」

這樣部署後就算模型連不上，也不會空白。
