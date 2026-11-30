# 部署到華為雲 ECS（不需要 MaaS、不需要 API Key）

> 這份文件的做法是：**應用和模型都跑在華為雲的 ECS 機器上**。
> 核心 AI 能力由華為雲的算力承載，符合題目二「核心 AI 功能使用華為雲」的要求，而**不需要** MaaS 模型服務、也不需要申請 API Key。

---

## 0. 先確認一件事（很重要）

**華為雲的任何服務，包括 ECS，都需要帳號完成實名認證。**

如果你目前卡在實名認證，那麼：

- 這份部署包**現在用不了**；
- 但可以交給指導老師，用學校或老師的帳號開一台 ECS，10 分鐘就能跑起來；
- 也可以先在本機跑（見 README 第 1、2.1 節），錄影時如實說明「本機演示，正式版部署於華為雲 ECS」。

**不要把本機畫面說成華為雲。** 決賽評審會要求打開控制台，一看就知。

---

## 1. 開一台 ECS

華為雲控制台 → 彈性雲伺服器 ECS → 購買：

| 項目 | 建議 |
|---|---|
| 規格 | 2 vCPU / **8 GB**（跑 7B 模型）；4 GB 只能跑 3B 或 1.5B |
| 鏡像 | Ubuntu 22.04 或 24.04 |
| 系統盤 | 40 GB 以上（模型本身約 2–5 GB） |
| 帶寬 | 1–5 Mbps 足夠 demo |
| 安全組 | 入方向放行 **TCP 22**（SSH）與 **TCP 8000**（網站） |

> 記憶體低於 4 GB 時，Ollama 會載入失敗。先用 `qwen2.5:1.5b` 驗證流程，有資源再換大模型。

## 2. 把專案放上伺服器

兩種方式，任選一種：

### 方式 A：用 Git（建議）

```bash
sudo apt-get update && sudo apt-get install -y git
git clone <你的 repo 網址> huishitong
cd huishitong
```

### 方式 B：直接上傳

在本機把整個 `huishitong-web` 資料夾壓縮，用 `scp` 上傳：

```bash
scp -r huishitong-web root@<公網IP>:/root/
ssh root@<公網IP>
cd /root/huishitong-web
```

## 3. 一鍵部署

```bash
sudo bash deploy.sh
```

腳本會依序完成：安裝 Docker → 建立應用容器 → 下載模型 → 啟動服務。

想換模型：

```bash
sudo MODEL=qwen2.5:7b bash deploy.sh
```

## 4. 打開網站

```bash
curl -s https://ifconfig.me     # 取得公網 IP
```

瀏覽器打開 `http://<公網IP>:8000`。

**畫面頂部應顯示綠色的「模型：ollama」**。若顯示橙色「示範模式」，表示模型沒載入成功，看日誌：

```bash
docker compose logs -f app
docker compose exec ollama ollama list
```

## 5. 手動方式（腳本失敗時）

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2
sudo docker compose up -d --build
sudo docker compose exec ollama ollama pull qwen2.5:3b
```

## 6. 需要多模態（讀券）時

```bash
sudo docker compose exec ollama ollama pull qwen2.5vl:3b
# 然後在 docker-compose.yml 的 app.environment 加上：
#   OLLAMA_VISION_MODEL: qwen2.5vl:3b
sudo docker compose up -d
```

沒有視覺模型時，「上傳券」會回傳低信心結果並提示手動輸入——這是設計好的降級路徑，不是壞掉。

## 7. 成本

| 項目 | 估算 |
|---|---|
| ECS 2C8G 按需 | 約 ¥0.5–1.0 / 小時，demo 期間用幾小時即可 |
| 磁碟 40 GB | 數元 / 月 |
| 模型下載 | 免費（開源模型） |

**用完請關機或釋放**，指南明確提醒「留意用量，用完及時關閉或釋放資源」。

## 8. 要交給評審的證據

部署成功後，截這幾張（記得遮掉 IP 以外的敏感資訊、不要出現校名與真名）：

1. ECS 實例頁（運行中、規格）
2. 安全組規則（TCP 8000）
3. `docker compose ps` 顯示兩個容器在跑
4. 網站畫面頂部綠色「模型：ollama」
5. 一次完整的「說一句話 → 推薦 → 導航」

## 9. 方案書怎麼如實寫

可以這樣寫（全部是真話）：

> 系統以 Docker 容器化，部署於華為雲 ECS：應用服務與開源大模型（Qwen2.5）同機運行，核心 AI 推理由華為雲算力承載，無需外部模型 API 與密鑰，亦避免了密鑰洩露風險。

不可以這樣寫：

> ~~核心 AI 使用華為雲 MaaS~~（沒有用就不能寫）

若最終仍無法取得華為雲帳號，方案書應寫「本機演示；部署腳本已備，可於具備帳號時一鍵上雲」，並在「已知限制」如實列出。這樣至少不會因虛假陳述被取消資格。
