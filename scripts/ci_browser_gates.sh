#!/usr/bin/env bash
# CI 浏览器门禁的运行器（V0.130.0 · P1）
#
# 为什么需要它
# ------------
# 4 道浏览器门禁（`check_v084.mjs` / `check_v084_interactive.mjs` /
# `check_v085.mjs` / `check_v086.mjs`）都需要：
#   ① 一个**跑着的服务**（默认 `http://127.0.0.1:8888`）
#   ② 一个 **Chrome** 可执行文件（`CHROME_PATH` 环境变量优先）
# ③ `node` + `puppeteer-core`（仓库 `node_modules/` 里已有）
#
# ⚠ **服务必须用「临时库」跑**，不能碰仓库里的 `data/gold_etf.db`：
# 门禁脚本走的是 FastAPI 的 lifespan ⇒ 启动时会跑 `alembic upgrade head` +
# `ensure_sqlite_columns` ⇒ **会改库**。在 CI 里那是「改了一个不存在的库」
# （无害），但在本机跑就会碰开发库 ⇒ 用 `DATABASE_URL` 指到临时目录。
#
# 用法
# ----
#   bash scripts/ci_browser_gates.sh              # 跑全部 4 道
#   bash scripts/ci_browser_gates.sh check_v085.mjs   # 只跑一道
#
# 退出码：任一道失败 ⇒ 非 0。
set -uo pipefail

PROJECT_DIR=${PROJECT_DIR:-$(cd "$(dirname "$0")/.." && pwd)}
cd "$PROJECT_DIR" || exit 1

PORT=${PORT:-8888}
BASE="http://127.0.0.1:${PORT}"
# ⚠ 门禁脚本自己读 BASE_URL（`process.env.BASE_URL || "http://127.0.0.1:8888"`）
#    ⇒ 必须导出，否则改了 PORT 门禁还在打 8888（= 本机的生产服务！）
export BASE_URL="$BASE"
TIMEOUT=${TIMEOUT:-420}

