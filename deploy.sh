#!/usr/bin/env bash
# 惠食通｜一鍵部署（Ubuntu 22.04 / 24.04，例如華為雲 ECS）
# 用法：
#   sudo bash deploy.sh
#   sudo MODEL=qwen2.5:7b bash deploy.sh     # 記憶體 8GB 以上可換大模型
#
# 部署完成後，記得在華為雲控制台的「安全組」放行 TCP 8000。

set -euo pipefail

MODEL="${MODEL:-qwen2.5:3b}"

echo "==============================================="
echo " 惠食通 一鍵部署"
echo " 模型：$MODEL"
echo "==============================================="

if [ "$(id -u)" -ne 0 ]; then
  echo "請用管理員權限執行：sudo bash deploy.sh"
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "-- 安裝 Docker"
  apt-get update -y
  apt-get install -y docker.io
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "-- 安裝 docker compose 外掛"
  apt-get update -y
  apt-get install -y docker-compose-v2 2>/dev/null \
    || apt-get install -y docker-compose-plugin 2>/dev/null \
    || true
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "!! 無法安裝 docker compose，請照 docs/DEPLOY_華為雲ECS.md 的手動步驟。"
  exit 1
fi

echo "-- 建立並啟動服務"
docker compose up -d --build

echo "-- 等待服務就緒"
sleep 5

echo "-- 下載模型 $MODEL（首次可能需要數分鐘）"
docker compose exec -T ollama ollama pull "$MODEL" || {
  echo "!! 模型下載失敗。可稍後手動執行："
  echo "   docker compose exec ollama ollama pull $MODEL"
}

IP="$(curl -s --max-time 3 https://ifconfig.me || true)"
[ -z "${IP:-}" ] && IP="<你的伺服器公網IP>"

echo
echo "==============================================="
echo " 完成"
echo " 1) 華為雲控制台 → 安全組 → 入方向 → 放行 TCP 8000"
echo " 2) 瀏覽器打開： http://$IP:8000"
echo " 3) 查看日誌：   docker compose logs -f app"
echo "==============================================="
