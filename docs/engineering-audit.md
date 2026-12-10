# 工程化现状审计（2026-12-10）

> **目标读者**：开发者（项目所有者）｜ **状态**：审计快照 ｜ **审计时基线**：V0.128.7（`3fb56cb`）
>
> 本文件是**一次实跑审计**的结论，不是规划。每一项都标注了**证据来源**（命令 / 实测输出），
> 便于复核时重跑而不是相信本文。复现命令写在各节末尾。
>
> ⚠️ 本文件**不含任何未实施的方案**——方案另见 [roadmap.md](roadmap.md) 与本文件末尾的
> 「按优先级排序的改进项」。

---

## 〇、一句话结论

**工程的"骨架"已经很完整**（16 道自研门禁 + CI + 141 个端点 + 2316 个用例），
**但存在 3 个"结构性问题"会让门禁的绿色失去意义**：

| # | 问题 | 后果 | 严重度 |
|---|---|---|---|
| **P1** | **测试库用 `create_all` 建表（ORM 定义），生产库用另一条路径建表** | ORM 与真实库的差异**永远测不出来**；实测生产 MySQL 的 `users` 表**缺 `role` 列** ⇒ 线上 3 个端点 500 | **P0 · 正在发生** |
| **P2** | **CI 不跑生产同款 schema**，也不跑迁移链 | 生产库的 schema 从不被 CI 验证过 | P0 根因 |
| **P3** | **7/16 门禁只在手动跑**，README 写"CI 跑 7 道"（实际 9 道） | 门禁覆盖面的声明与事实脱节 | P1 |

---

## 一、Git 与版本现状

| 项 | 实测值 | 采集命令 |
|---|---|---|
| 当前版本 | `0.128.7`（`pyproject.toml` / `src/app/__init__.py` / `uv.lock` / `static/sw.js` 四处一致） | `grep version pyproject.toml` |
| HEAD | `3fb56cb`（2026-12-06） | `git log -1` |
| **本地领先远端** | **1 个 commit**（`3fb56cb` V0.128.7 **未推送**） | `git log --oneline origin/main..HEAD` |
| 标签总数 | 132 | `git tag \| wc -l` |
| 提交总数 | 523（2026-08-30 起，≈3.5 个月） | `git rev-list --count HEAD` |
| 近 90 天提交 | 495（**占总量 95%**） | `git log --since='90 days ago' --oneline \| wc -l` |
| 近 200 条提交类型 | `docs` 68 / `feat` 49 / `fix` 43 / `chore` 23 / `test` 13 / `ci` 2 | `git log -200 --format='%s'` |
| 分支 | 只有 `main`（无长期分支）；**历史 PR merge 数 = 0** | `git branch -a` / `git log --merges` |

### 值得注意的三点

1. **`docs` 是提交类型第一名（68 条 > `feat` 49）**。文档密度是优点，但也说明**代码与文档的比例失衡**：文档 11,184 行 + CHANGELOG 3,226 行 ≈ 代码 77,566 行的 **19%**。
2. **PR 流程从未使用过**（0 次 merge）。CI 配了 `pull_request` 触发器，但**从未在 PR 上跑过** ⇒ 该触发器路径是**未验证代码**。
3. **单分支直推 main** ⇒ 没有 review 闸门，CI 只在**合入后**才知道坏了。

---

## 二、代码规模与分层

| 层 | 文件 | 行数 | 说明 |
|---|---|---|---|
| `src/app/services` | 53 | **18,603** | 最大的一层（占 src 的 43%），含 `trend.py` 1,229 行、`scheduler.py` 948 行 |
| `src/app/repositories` | 33 | 10,162 | `market_data.py` 1,349 / `market_providers.py` 1,307 |
| `src/app/api` | 30 | 4,262 | 141 个操作（120 paths） |
| `src/app/schemas` | 31 | 4,471 | 203 个 schema |
| `src/app/models` | 21 | 2,005 | **24 张表** |
| `src/app/middleware` | 6 | 810 | |
| `static/` 前端 | 23 HTML + 37 JS | 34,052 | **无构建步骤、无 TS、无 lint** |
| `tests/` | 128 文件 | 41,191 | **2316（CI 口径）/ 2366（全量）** |
| `migrations/versions` | 31 | — | 单链（含 1 merge + 2 占位） |
| `scripts/` | 109 | — | **16 个真门禁 + 63 个一次性调试脚本** |
| `docs/` | 34 md | 11,184 | + CHANGELOG 3,226 行 |

