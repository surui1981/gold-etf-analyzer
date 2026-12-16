# 部署 Runbook

> **目标读者**：用户（运维）｜ **状态**：活跃 ｜ **最近更新**：2026-12-07
>
> 本文档覆盖**两条**部署路径，骨架完全一致（前置 → 取代码 → 配置 → 安装 → 启动 → 验证 → 日志 → 备份/恢复 → 升级 → 回滚 → 排查）：
>
> | 路径 | 形态 | 入口 | 数据库 | 本文档状态 |
> |---|---|---|---|---|
> | **A**（§1） | systemd + uvicorn 直跑（可选 Nginx 反代） | `http://<内网 IP>:8888` | MySQL 8 或 SQLite | **本机生产在用，命令与期望值均已实测** |
> | **B**（§2） | Docker Compose + Nginx + Let's Encrypt | `https://<域名>` | SQLite（named volume） | 仓库内文件齐备，**本机未装 Docker、未实跑**（疑点见 §2.12） |
>
> dev 模式（`127.0.0.1:8888` + `--reload`）见 [getting-started.md](getting-started.md)，**不需**本 runbook。

---

## 0. 两条路径共用的三件事

### 0.1 数据库引擎决定「启动时迁移」与「备份方式」

`.env.prod` 里 `DATABASE_URL` 的前缀决定一切，**照抄另一列的命令 = 备份是假的或恢复不了**：

| | `sqlite…` | `mysql+asyncmy…` |
|---|---|---|
| 启动时 schema | `main.lifespan` 自动跑 `alembic upgrade head`；失败回退 `create_all`（只建缺失表） | **只读校验**：表齐不齐 + `alembic_version`；**绝不跑 Alembic、绝不 `create_all`** |
| schema 对不上时 | 回退后照常启动 | **启动失败**并点名缺表（宁可起不来，也不在生产库上"顺手修一下"） |
| schema 从哪来 | 32 个 Alembic 迁移从零建 | `scripts/migrate_sqlite_to_mysql.py --apply`（镜像**生产 SQLite 的实际结构**，含 42 处与 ORM 元数据的差异） |
| 备份 | `sqlite3 .backup()` + `PRAGMA integrity_check` | `mysqldump --single-transaction`（不停写的一致性快照） |
| 备份产物 | `gold_etf-<日期>.db` | `gold_etf-<日期>.sql.gz` |
| 恢复 | `sqlite3 <db> ".restore <file>"` | `gzip -dc <file> \| mysql …` |
| `alembic downgrade` | 可用 | **不要用**（见 §1.10） |

> 行为出处：`src/app/main.py` 的 `_migrate_db()` / `_verify_mysql_schema()`。
> `scripts/daily_backup.sh` 读 `.env.prod` 自动分流；`docker-compose.prod.yml` 的 `backup` 服务是 **SQLite 专用**。

### 0.2 认证开关决定「写端点有没有守卫」

`AUTH_ENABLED`（V0.75.0 起，默认 `false`）：

| | `AUTH_ENABLED=false`（单用户 / LAN） | `AUTH_ENABLED=true`（公网 / 团队） |
|---|---|---|
| 写端点守卫 | **整体跳过**（`get_admin_token()` 返回 `None`）——即便 `.env.prod` 里设了 `ADMIN_TOKEN` | 生效 |
| 通过方式 | — | `X-Admin-Token` 头 **或** `pm_admin_session` cookie（V0.82 双通道；HMAC-SHA256 签名，30 天 TTL，服务端无状态） |
| 失败响应 | — | 401，body `{"detail":"admin token required"}` |
| 必须同时设 | 无 | `SESSION_COOKIE_SECURE=true` + `TRUST_PROXY_HEADERS=true`（反代场景） |

- 守卫是**端点级 `Depends`**（不是中间件）：只覆盖声明了它的写端点（`position` / `account` / `news` / `news_feed` / `settings` / `push` / `backtest` / `admin`）；**所有 GET 公开**。
- 实测（本机单用户模式）：`POST /api/v1/positions` 带 `{}` → **422**（schema 校验先发生），不是 401。

