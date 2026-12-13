#!/usr/bin/env bash
# 本番切替直前の一回限り: main を pull → .env.honban を .env に切替 → hubbot 再起動。
# 使い方:
#   1. このスクリプトを VPS のリポジトリに置く（chmod +x）
#   2. WinSCP 等で .env.honban をリポジトリ直下へ用意
#      （FANPOINT_LAUNCH_AT はコメントを外し未来時刻。例 2026-12-31T23:59）
#   3. crontab（サーバが JST・LAUNCH_AT の数分前）:
#        57 23 31 12 * root /root/discord-bot-hub/scripts/vps_pull_restart_once.sh >>/root/discord-bot-hub/logs/launch_pull.log 2>&1
#   4. main 反映・inbox・.env.honban が揃ったら有効化:
#        touch storage/.launch_pull_enable
#   5. 実行後は storage/.launch_pull_done（二度目は何もしない）
#
# 注意: 機能コードを GitHub に載せるまでは enable を置かない。

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

ENABLE_FLAG="${ROOT}/storage/.launch_pull_enable"
DONE_FLAG="${ROOT}/storage/.launch_pull_done"
ENV_FILE="${ROOT}/.env"
ENV_HONBAN="${ROOT}/.env.honban"
ENV_BAK="${ROOT}/.env.pre_launch.bak"
BRANCH="${LAUNCH_PULL_BRANCH:-main}"
SERVICE="${LAUNCH_PULL_SERVICE:-hubbot}"

mkdir -p "${ROOT}/storage" "${ROOT}/logs"

if [[ -f "$DONE_FLAG" ]]; then
  echo "$(date -Is) skip: already done ($DONE_FLAG)"
  exit 0
fi

if [[ ! -f "$ENABLE_FLAG" ]]; then
  echo "$(date -Is) skip: enable flag missing ($ENABLE_FLAG)"
  exit 0
fi

echo "$(date -Is) start pull branch=$BRANCH"

git fetch origin
git checkout "$BRANCH"
git pull --ff-only "origin" "$BRANCH"

if [[ -f "$ENV_HONBAN" ]]; then
  echo "$(date -Is) switch env: .env.honban -> .env"
  if [[ -f "$ENV_FILE" ]]; then
    # 既存 bak があっても上書き（一回限りスクリプト）
    mv -f "$ENV_FILE" "$ENV_BAK"
    echo "$(date -Is) previous .env saved as .env.pre_launch.bak"
  fi
  mv -f "$ENV_HONBAN" "$ENV_FILE"
else
  echo "$(date -Is) warn: .env.honban missing — keep current .env"
fi

echo "$(date -Is) restart $SERVICE"
systemctl restart "$SERVICE"
systemctl is-active --quiet "$SERVICE"

touch "$DONE_FLAG"
rm -f "$ENABLE_FLAG"
echo "$(date -Is) done (flag=$DONE_FLAG, enable removed)"