**依赖**：19 个运行时依赖，锁文件 84 个包。**没有 dependabot / renovate**。

### 单文件最大的 5 个（`src`）

```
1349  repositories/market_data.py
1307  repositories/market_providers.py
1229  services/trend.py
 948  services/scheduler.py
 898  main.py
```

---

## 三、🔴 P0：生产库 schema 与 ORM 脱节 ⇒ 线上 3 个端点 500

### 3.1 实测现象

在**运行中的生产服务**（`192.168.0.204:8888`，systemd + MySQL 8）上扫全部 90 个 GET 端点：

```
=== 500 的端点 ===
/api/v1/auth/me
/api/v1/admin/users
```

再加上写端点：

```
POST /api/v1/auth/register  → 500
  OperationalError: (1054, "Unknown column 'role' in 'field list'")
```

journal 里的完整报错：

```
sqlalchemy.exc.OperationalError: (1054, "Unknown column 'users.role' in 'field list'")
[SQL: SELECT users.id, users.email, users.display_name, users.password_hash,
      users.`role`, users.is_active, users.created_at, users.updated_at, users.last_login_at
 FROM users ORDER BY users.id]
```

### 3.2 根因：ORM 与真实库的 `users` 表是**两张不同的表**

把 ORM 的 `Base.metadata` 与生产 MySQL 的 `information_schema` 逐列对账：

| | ORM（`src/app/models/user.py`） | 生产 MySQL `users` |
|---|---|---|
| 登录名 | `email VARCHAR(255)` NOT NULL UNIQUE | `username VARCHAR(64)` NOT NULL UNIQUE |
| 角色 | **`role VARCHAR(16)` NOT NULL** | **无此列** ❌ |
| 邮箱 | — | `email VARCHAR(255)` **可空** |
| 多余列 | — | `is_default` |
| 其他 | `display_name` / `password_hash` / `is_active` / 时间戳 | 同 |

**逐列对账结果（ORM 24 表 vs MySQL 24 表）：**
- **缺 1 列（会 500）**：`users.role`
- **多 3 列**：`users.username`、`users.is_default`、`telemetry_events.client_ts`
- **可空性差异 5 处**：`analysis_records.user_id`、`news_scores.user_id`、`news_scores.scored_at`、`push_subscriptions.user_id`、`users.email`（ORM 说 NOT NULL，MySQL 说可空）

### 3.3 为什么 `alembic_version` 说一切正常

生产 MySQL 的 `alembic_version = t2u3v4w5x6y`，**正好等于 `alembic heads` 的 head**。
但拿一个"有 `users` 表"的库跑 `alembic upgrade head`，会在 V0.75.0 那个迁移上炸：

```
sqlite3.OperationalError: table users already exists
```

⇒ **V0.75.0 的 `d5f81a3c9b47`（建 `users` 表）在真实库上从未成功执行过**，
而版本号却越过了它（`op.create_table` 无 `has_table` 守卫）。

**同一个洞在开发 SQLite 上也一样**：`data/gold_etf.db` 的 `users` 列是
`[id, username, email, password_hash, display_name, is_active, is_default, created_at, updated_at, last_login_at]` —— **同样没有 `role`**。

而**迁移链跑出来的新库是对的**（`alembic upgrade head` 到空库 → `users` 有 `role`、无 `username`）。
⇒ 三条路径给出**三种不同的 `users` 表**：

```
迁移链新建的库  → email + role        ✅ 与 ORM 一致
开发 SQLite      → username + 无 role  ❌ 与 ORM 不一致（线上 500）
生产 MySQL       → username + 无 role  ❌ 与 ORM 不一致（线上 500）
```

### 3.4 为什么 2316 个测试用例全绿