### 0.3 限速

per-IP 滑动窗口：60s 内最多 `RATE_LIMIT_PER_MIN` 次，超限 429 + `Retry-After`；`=0` 禁用；默认跳过 `/static/`。

- 代码默认 **600**（`src/app/config.py`）；`.env.prod.example` 里写的是 **120**；本机 `.env.prod` 实测 **600**。
- ⇒ 验证限速前**先读 `.env.prod` 的实际值**，别照抄任何文档里的数字。

---

## 1. 路径 A · systemd + uvicorn（生产在用）

### 1.1 前置要求

- Linux + systemd；Python **≥ 3.13**（`pyproject.toml` 的 `requires-python`）；`uv`。
- MySQL 8 + 客户端工具（`mysql` / `mysqldump`，备份与恢复都要用）——若用 SQLite 则不需要。
- Nginx **可选**：LAN 内直连 8888 不需要；要反代 / 多站点时见 §1.12。

### 1.2 取代码与装依赖

```bash
git clone https://github.com/surui1981/gold-etf-analyzer.git
cd gold-etf-analyzer
git checkout "$(git tag --sort=-v:refname | head -1)"   # 生产固定 tag，别跟 main
uv sync --frozen                                         # 建 .venv（unit 直接调 .venv/bin/python）
```

> ⚠️ **unit 不依赖"包可导入"**：`Environment=PYTHONPATH=<项目根>/src` 是必须的 —— venv 里没有可用的 editable 安装时，不给 PYTHONPATH 会直接 `ModuleNotFoundError: No module named 'app'`（V0.110.0 实测，unit 内注释有复现命令）。

### 1.3 配置 `.env.prod`

```bash
cp .env.prod.example .env.prod
chmod 600 .env.prod          # 仅属主可读
$EDITOR .env.prod
```

**必填 / 必改**：

- `ADMIN_TOKEN`：`python -c "import secrets; print(secrets.token_urlsafe(32))"`（单用户模式下不生效，但脚本通道与公网要用）
- `CORS_ORIGINS`：具体来源，不要带尾斜杠（LAN 用内网地址，公网用 `https://your-domain.com`）
- `DATABASE_URL`：见 §0.1。⚠️ `.env.prod.example` 的默认值是 **Docker 路径** `sqlite+aiosqlite:////app/data/gold_etf.db` —— 路径 A 必须改（MySQL 串，或相对路径 `sqlite+aiosqlite:///./data/gold_etf.db`）
- `RATE_LIMIT_PER_MIN`：见 §0.3
- `AUTH_ENABLED` / `SESSION_COOKIE_SECURE` / `TRUST_PROXY_HEADERS`：见 §0.2
- ⚠️ **`ALLOW_REGISTRATION=false`**：自助注册开关。
  ⚠️ **不设它 ⇒ 取默认 `true` ⇒ 注册端点开放**（实测：2026-12-16 在生产上
  `POST /api/v1/auth/register` 返回 200 并**真的建了一行用户**）。
  ⚠️ `.env.prod.example` 里有这一项，但**从它拷出来的老 `.env.prod` 未必有**
  ⇒ 升级时**逐项对一遍**，别以为"拷了 example 就等于配全了"。
  单用户 / LAN 部署：应为 `false`（要加账号时由管理员开）。
- `SMTP_*` / `SERVERCHAN_SENDKEY`：可选；留空 = 禁用对应渠道

**MySQL 库准备（首次）**：

```bash
# 1) 建库（utf8mb4）+ 应用账号
mysql -u root -p -e "CREATE DATABASE gold_etf CHARACTER SET utf8mb4;
  CREATE USER 'gold'@'127.0.0.1' IDENTIFIED BY '<强密码>';
  GRANT ALL ON gold_etf.* TO 'gold'@'127.0.0.1';"

# 2) 建 schema + 灌数据（停机窗口内跑；源库用刚做的备份）
python scripts/migrate_sqlite_to_mysql.py --dry-run    # 先看 DDL 计划
python scripts/migrate_sqlite_to_mysql.py --apply      # 建表 + 灌数据 + 逐表校验 + 回填 alembic_version
python scripts/migrate_sqlite_to_mysql.py --verify     # 行数 + 内容校验和
```