GATES=(
  check_v084.mjs
  check_v084_interactive.mjs
  check_v085.mjs
  check_v086.mjs
)
if [ $# -gt 0 ]; then
  GATES=("$@")
fi

# ── 前置检查：node / chrome ──
if ! command -v node >/dev/null 2>&1; then
  echo "[FAIL] 找不到 node（浏览器门禁需要它）"
  exit 1
fi
if [ ! -d node_modules/puppeteer-core ]; then
  echo "[FAIL] 缺少 node_modules/puppeteer-core（跑 npm install 或 npm ci）"
  exit 1
fi
if [ -z "${CHROME_PATH:-}" ]; then
  echo "[FAIL] 必须设 CHROME_PATH（指向 Chrome/Chromium 可执行文件）"
  echo "       本机可用的候选："
  for c in /usr/bin/google-chrome /usr/bin/google-chrome-stable /usr/bin/chromium \
           "$HOME/.cache/puppeteer/chrome"/*/chrome-linux64/chrome; do
    [ -x "$c" ] && echo "         $c"
  done
  exit 1
fi
if [ ! -x "${CHROME_PATH}" ]; then
  echo "[FAIL] CHROME_PATH 不可执行：${CHROME_PATH}"
  exit 1
fi

# ── 起服务（用临时库，别碰开发库）──
TMPDIR_GATE=$(mktemp -d -t gold-browser-gates-XXXXXX)
cleanup() {
  if [ -n "${SERVER_PID:-}" ]; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  rm -rf "$TMPDIR_GATE"
}
trap cleanup EXIT

export DATABASE_URL="sqlite+aiosqlite:///${TMPDIR_GATE}/gates.db"
export APP_ENV=test
export RATE_LIMIT_PER_MIN=0
# ⚠ **必须用 mock provider** —— health chip 的渲染分支是 `s.total === 0`
#    ⇒ 渲染「数据加载中…」而不是 live/total。
#    而 `sources` 来自 `repo.source_status()`（**进程级**状态）⇒
#    只有**真的取过一次数**才会有内容。
#    `MARKET_PROVIDER=mock` 让取数**不依赖外网**也能成功（`_mark(key, ok=True)`）
#    ⇒ sources 非空 ⇒ chip 渲染 live/total ⇒ 断言可跑。
#    （实测：不设它 ⇒ sources 恒为 {} ⇒ chip 永远「加载中」⇒ 断言必红）
export MARKET_PROVIDER=mock
export PYTHONPATH="${PROJECT_DIR}/src:${PROJECT_DIR}"

# ⚠⚠ **死代理**：把外网请求全部导向一个「立刻拒绝」的本地端口。
#
# 为什么必需：本仓的服务端有**同步阻塞**的网络调用
# （``urllib.request.urlopen`` / akshare —— 都在 async 端点里跑）
# ⇒ 在**没有外网**的环境里，它们会**阻塞事件循环直到超时**
# （实测：``/api/v1/market/gold/trend`` 挂 **40 秒+**）
# ⇒ 页面加载被拖死 ⇒ puppeteer 报 "Navigation timeout of 30000 ms exceeded"
# ⇒ **门禁在 CI 上必红**（但不是代码有问题，是环境问题）。
#
# ⇒ 指向一个必然拒绝连接的端口 ⇒ 连接**立刻失败**（而不是等超时）
# ⇒ 实测：同一个端点从 **40s+ → 0.05s**。
# ⇒ 同时 `NO_PROXY` 放行本地 ⇒ 服务与浏览器之间的 127.0.0.1 通信不受影响。
export HTTP_PROXY="http://127.0.0.1:1"
export HTTPS_PROXY="http://127.0.0.1:1"
export http_proxy="$HTTP_PROXY"
export https_proxy="$HTTPS_PROXY"
export NO_PROXY="127.0.0.1,localhost,::1"
export no_proxy="$NO_PROXY"

echo "▶ 起服务（临时库 ${TMPDIR_GATE}/gates.db，端口 ${PORT}）"
# ⚠ 用 venv 的 python **直跑**，不用 `uv run` ——
#    `uv run` 会重新 sync 环境 ⇒ 试图重建本项目包 ⇒ 在只读 site-packages 上
#    报 "Permission denied ... INSTALLER"（实测）。
PY="${PROJECT_DIR}/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "[FAIL] 找不到 ${PY}（先跑 uv sync --extra dev）"
  exit 1
fi
"$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" \
    --no-access-log --log-level warning >"${TMPDIR_GATE}/server.log" 2>&1 &
SERVER_PID=$!

# 等它 ready（最多 90s）
ready=0
for _ in $(seq 1 90); do
  if curl -fsS "${BASE}/api/v1/health" >/dev/null 2>&1; then
    ready=1
    break
  fi
  # 服务提前死了就别等了
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "[FAIL] 服务启动即退出，日志："
    cat "${TMPDIR_GATE}/server.log"
    exit 1
  fi
  sleep 1
done
if [ "$ready" != "1" ]; then
  echo "[FAIL] 服务 90s 内没 ready，日志："
  cat "${TMPDIR_GATE}/server.log"
  exit 1
fi
echo "▶ 服务已就绪：${BASE}/api/v1/health"

# ── 跑门禁 ──
failed=0
for g in "${GATES[@]}"; do
  echo ""
  echo "════════ ${g} ════════"
  if timeout "$TIMEOUT" node "scripts/${g}"; then
    echo "✅ ${g} 通过"
  else
    echo "❌ ${g} 失败（exit=$?）"
    failed=$((failed + 1))
  fi
done

echo ""
if [ "$failed" -gt 0 ]; then
  echo "[FAIL] ${failed} 道浏览器门禁失败"
  exit 1
fi
echo "[OK] 全部 ${#GATES[@]} 道浏览器门禁通过"