`tests/conftest.py` 用 **`Base.metadata.create_all` 建表**：

```python
await conn.run_sync(Base.metadata.drop_all)
await conn.run_sync(Base.metadata.create_all)
```

⇒ 测试库**永远等于 ORM 定义** ⇒ **测试不可能发现 ORM 与真实库的差异**。

而且 `tests/test_dependencies/test_main_app.py` 里那个
`test_fallback_survives_role_column_missing` 用例**主动模拟了"DB 缺 role 列"**，
并断言 `require_user` 能兜住——**它只兜住了 `require_user` 一条路径**：
`/auth/me` 走的是 `UserOut.model_validate(user)`（Pydantic 读 `created_at` / `last_login_at` →
`DetachedInstanceError`），`/admin/users` 走的是 `select(User)` 全列（→ 1054）。

**⇒ 门禁与测试都"绿"，而线上两个端点在 500。**

### 3.5 影响面

| 影响 | 说明 |
|---|---|
| `/api/v1/auth/me` 500 | 单用户模式下 `auth.js` 的 `fetchMe()` 失败 ⇒ 走 `.catch` ⇒ **跳转到登录页**（`location.replace(LOGIN_PAGE)`）。当前 `AUTH_ENABLED=false`（`.env.prod` 里**没有这个键** ⇒ 取默认 `false`）⇒ `boot()` 在 `!s.authEnabled` 分支就 return 了，**不会**调 `fetchMe()` ⇒ **当前生产未触发**。但 `AUTH_ENABLED=true` 一开就会立刻炸。 |
| `/api/v1/admin/users` 500 | `/static/admin/users.html` 页面的数据源。同上，单用户模式下该页从顶栏进不去（`auth.js:452` 的跳转按钮只在已登录态渲染）⇒ **当前生产未触发**。 |
| `POST /api/v1/auth/register` 500 | 注册路径必然 INSERT `role` ⇒ **必然炸**。当前 `AUTH_ENABLED=false` + 已有 1 个用户 ⇒ 注册本来就不该开放，但**端点没挡住**，是"先撞 500"而不是"返回 401"。 |
| 开发环境 | 同样两个端点 500（用 `data/gold_etf.db` 实测确认）。 |

### 3.6 复现命令

```bash
# 生产（运行中）
for p in /api/v1/auth/me /api/v1/admin/users; do
  curl -s -o /dev/null -w "$p -> %{http_code}\n" "http://127.0.0.1:8888$p"
done
# → 500 / 500
journalctl -u gold-etf-analyzer -n 50 --no-pager | grep "Unknown column"

# ORM vs 生产库逐列对账（本文件 §3.2 的脚本）
# 开发 SQLite
.venv/bin/python -c "
import sqlite3; c=sqlite3.connect('data/gold_etf.db')
print([r[1] for r in c.execute('PRAGMA table_info(users)')])"
# → 没有 'role'
```

---

## 四、🔴 P1：CI 不验证生产同款 schema

| 项 | 实测 |
|---|---|
| CI 里的数据库 | **只有 SQLite**（`uv sync` + `pytest`，无 MySQL service 容器） |
| CI 跑迁移链吗 | **不跑**。`grep alembic .github/workflows/ci.yml` → 0 命中 |
| CI 跑 `check_routes.py` 吗 | **不跑**（它在"仅手动"名单里） |
| CI 跑 `migrate_sqlite_to_mysql.py` 吗 | **不跑** |

⇒ **生产用的那条建库路径（迁移脚本）在 CI 里从未被执行过。**

---

## 五、🟡 门禁覆盖面：16 道里 CI 跑 9 道，README 写 7 道