> 脚本只认 **SQLite 源库的实际结构**（`sqlite_master` + `PRAGMA table_info`），不认 ORM 元数据；源文件由 `--source` 指定（默认见脚本内 `DEFAULT_SOURCE`）。没有现成 SQLite 库时，先准备一个结构正确的源文件。
> `--drop-target` 可删掉脚本在 MySQL 侧建的表（仅用于重来）。

### 1.4 安装 systemd 单元

**应用单元**（仓库已收录，与本机 `/etc/systemd/system/gold-etf-analyzer.service` 逐字一致）：

```bash
sudo cp deploy/systemd/gold-etf-analyzer.service /etc/systemd/system/
```

改路径 / 用户时只动这几处：

| 字段 | 值 | 为什么 |
|---|---|---|
| `User` / `Group` | `surui` | 非 root 运行 |
| `WorkingDirectory` | `/home/surui/gold-etf-analyzer` | 与 `EnvironmentFile` / `ExecStart` 的绝对路径保持一致 |
| `EnvironmentFile` | `<项目根>/.env.prod` | 配置来源；**只在启动时读**，改完要 restart |
| `Environment` | `PYTHONPATH=<项目根>/src` | 见 §1.2 的 ⚠️ |
| `ExecStart` | `<项目根>/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8888 --no-access-log` | 不用 `uv run`（`ProtectSystem=full` 会挡住 setuptools egg-info 写入） |
| `Restart` / `RestartSec` | `on-failure` / `5` | |
| `StandardOutput` / `StandardError` | `journal` | 日志查 `journalctl`，**没有 `server.log`** |
| `ProtectSystem` / `ReadWritePaths` | `full` / `data` `~/.cache/uv` `~/.local` | 只放开真正要写的目录 |

**备份单元**（⚠️ **仓库未收录**；以下为 2026-12-07 从本机 `/etc/systemd/system/` 抄录，建议补进 `deploy/systemd/`）：

`gold-etf-analyzer-backup.service`

```ini
[Unit]
Description=gold-etf-analyzer daily DB backup (SQLite/MySQL)
After=network.target mysql.service
Wants=mysql.service

[Service]
Type=oneshot
User=surui
Group=surui
WorkingDirectory=/home/surui/gold-etf-analyzer
ExecStart=/home/surui/gold-etf-analyzer/scripts/daily_backup.sh
Nice=10
IOSchedulingClass=best-effort
IOSchedulingPriority=7
PrivateTmp=true
ProtectSystem=full
ProtectHome=read-only
ReadWritePaths=/home/surui/gold-etf-analyzer/data

[Install]
WantedBy=multi-user.target
```

`gold-etf-analyzer-backup.timer`

```ini
[Unit]
Description=gold-etf-analyzer DB backup (daily 03:00)

[Timer]
OnCalendar=*-*-* 03:00:00
Persistent=true
AccuracySec=1min
Unit=gold-etf-analyzer-backup.service

[Install]
WantedBy=timers.target
```

> `After=mysql.service` 是必须的：timer 带 `Persistent=true` ⇒ 关机跨过 03:00 会在**开机那一刻**补跑，而 mysqld 常常还没接受连接（2026-11-12 实测报 `Can't connect to MySQL server on '127.0.0.1:3306' (111)`）。脚本内另有 `wait_for_mysql` 重试兜底（默认 30 × 2s）。

### 1.5 启动

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gold-etf-analyzer
sudo systemctl enable --now gold-etf-analyzer-backup.timer
systemctl status gold-etf-analyzer --no-pager
```

### 1.6 验证（下列期望值均在本机实测）

```bash
# 1. 健康检查
curl -fsS http://127.0.0.1:8888/api/v1/health
# 期望：{"status":"ok","app":"gold-etf-analyzer","env":"prod"}

# 2. 页面入口（都是 307 跳到静态页）
for p in / /home /portfolio; do
    curl -s -o /dev/null -w "$p -> %{http_code} %{redirect_url}\n" "http://127.0.0.1:8888$p"
done
# 期望：/ -> 307 …/static/trend.html；/home -> 307 …/static/home.html；/portfolio -> 307 …/static/portfolio.html

# 3. 写端点守卫（见 §0.2）
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8888/api/v1/positions \
    -H "Content-Type: application/json" -d '{}'
# 单用户模式期望 422（schema 校验，无守卫）；AUTH_ENABLED=true 期望 401 "admin token required"

# 4. 限速（阈值取 .env.prod 的实际值，见 §0.3；会把自己这个 IP 限 60s）
N=$(grep -E '^RATE_LIMIT_PER_MIN=' .env.prod | cut -d= -f2)
for i in $(seq 1 $((N + 5))); do
    curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8888/api/v1/health
done | sort | uniq -c
# 期望：200 若干 + 末尾出现 429（响应带 Retry-After: 60）

# 5. 备份定时器 + 产物
systemctl list-timers gold-etf-analyzer-backup.timer --no-pager
ls -la data/backups/
# 期望：每天一个 gold_etf-YYYY-MM-DD.sql.gz（MySQL）或 .db（SQLite），非空

# 6. 启动日志里的 schema 结论
journalctl -u gold-etf-analyzer -n 100 --no-pager | grep -i "schema\|alembic"
# MySQL 期望："MySQL schema 校验通过：N 张表，alembic_version=…"；SQLite 期望："alembic upgrade head: ok"
```

### 1.7 日志

```bash
journalctl -u gold-etf-analyzer -f                        # 实时
journalctl -u gold-etf-analyzer -n 500 --no-pager         # 最近 500 行
journalctl -u gold-etf-analyzer-backup.service -n 50 --no-pager   # 备份（oneshot，每次跑完留一段）
```

> unit 用 `StandardOutput=journal`；仓库根目录的 `server.log` 是开发期遗留，与路径 A 无关。

### 1.8 备份与恢复

**备份**（自动 + 手动）：

```bash
bash scripts/daily_backup.sh     # 手动跑一次；自动由 timer 每天 03:00 跑
```

- 读 `.env.prod` 的 `DATABASE_URL` 自动分流（§0.1）；产物 `data/backups/gold_etf-<日期>.{sql.gz|db}`；保留 `RETENTION_DAYS=7` 天。
- **原子写**：先写 `.tmp-*` → 校验（MySQL：gzip 流完整 + dump 里 `CREATE TABLE` 数 == 库里表数；SQLite：`PRAGMA integrity_check`）→ 才 `mv` 就位；失败**一个文件都不留**。
  （V0.126.0 实测教训：旧写法在 `mysqldump` 挂掉时已把空文件创建出来，目录里留下 20 字节的假 `.sql.gz` —— 看起来像备份，其实啥也不是。）
- **凭据不进 argv**：MySQL 分支把账号密码写进 0600 临时文件，用 `--defaults-extra-file` 传入（该选项必须是**程序名之后的第一个选项**），用完即删；密码不落在 `ps`、不进日志。

**恢复 · MySQL**：

```bash
sudo systemctl stop gold-etf-analyzer
gzip -dc data/backups/gold_etf-2026-12-07.sql.gz \
    | mysql --defaults-extra-file=/path/to/0600-my.cnf gold_etf