| 门禁 | 在 CI？ | 备注 |
|---|---|---|
| `check_static_js.py` | ✅ 直接跑 | |
| `check_docs_claims.py` | ✅ 直接跑 | |
| `check_pwa_assets.py` | ✅ 直接跑 | |
| `check_links.py` | ✅ 直接跑 | |
| `check_version_sync.py` | ✅ 直接跑 | |
| `check_deps.py` | ✅ 直接跑 | |
| `check_i18n_keys.py` | ✅ 直接跑 | |
| `check_readme_facts.py` | ✅ 直接跑 | |
| `check_cluster_render.mjs` | ✅ 经 pytest 包 | ubuntu-latest 自带 node |
| `check_freshness_consistency.py` | ❌ 手动 | 实跑 **PASSED** |
| `check_routes.py` | ❌ 手动 | 实跑 **PASSED**（22 条路由） |
| `check_nav_context.mjs` | ❌ 手动 | 实跑 **21 passed** |
| `check_v084.mjs` | ❌ 手动 | 实跑 **27 passed** |
| `check_v084_interactive.mjs` | ❌ 手动 | 实跑通过 |
| `check_v085.mjs` | ❌ 手动 | 实跑 **51 passed**，**耗时 138 秒** |
| `check_v086.mjs` | ❌ 手动 | 实跑 **36 passed** |

**两处口径不一致**：

1. README `facts` 块写 **「CI 跑其中 7 道（其余手动）」** ⇒ **实际是 9 道**。
   `check_readme_facts.py` 只校"门禁总数 16"，**不校"CI 跑几道"** ⇒ 这条说明文字能长期腐化而无人发现。
2. `check_v085.mjs` 单次 **138 秒**、且**没有 `setCacheEnabled(false)`** ⇒ 正是
   [roadmap.md §5.1](roadmap.md) 记录的那个"磁盘缓存 ⇒ `page.goto` 无限期挂死"的已知形态。
   它**恰好是 goto 次数最多的一个**（9 页 × 3 语言 = 27 次 `page.goto`）⇒ **接进 CI 前必须先补这一行**。

---

## 六、🟡 其余工程化缺口

| # | 缺口 | 实测 |
|---|---|---|
| 1 | **无类型检查** | 无 mypy / pyright（`ModuleNotFoundError: No module named 'mypy'`） |
| 2 | **无覆盖率门禁** | 无 pytest-cov；`.coverage` 文件停在 **2026-10-11**（陈旧）；CI 不产覆盖率 |
| 3 | **无依赖更新自动化** | 无 `.github/dependabot.yml` / `renovate.json`；84 个锁包手工维护 |
| 4 | **无 pre-commit** | 无 `.pre-commit-config.yaml` ⇒ 本地提交前无任何自动检查 |
| 5 | **无 nightly job** | CI 无 `schedule:` ⇒ 联网 fetcher（irfcl / h15）**永远不在 CI 跑**（CI 头部注释里的 "TODO V0.67.x" 至今未做） |
| 6 | **无 release workflow** | tag 只触发 `docker-build` job（build + smoke test），**不推 GHCR、不建 GitHub Release** |
| 7 | **可观测性只有 trace_id** | 无 Prometheus / Sentry / OpenTelemetry；日志是纯文本非结构化；**health 端点不探 DB**（`/api/v1/health` 只回 3 个常量字段） |
| 8 | **单进程 uvicorn** | 无 `--workers`、无 gunicorn；对 LAN 单用户够用，但**没有横向扩展路径** |
| 9 | **无分页一致性** | 各端点分页参数各写各的（`limit/offset` vs `page/page_size`），无统一基类 |
| 10 | **63 个一次性调试脚本**与 16 个门禁混在 `scripts/` | 目录前缀已区分（`_diag_*` / `_verify_*` vs `check_*`），但 `check_*` 之外的真门禁命名不统一（`_verify_*.mjs` 有 36 个是浏览器门禁） |
| 11 | **`get_settings()` 只读 `.env`** | 手动跑脚本会连**开发 SQLite** 而非生产 MySQL（V0.126.0 已知问题，仍在） |

---

## 七、按优先级排序的改进项

### P0 · 先止血（生产正在 500）