sudo systemctl start gold-etf-analyzer
```

**恢复 · SQLite**：

```bash
sudo systemctl stop gold-etf-analyzer
sqlite3 data/gold_etf.db ".restore data/backups/gold_etf-2026-12-07.db"
sudo systemctl start gold-etf-analyzer
```

> ⚠️ **备份要验「能不能恢复」，不只看「文件在不在」**：把 dump 灌进一个临时库，逐表对行数。
> ⚠️ 校验的**截点用 UTC**：dump 文件的 mtime 是本地时区，而库里的 `created_at` 是 UTC，混用会得出"备份比数据还早"的假结论。

### 1.9 升级

```bash
git fetch --tags
git checkout <新 tag>                 # 生产不建议 git pull
uv sync --frozen
sudo systemctl restart gold-etf-analyzer
journalctl -u gold-etf-analyzer -n 50 --no-pager    # 确认启动 + schema 校验结论
```

- **MySQL**：启动只做只读校验，**不会**替你改 schema。新版加了表而库里没有 ⇒ **启动失败并点名缺表**（`MySQL 库缺表：[…]`）⇒ 按提示处理，**不要**手动跑 `alembic upgrade`：那 32 个迁移是按"从零建库"写的，在已有表的库上会 `table already exists`；中途失败还会留下半迁移 schema 且版本号已推进，再也跑不回来。
- **SQLite**：自动 `alembic upgrade head`，失败回退 `create_all`。

### 1.10 回滚

```bash
bash scripts/daily_backup.sh          # 先备份
git checkout <上一个 tag>
uv sync --frozen
sudo systemctl restart gold-etf-analyzer
```

> **MySQL 没有 `alembic downgrade` 这条路**（§0.1：MySQL 分支从不跑 Alembic）。新版若加过表 / 列，回滚代码后可能出现"代码以为有、库里没有"——只能从备份恢复，或按 §1.3 用迁移工具重建。SQLite 才可 `alembic downgrade -1`。

### 1.11 故障排查

| 现象 | 排查 |
|---|---|
| `ModuleNotFoundError: No module named 'app'` | unit 缺 `Environment=PYTHONPATH=<根>/src`（§1.2）；或 `.venv` 不在 `ExecStart` 写的路径 |
| 启动即退出，日志 `MySQL 库缺表：[…]` | 新版加了表而库没跟上；按 §1.9 处理，**别跑 alembic** |
| `Can't connect to MySQL server … (111)` | mysqld 没起 / `DATABASE_URL` 主机端口不对；备份场景见 §1.4 的 `After=mysql.service` |
| 页面打不开 / 反代 502 | `systemctl status gold-etf-analyzer`；`journalctl -u gold-etf-analyzer -n 100` |
| 持续 429 | 读 `.env.prod` 的 `RATE_LIMIT_PER_MIN`（§0.3）；反代后须 `TRUST_PROXY_HEADERS=true`，否则所有请求都算同一个 IP |
| 备份目录没有新文件 | `journalctl -u gold-etf-analyzer-backup.service`；`systemctl list-timers`；磁盘满 |
| 改了 `.env.prod` 不生效 | `sudo systemctl restart gold-etf-analyzer`（`EnvironmentFile` 只在启动时读） |
| 推送无响应 | `SMTP_*` 凭据（QQ 邮箱用授权码不是登录密码）；`SERVERCHAN_SENDKEY` 失效需重新申请 |

### 1.12 可选：Nginx 反代（LAN 备用入口）

本机 `/etc/nginx/sites-enabled/gold-etf-analyzer`（**不在仓库内**）监听 8889：`/gold/` 剥前缀后转 `127.0.0.1:8888`、`/static/` 直转、`/health` 直转 `/api/v1/health`。**主入口仍是 8888 直连**；该备用入口只适合探活，不要拿它做功能验证。

> 仓库里的 `nginx/nginx.conf` + `nginx/conf.d/gold.conf` 是**路径 B（容器内）**的配置，`upstream app:8888` 走容器网络，别混用。

---

## 2. 路径 B · Docker Compose + Nginx + Let's Encrypt（备选 / 公网）

> 仓库内文件齐备（`Dockerfile` / `docker-compose.prod.yml` / `nginx/` / `deploy/init-letsencrypt.sh`），但**本机没有 Docker，这条路径未实跑**；§2.12 列了静态阅读发现的疑点。

### 2.1 前置要求

- **服务器**：1 vCPU / 1 GB RAM / 20 GB SSD 即可（SQLite + 单进程 FastAPI）。
- **操作系统**：Ubuntu 22.04 LTS / Debian 12（与 docker-compose 镜像兼容性最好）。
- **域名**：已购买 + A 记录指向服务器公网 IP（Let's Encrypt 验证需要）。
- **Docker**：20.10+ + Compose v2。
- **公网 80/443 端口**：Nginx + Certbot 占用；App 仅暴露在 Docker 内部网络（`expose` 而非 `ports`）。

```bash
# Ubuntu 安装 Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
# 重新登录以生效 group
```

### 2.2 取代码

```bash
git clone https://github.com/surui1981/gold-etf-analyzer.git
cd gold-etf-analyzer
git checkout "$(git tag --sort=-v:refname | head -1)"   # 生产固定 tag
```

### 2.3 配置 `.env.prod`

```bash
cp .env.prod.example .env.prod
chmod 600 .env.prod
$EDITOR .env.prod
```

`.env.prod.example` 的默认值就是按这条路写的（`DATABASE_URL=sqlite+aiosqlite:////app/data/gold_etf.db`、`AUTH_ENABLED=true`、`RATE_LIMIT_PER_MIN=120`）。仍须确认：

- `ADMIN_TOKEN`：`python -c "import secrets; print(secrets.token_urlsafe(32))"`
- `CORS_ORIGINS`：`https://your-domain.com`（不要带尾斜杠）
- `AUTH_ENABLED=true` 时配套 `SESSION_COOKIE_SECURE=true` + `TRUST_PROXY_HEADERS=true`（§0.2）
- 换 MySQL 引擎时注意 §0.1 的差异（compose 的 `backup` 服务是 **SQLite 专用**）

### 2.4 签发 HTTPS 证书

```bash
# 幂等：已签发会直接退出；加 --dry-run 只验证不签发
sudo ./deploy/init-letsencrypt.sh \
    --domain gold.example.com \
    --email admin@example.com
```

脚本流程：① 临时起一个 nginx 容器占 80 端口（只挂 `nginx/nginx.conf`）→ ② `--dry-run` 验证域名 / 邮箱 / 连通性 → ③ 已签发则跳过 → ④ webroot 挑战正式签发，证书落在 `<项目根>/certbot/conf/live/<域名>/`。

> 脚本**不写 cron**；续期由 compose 的 `certbot` 服务每 12h 跑一次 `certbot renew` 负责。

### 2.5 启动

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d
```

服务清单（**4 个**）：

| 服务 | 镜像 | 端口 | 用途 |
|---|---|---|---|
| `app` | 本地构建 `Dockerfile` → `gold-etf-analyzer:v0.72.0` | `expose 8888`（仅容器网） | FastAPI；healthcheck `start_period=40s` |
| `nginx` | `nginx:1.27-alpine` | 80 / 443 | 反代 + `/static/` 直出；`depends_on: app (service_healthy)` |
| `certbot` | `certbot/certbot` | - | 每 12h `certbot renew` |
| `backup` | `alpine:3.20` | - | SQLite 每日 `.backup`（**仅 SQLite**） |

> 镜像 tag 写死 `v0.72.0`，升级时须同步改 `docker-compose.prod.yml`（见 §2.12）。

### 2.6 验证

```bash
# 1. 健康检查（走 HTTPS；80 端口会 301 到 443）
curl -fsS https://gold.example.com/api/v1/health
# 期望：{"status":"ok","app":"gold-etf-analyzer","env":"prod",...}

# 2. HTTPS 头
curl -I https://gold.example.com
# 期望：HTTP/2 200；HSTS / X-Frame-Options / X-Content-Type-Options 头齐全

# 3. 写端点守卫 → 见 §0.2（单用户模式 422；AUTH_ENABLED=true 时 401 "admin token required"）

# 4. 限速 → 见 §0.3（阈值取 .env.prod 的 RATE_LIMIT_PER_MIN）

# 5. 证书过期时间
echo | openssl s_client -connect gold.example.com:443 2>/dev/null | openssl x509 -noout -dates
# 期望：notAfter 距今 ≥60 天（首次签发 90 天，certbot 服务续期到 ≥60）