| # | 事项 | 说明 |
|---|---|---|
| **A1** | **决定 `users` 表的权威形状** | 三条路径三张表。**必须先拍板**：以 ORM（`email` + `role`）为准，还是以存量库（`username`）为准？存量数据只有 1 行（`id=1, username='owner'`），改造成本低 |
| **A2** | **改生产 MySQL 与开发 SQLite 到权威形状** | 加/删列 + 迁 `id=1` 那行的数据（`username='owner'` → `email` + `role='owner'`）。**生产库改动必须走 `scripts/migrate_sqlite_to_mysql.py` 或等价的手工 DDL**（MySQL 分支禁跑 alembic） |
| **A3** | **修 `d5f81a3c9b47` 迁移** | 它 `op.create_table('users')` 无 `has_table` 守卫 ⇒ 在已有 `users` 的库上必炸。加守卫（照 `b4c6d8e2f0a1` / `a3f2c1d5e6f7` 的写法） |
| **A4** | **加一条"ORM ↔ 真实库列级对账"门禁** | 至少在 CI 里跑：**迁移链建出的库** vs **ORM metadata** 逐列比对，缺列/多列/可空性差异都报红。这是 §3.4 那个"绿着"的洞的直接堵法 |

### P1 · 让门禁真的可信

| # | 事项 |
|---|---|
| **B1** | **CI 增加一条「迁移链建库 → 跑测试」的工作流**（用 `alembic upgrade head` 建库，而不是 `create_all`）⇒ 迁移链与 ORM 的一致性从此被 CI 守着 |
| **B2** | **CI 增加 MySQL 服务容器**，至少让「方言敏感」的那批测试（upsert / 时间分组 / 默认值）在真 MySQL 上跑一遍 |
| **B3** | **把 7 道手动门禁接进 CI**（`check_routes` / `check_freshness_consistency` / `check_nav_context` / 4 个 `check_v08*`）。⚠️ 前置：`check_v085.mjs` 需先补 `setCacheEnabled(false)`（否则 27 次 goto 会挂）并评估 138 秒的耗时 |
| **B4** | **修 README 的"CI 跑 7 道"**（实际 9）⇒ 并**扩展 `check_readme_facts.py`**，让它也校"CI 实际跑几道"（而不是只校总数），否则这类说明会再次腐化 |

### P2 · 常规工程化

| # | 事项 |
|---|---|
| **C1** | 引入 **mypy / pyright**（建议先 `--ignore-missing-imports` 宽松模式，只拦新错） |
| **C2** | 引入 **pytest-cov + 覆盖率阈值**（先记录基线，再逐步抬） |
| **C3** | **dependabot**（pip + github-actions + npm） |
| **C4** | **pre-commit**（至少 ruff + 改过的门禁） |
| **C5** | **CI 加 nightly**（跑联网 fetcher + 迁移链 + MySQL 方言） |
| **C6** | **health 端点探 DB**（现在只回常量 ⇒ DB 挂了健康检查仍报 ok，`docker-compose` 的 healthcheck 同理） |
| **C7** | **发版流程文档化**（当前无 CONTRIBUTING / RELEASE 文档，发版步骤散在各文档与记忆里） |

---

## 八、附：本审计未覆盖

- **未跑全量 pytest**（2316 例历史实测 10–90 分钟，本次为审计未等）。
- **未验证 7 道手动门禁在 CI 环境（干净容器）下的行为**（本地跑已全部通过，但 `check_v085.mjs` 的 138 秒与磁盘缓存问题在 CI 上表现未知）。
- **未测 Docker 路径**（本机无 Docker）。
- **未做性能压测**（单进程 uvicorn 在并发下的表现未量化）。

---

## 九、复核方法

本文件的每个数字都有对应命令。要复核，请**重跑命令而不是相信本文**
（对应 [roadmap.md §五](roadmap.md) 的元教训："文档里的『红』也会腐化"）。

```bash
# 版本与 git
grep version pyproject.toml && git log -1 --oneline && git tag | wc -l
git log --oneline origin/main..HEAD          # 未推送的 commit

# 门禁覆盖面
grep -c "check_" .github/workflows/ci.yml
ls scripts/check_*.py scripts/check_*.mjs | wc -l

# ORM vs 生产 MySQL 列级对账 —— 见 §3.2 的脚本
```

**审计日期**：2026-12-10 ｜ **基线**：`3fb56cb` / V0.128.7 ｜ **生产环境**：systemd + MySQL 8.0.46