# 6. 备份文件（在 named volume 里，宿主机 `backups/` 目录是空的）
docker compose -f docker-compose.prod.yml exec backup ls -la /backups
# 期望：gold_etf-YYYY-MM-DD.db 每日一个
```

### 2.7 日志

```bash
docker compose -f docker-compose.prod.yml logs -f app        # 单服务实时
docker compose -f docker-compose.prod.yml logs -f            # 全部服务
docker compose -f docker-compose.prod.yml logs --tail 500 app
```

### 2.8 备份与恢复（SQLite）

备份由 `backup` 服务每天跑一次 `sqlite3 /app/data/gold_etf.db ".backup /backups/gold_etf-<日期>.db"`，落在 named volume `backups`。

恢复（数据在 named volume 里，宿主机路径不可见；volume 名前缀 = compose 项目名）：

```bash
docker compose -f docker-compose.prod.yml stop app
docker run --rm \
    -v gold-etf-analyzer_app_data:/app/data \
    -v gold-etf-analyzer_backups:/backups \
    alpine:3.20 sh -c \
    'apk add --no-cache sqlite >/dev/null && sqlite3 /app/data/gold_etf.db ".restore /backups/gold_etf-2026-09-21.db"'
docker compose -f docker-compose.prod.yml start app
```

> ⚠️ 不能直接 `docker compose run backup …`：`backup` 服务把 `app_data` 挂成**只读**（`:ro`），恢复需要可写。
> ⚠️ 用 MySQL 引擎时这个 `backup` 服务**指望不上**，改用 `scripts/daily_backup.sh`（§1.8）。

### 2.9 升级

```bash
git fetch --tags
git checkout <新 tag>
docker compose -f docker-compose.prod.yml build app
docker compose -f docker-compose.prod.yml up -d app
```

> SQLite 引擎下 `main.lifespan` 启动时自动跑 `alembic upgrade head`；失败回退 `create_all`（仅创建缺失表，不修改 schema）。MySQL 引擎见 §0.1 / §1.9。

### 2.10 回滚

```bash
docker compose -f docker-compose.prod.yml down
git checkout <上一个 tag>
docker compose -f docker-compose.prod.yml build app
docker compose -f docker-compose.prod.yml up -d
```

> 数据库结构不向下兼容时（如 drop column），需手动 `alembic downgrade -1` —— **仅 SQLite**（§0.1）。

### 2.11 故障排查

| 现象 | 排查 |
|---|---|
| App 启动报 `ModuleNotFoundError: aiosmtplib` | 多阶段 build 没成功；`docker compose -f docker-compose.prod.yml build --no-cache app` |
| 502 Bad Gateway | `app` 还没起；等 40s（`start_period`）后重试 |
| 403 Forbidden on `/` | CORS 域名不匹配；检查 `CORS_ORIGINS` |
| 证书续期失败 | `docker compose -f docker-compose.prod.yml logs certbot`；常见原因：80 端口被占 |
| 备份失败 | `docker compose -f docker-compose.prod.yml logs backup`；常见原因：磁盘满 |
| 持续 429 | 读 `.env.prod` 的 `RATE_LIMIT_PER_MIN`（§0.3）；确认 `TRUST_PROXY_HEADERS=true` |
| 推送无响应 | `SMTP_*` 凭据；QQ 邮箱用授权码不是登录密码；`SERVERCHAN_SENDKEY` 失效需重新申请 |

### 2.12 已知疑点（静态阅读得出，**未实跑验证**）

1. **证书路径不匹配**：`init-letsencrypt.sh` 把证书写到 `<项目根>/certbot/conf`（宿主机 bind 路径），而 `docker-compose.prod.yml` 用的是 named volume `certbot_conf` ⇒ 脚本签出的证书在容器里可能看不到。需二选一对齐（compose 改 bind mount，或脚本输出指向 volume）。
2. **临时 nginx 没有 `server {}`**：脚本起 ACME 用的临时 nginx 只挂了 `nginx/nginx.conf`，没挂 `conf.d/` ⇒ `include /etc/nginx/conf.d/*.conf` 落空，80 端口上可能没有任何 `server` 块，webroot 挑战无处可达。
3. **`nginx/conf.d/gold.conf` 是占位符**：`server_name` 与证书路径都写死 `gold.example.com`，`.env.prod` 里的 `DOMAIN` 并不会被它读取 —— 部署前必须手改这个文件。
4. **镜像 tag 写死** `gold-etf-analyzer:v0.72.0`，升级要同步改 compose。

---

## 3. 安全清单

部署前确认：

- [ ] `.env.prod` 权限 `600`，仅属主可读
- [ ] `ADMIN_TOKEN` ≥32 字符（`secrets.token_urlsafe(32)`）
- [ ] `DEBUG=false`
- [ ] `CORS_ORIGINS` 用具体来源，不用 `*`
- [ ] 公网部署：`AUTH_ENABLED=true` + `SESSION_COOKIE_SECURE=true` + `TRUST_PROXY_HEADERS=true`（§0.2）
- [ ] 服务器防火墙（ufw）只开 22 / 80 / 443（LAN 部署只放行内网）
- [ ] SSH 改用 key 登录，禁用密码
- [ ] 自动安全更新启用：`unattended-upgrades`
- [ ] 备份目录（路径 A `data/backups/` / 路径 B `backups` volume）不在 git 仓库，定期异地拷贝
- [ ] **恢复演练**：至少一次把备份灌进临时库、逐表对行数（§1.8）

---

## 附录 A · Caddy 替代 Nginx

> ⚠️ 旧版文档称 `deploy/Caddyfile` 是 starter —— **该文件不在仓库里**（`deploy/` 只有 `init-letsencrypt.sh` 与 `systemd/`）。下面是旧文档里的示例，**未落盘、未验证**：

```caddyfile
gold.example.com {
    encode zstd gzip
    reverse_proxy app:8888
    handle /static/* {
        root * /usr/share/caddy/static
        file_server
    }
}
```

Caddy 镜像仅 1 个容器，比 nginx + certbot 简洁，但运维生态不如 nginx 普及。

---

## 附录 B · 本次重排（2026-12-07）修正的口径

| 旧文档（V0.72.0，2026-10-18） | 实际 / 现文档 |
|---|---|
| 写死 `git checkout v0.72.0`、镜像 `gold-etf-analyzer:v0.72.0` | 用 `git tag --sort=-v:refname \| head -1`；镜像 tag 见 §2.12 |
| "服务清单（5 个）" | compose 里是 **4 个**服务；`backup` 镜像是 `alpine:3.20`，不是应用镜像 |
| 验证 3 期望 `401 admin token required` | 单用户模式实测 **422**（无守卫，§0.2）；401 只在 `AUTH_ENABLED=true` 时出现 |
| 限速"前 120 个 200"、排查"调到 240" | 代码默认 **600**，以 `.env.prod` 为准（§0.3） |
| "V0.71.0+ 启动自动跑 `alembic upgrade head`，失败回退 `create_all`" | **只对 SQLite**；MySQL 只读校验，绝不跑 Alembic（§0.1） |
| 回滚 "`alembic downgrade -1`" | MySQL 不适用（§1.10） |
| "脚本会写 cron 每日 03:00 续期" | 脚本不写 cron；续期由 compose `certbot` 服务每 12h 一次（§2.4） |
| 备份验证 `ls -la backups/`、恢复 `sqlite3 data/… ".restore backups/…"` | 备份在 named volume 里，宿主机路径不可见（§2.6 / §2.8） |
| "`deploy/Caddyfile` 是 starter" | 文件不存在（附录 A） |
| 备份 / 恢复 / 日志只有 compose（SQLite）版 | 补 systemd + MySQL 版与 `journalctl`（§1.7 / §1.8） |
| 全文只有 Docker 一条路径 | 生产实际是 systemd + MySQL；Docker 降为路径 B |
