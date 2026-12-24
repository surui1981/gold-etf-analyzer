# 工程化改进计划（V0.129.0 起）

> **目标读者**：开发者（项目所有者）｜ **状态**：待实施 ｜ **制定日期**：2026-12-10
> **基线**：V0.130.1 ｜ **依据**：本文件 §〇 的**实跑审计快照**（2026-12-10）
>
> 本文件是**方向性计划**：说清「先做什么、为什么、怎么验证、什么时候算完」。
> 逐条的实施细节（具体 DDL / 函数签名 / 命令）留在各 commit 的 message 里，不在这里铺开。
>
> **进度**：§二 P0 与 §三 P1 **已全部完成并发布**（V0.129.0 / V0.129.1 / V0.130.0 / V0.130.1）；
> §五 P2 与 §8.2.1 的 X1 **待做**。已完成的条目在表里标了版本号。
>
> ⚠️ 本计划与 [roadmap.md](roadmap.md) 的分工：roadmap 是**产品能力**路线（做什么功能），
> 本文件是**工程质量**路线（让功能做得住）。两者互不替代。

---

## 〇、一句话

**这个项目的"功能"已经足够，"地基"有三处裂缝**：① 生产库的 `users` 表与 ORM 脱节 ⇒ 线上 3 个端点 500；
② 测试库永远等于 ORM ⇒ 这类脱节**结构上测不出来**；③ 16 道门禁里 CI 只跑 9 道，README 还写 7 道。

> ✅ **这三处已在 V0.129.0 / V0.130.0 补上**（drift 门禁 + 迁移链测试模式 + 17/17 全在 CI 里跑）。

**本计划的全部内容 = 堵这三处裂缝，外加把常规工程化补齐。**

---

## 〇、审计快照（2026-12-10 · 实跑）

> 本计划的所有条目都来自一次**实跑审计**（不是读代码猜的）。
> 审计的结论已全部并入本文件 ⇒ 独立文档已删除；下面是压缩后的**现状 + 当时的发现 + 现在的状态**。

### 当时的规模（审计时实测）

| 项 | 实测 |
|---|---|
| git tag / 提交 | 132 个 / 523 个提交（2026-08-30 起 3.5 个月） |
| `src/` 规模 | **43,514 行** / 188 个 py 文件（`services` 18.6k / `repositories` 10.2k / `api` 4.3k） |
| 前端 | 23 个 HTML + 37 个 JS = 34,052 行（**零构建步骤**） |
| 测试 | 128 个文件 / 41,191 行 / **2,316 用例**（CI 口径） |
| 端点 | **141** 个操作 / 120 paths / 203 schema |
| 门禁 | **16** 道自研（`scripts/check_*`）—— 骨架其实很完整 |
| 单文件最大 | `market_data.py` 1349 / `market_providers.py` 1307 / `trend.py` 1229 / `scheduler.py` 948 / `main.py` 898 |

### 三处「让门禁的绿色失去意义」的裂缝 —— **现已全部关闭**

| # | 裂缝 | 当时的严重度 | 关闭于 |
|---|---|---|---|
| ① | 生产 `users` 表与 ORM 脱节 ⇒ **三个端点 500** | 🔴 线上正在发生 | **V0.129.0**（代码侧）+ **V0.129.1**（生产库定向 ALTER） |
| ② | **CI 不验证生产同款 schema**（测试库永远等于 ORM） | 🔴 结构性 | **V0.130.0**（`schema-migration` job + `check_schema_drift.py`） |
| ③ | 16 道门禁**CI 只跑 9 道** | 🟡 | **V0.130.0**（⇒ **17/17 全在 CI 里跑**） |

### 审计当时还记下、至今仍成立的观察

- **`docs` 是提交类型第一名**（近 200 条里 68 条 docs > 49 条 feat）⇒ 文档密度是优点，
  但也曾让**代码与文档的比例失衡**（本轮已把 `docs/` 的逐版本重复记录清掉约 1,100 行）。
- **PR 流程从未使用过**（历史 merge PR 数 = 0）⇒ CI 的 `pull_request` 触发路径**至今未在真实 PR 上验证过**。
- **单分支直推 main** ⇒ 没有 review 闸门，CI 只在**合入后**才知道坏了。

---

## 一、决策（已拍板）

| 决策 | 结论 | 理由 |
|---|---|---|
| **D1** `users` 表的权威形状 | **以 ORM + 迁移链为准**（`email` + `role`） | 认证代码（`services/auth.py` / `repositories/user.py` / `schemas/auth.py`）全部按 `email` 当登录名、`role` 分 owner/member 写；31 个迁移跑出来就是这个形状；存量只有 1 行**未初始化的占位行**（`password_hash='!uninit!'`、`email=NULL`），无真实用户数据 |
| **D2** 覆盖范围 | **P0 + P1**（先止血与堵漏，再让门禁可信）；P2 常规工程化列在第五节但**排在 P1 之后** | P0/P1 都有实测判据、能独立验证；P2 是"锦上添花"，不该抢跑 |
| **D3** 生产 MySQL 怎么改 | **先备份 → 演练 → 再改**（§三 D 的安全前置） | 生产库是**唯一的真数据**（`telemetry_events` 8.9 万行、`daily_macro_factors` 2 万行），且 MySQL 分支**禁跑 Alembic**、迁移脚本是**全量替换**（会 drop 全部表）⇒ 只能做**定向 ALTER** |
| **D4** 计划落点 | 新建 `docs/engineering-plan.md`（本文件），**不改 roadmap.md 的产品条目** | 两份路线各管一件事，避免 roadmap 继续膨胀（已 819 行） |

---

## 二、P0 · 止血（生产正在 500）

> 目标：**让线上 3 个 500 端点恢复**，并让同类缺陷**下次必被 CI 拦住**。

### A · 收敛 `users` 表（三张表 → 一张）

**要达成**：ORM、迁移链、开发 SQLite、生产 MySQL 的 `users` 表**列集合完全一致**。

```
目标形状（= ORM = 迁移链）：
  id, email(unique), display_name, password_hash, role, is_active,
  created_at, updated_at, last_login_at
现状：
  开发 SQLite / 生产 MySQL = id, username, email(nullable), password_hash,
                            display_name, is_active, is_default, created_at,
                            updated_at, last_login_at   ← 缺 role，多 username/is_default
```

**做法**：

1. **新增一个 Alembic revision**（`u3v4w5x6y7z_*`，接在 `t2u3v4w5x6y` 之后），
   把 legacy 形状收敛到 ORM 形状。**只跑 SQLite**（MySQL 由第 2 步单独处理）。
   - 走 `op.batch_alter_table("users", recreate="always")`——**必须**用重建模式：
     实测 SQLite 直接 `ALTER TABLE ... DROP COLUMN username` 会失败
     （`error in table users after drop column: no such column: username`，
     因为 `uq_users_username` 唯一约束建了自动索引）。
   - 幂等守卫沿用房规：`sa.inspect(op.get_bind()).get_columns("users")` 判列是否存在，
     已是目标形状就直接 return（照 `a3f2c1d5e6f7` 的 `_has_column` / `t2u3v4w5x6y` 的 `_columns`）。
   - 存量行处理：`username` → `email`（占位行的 `username='owner'` 不是合法邮箱，
     而 `email` 列在 ORM 里是 NOT NULL UNIQUE ⇒ 需给一个能通过
     `validate_email`（`^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$`）的值，
     建议 `owner@localhost.local`），`role` 填 `owner`，
     `password_hash` 保持 `!uninit!` 不动（登录仍不可用，与现状一致）。
   - `downgrade()` 反向收敛（加回 `username`/`is_default`、删 `role`）。

2. **修 `d5f81a3c9b47` 的无守卫 `create_table`**：加 `_table_exists()` 守卫
   （照 `b4c6d8e2f0a1` / `a3f2c1d5e6f7` 的写法）。
   **这是本次事故的根因之一**：真实库上 `op.create_table("users")` 会炸
   `table users already exists`（已实测复现），而 `alembic_version` 却一路标到了 head。

3. **开发 SQLite**：跑新 revision 收敛（`data/gold_etf.db`，1 行 users 数据，无损失）。

4. **生产 MySQL**：**定向 ALTER**，不走 Alembic、不走全量替换脚本。
   - ⚠️ **不能用 `scripts/migrate_sqlite_to_mysql.py --apply`**：它是
     「drop 全部目标表 → 重建 → 灌数」，且**源就是开发 SQLite**——
     而开发 SQLite 此刻还是 legacy 形状 ⇒ 搬过去还是错的。
   - 用 `mysql` 直接 ALTER（应用账号 `gold_etf_app` 对 `gold_etf.*` 有 ALL PRIVILEGES，已核实）：
     `ADD COLUMN role` → 回填 `email`/`role` → `MODIFY email ... NOT NULL` →
     `DROP INDEX uq_users_username` → `DROP COLUMN username` → `DROP COLUMN is_default`。
   - ⚠️ **索引名差异**：生产是 `uq_users_email`，迁移链建的是 `ix_users_email`
     （ORM 的 `unique=True, index=True` ⇒ SQLAlchemy 默认名 `ix_users_email`）。
     语义等价、名字不同 ⇒ **drift 门禁要比「列 + 唯一性」，不比索引名**。
   - ✅ **实测确认**：按上面这套 ALTER 走完后，生产库与 ORM 的**破坏性差异归零**
     （实测分类：破坏性从 2 处 → 0 处，见 §六 ③ 的判据）。

5. **补 `LEGACY_USER`（id=1）行的创建**：代码里**根本没有**创建它的地方
   （`main._bootstrap_default_user` 只在注释里被引用，`src/app/dependencies.py:602`、
   `tests/test_dependencies/test_main_app.py:399`）。生产那行是**史前代码**写的。
   → 在 `src/app/main.py` 加一个幂等的 `_bootstrap_default_user()`（照
   `_ensure_default_account()` 的写法与位置），保证任何新库/新环境都有 id=1 行。

### B · 修两处**与 schema 无关**的独立缺陷

**这处必须一起修，否则 schema 修好后 `/auth/me` 仍然 500**（已在正确 schema 的库上实测）：

| 缺陷 | 位置 | 症状 | 修法 |
|---|---|---|---|
| `require_user` 的 `load_only` **漏了 `created_at`/`updated_at`/`last_login_at`** | `src/app/dependencies.py:619-626` | `UserOut.model_validate` 触发 deferred load → `DetachedInstanceError` → `/auth/me` 500 | 把这三列加进 `load_only`（**已实测验证有效**：补上后 `UserOut` 正常构造） |
| `users` 查询全列 | `src/app/repositories/user.py:38/43/53`（`get_by_id`/`get_by_email`/`list_all`）+ `src/app/api/v1/endpoints/admin.py` | legacy schema 下 `Unknown column 'users.role'` | schema 收敛后自然解决；但**这些查询也该像 `require_user` 一样容错**，否则下次漂移又炸 |

### C · 加"schema 漂移"门禁（让同类缺陷下次必被拦住）

**新增 `scripts/check_schema_drift.py`**——这是本计划里**最重要的一件**，
因为 A、B 修的是**这一次**的伤，C 修的是**这一类伤**。

| 设计点 | 决定 | 依据 |
|---|---|---|
| 比什么 | **ORM `Base.metadata` ↔ 真实库的列集合 + 唯一性 + 可空性** | 权威形状已拍板为 ORM（D1） |
| 怎么读真实列 | SQLite `PRAGMA table_info`；MySQL `information_schema.columns`（应用账号可读，已核实返回 272 列） | 仓库现成的两处先例：`migrate_sqlite_to_mysql.py::read_sqlite_schema`（:183）、`db_migrate.py::ensure_sqlite_columns`（:118） |
| 类型怎么归一 | **新写**一张 ORM 类型 → 家族（int/float/text/bool/datetime/numeric）的映射 | 仓库**没有**这个 helper：`migrate_sqlite_to_mysql.py::TYPE_MAP`（:88）是 **SQLite 声明类型字符串 → MySQL**，方向相反，用不上 |
| 比索引名吗 | **不比** | 生产 `uq_users_email` vs 迁移链 `ix_users_email` 语义等价 |
| 误报怎么办 | **显式 ALLOW 清单**（照 `scripts/check_docs_claims.py` 的 `ALLOW` dict，:44） | 房规原文：「**宁可少报也不要误报**」；已知需豁免项见下表 |
| 两种模式 | ① **CI 模式**：临时库跑**完整启动路径**（`alembic upgrade head` **+ `ensure_sqlite_columns`**）→ 与 ORM 比（**不需要 DB 服务，CI 能跑**）② **运维模式**：`--db-url` 指任意活库 | ① 是"建库路径 vs ORM"的一致性；② 是"线上库 vs ORM"的现状核查 |
| 房规 | 中文 docstring 说明**为什么**、exit 0/1、`[OK] …` / `[FAIL] N 个…：` + `  - item`、打印机器可读结论行 | 照 `check_readme_facts.py` / `check_deps.py` |

#### ⚠️ CI 模式必须复现**完整启动路径**，不能只跑 alembic

实测（迁移链建出的临时库 vs ORM）：

| 路径 | 缺列 | 多列 |
|---|---|---|
| 只跑 `alembic upgrade head` | **1**：`positions.deleted_at` | 1：`telemetry_events.client_ts` |
| **alembic + `ensure_sqlite_columns`** | **0** | 1：`telemetry_events.client_ts` |

⇒ `positions.deleted_at` 由**运行时补列**（`db_migrate.py::COLUMN_MIGRATIONS`，:51-55）提供，
**迁移链里没有**（`grep deleted_at migrations/versions/*.py` → 0 命中）。
⇒ 门禁的 CI 模式若只跑 alembic，会**误报** `positions.deleted_at` 缺失 ⇒ 正是"误报让门禁失信"的老坑。

#### 已知需豁免项（ALLOW 清单的初始内容）

| 项 | 性质 | 为什么无害 |
|---|---|---|
| `telemetry_events.client_ts` | 库里多、ORM 没有 | 迁移链 `b7c5d9e3f1a2` 建的（"客户端事件时间，仅参考"），ORM 故意不映射；可空 ⇒ INSERT 不受影响 |
| `news_scores` 的 6 处可空性差异（`notes`/`basis`/`review_note`/`backfilled`/`scored_at`/`updated_at`） | ORM NOT NULL / 链 nullable | 方向安全：ORM 总会带上值，库可空 ⇒ 不炸 |
| `alembic_version` 表 | 库有、ORM 没有 | Alembic 自己的版本账本 |
| `analysis_records.user_id` / `news_scores.user_id` / `push_subscriptions.user_id`（生产库可空、ORM NOT NULL） | 方向安全 | 同上：ORM 总会带值 |

⚠️ **"可空性差异"要分方向**（实测踩过的坑）：
- **危险方向**：**ORM 可空、库 NOT NULL 无默认** ⇒ ORM 省略该列时 INSERT 炸（MySQL 1364）。
- **安全方向**：**ORM NOT NULL、库可空** ⇒ ORM 总会带值 ⇒ 无害。
⇒ 门禁**只报危险方向**，否则每张表都会误报。

**配套**：
- `tests/test_scripts_check_schema_drift.py`——**两层断言**
  （负向：tmp_path 造坏 schema 确证能抓到；金标准：真实仓库必须通过），
  照 `tests/test_scripts_check_pwa_assets.py` 的写法。
- ⚠️ **新增 `scripts/check_*.py` 会把门禁总数从 16 变成 17** ⇒
  `check_readme_facts.py` 的 glob 是活的 ⇒ **同一批必须改 `README.md` 的 facts 块**。
- ⚠️ `check_version_sync.py` 要求 4 处版本号同步
  （`src/app/__init__.py` / `pyproject.toml` / `uv.lock` / `static/sw.js`）⇒ 发版时一起改。

### D · 生产变更的安全前置（D3 的具体化）

**在任何动生产库之前，逐条做完**：

1. `bash scripts/daily_backup.sh` —— 备份（MySQL 分支自动走 `mysqldump --single-transaction`）
2. `sudo bash scripts/verify_backup_restore.sh` —— **验"能不能恢复"**（灌临时库逐表对行数）
   ⚠️ 该脚本需要 `/etc/mysql/debian.cnf`（root-only，已确认存在）⇒ **需要 sudo 密码**
   ⚠️ 验证截点必须用 UTC（dump 的 mtime 是本地时区、`created_at` 是 UTC，混用会得出假结论）
3. **在临时库上演练**同一套 ALTER（不碰生产）
   ⚠️ **演练库需要 root**：应用账号 `gold_etf_app` 对 `gold_etf.*` 有 ALL PRIVILEGES，
   但**建库被拒**（实测 `ERROR 1044 Access denied … to database 'gold_etf_rehearsal_tmp'`）
   ⇒ 走 root-only 的 `/etc/mysql/debian.cnf`（**需要 sudo 密码**），与
   `scripts/verify_backup_restore.sh` 同一套凭据路径。
   ⇒ **演练步骤与生产步骤必须是同一份 SQL**（同一脚本、同一个文件），
   杜绝"演练时手敲一遍、生产时再敲一遍"的差异。
4. 生产执行 ALTER ⇒ `sudo systemctl restart gold-etf-analyzer`
5. **验收**（见 §六）

---

## 三、P1 · 让门禁真的可信

### E · CI 跑"生产同款 schema"

**问题**：CI 只跑 SQLite、只跑 `create_all` ⇒ 生产用的那条建库路径**在 CI 里从未被执行过**。

| 步骤 | 做什么 | 注意 | 状态 |
|---|---|---|---|
| **E1** | 让 `tests/conftest.py` 支持**用迁移链建库**的测试模式 | `conftest.py:9` 在 import 时设 `DATABASE_URL`，`:78-82` 每个用例 `drop_all` + `create_all` ⇒ 必须加一个开关（如 `PM_TEST_SCHEMA=migrations`）让 fixture **跳过** drop/create，改成**只清数据不建表**（保 FK 顺序删）。**不能每个用例跑一次 alembic**（两千多个用例会拖垮 CI）⇒ 迁移链只在 session 级跑一次 | ✅ **V0.130.0** |
| **E2** | CI 加一条 job：按迁移链建库 → 跑全量测试 → 跑 drift 门禁 | 这条 job 会**同时**暴露"迁移链建出的库跑不过测试"和"迁移链 ≠ ORM" | ✅ **V0.130.0**（`schema-migration` job，与 quality job **并行** ⇒ 墙钟不叠加） |
| **E3** | （可选，排 P2）CI 加 MySQL service 容器，跑方言敏感的子集 | 现有 `tests/test_repositories/test_upsert_dialect.py` 只**编译** MySQL SQL、不连库 ⇒ 真实 MySQL 才是它的验收环境 | ⬜ 排 P2 |

> ⚠ **E1 踩过的三个坑**（都在 M15 里逐条记了）：
> ① `engine` 是模块级单例 ⇒ 删库文件前**必须先 `dispose()`**，否则 SQLite 继续用已删除但仍打开的旧 inode
>    ⇒ 实测报 `no such column: users.role`（建了新表、读的是旧表）
> ② 迁移模式**必须复现完整启动路径**（含 `ensure_sqlite_columns` 运行时补列）——
>    只跑 alembic 的库**不是**生产启动后的库（`positions.deleted_at` 那类列迁移链里没有）
> ③ 全仓**唯一**会动 schema 的用例（`test_fallback_survives_role_column_missing` 故意 DROP 掉 `role` 列）
>    ⇒ 迁移模式下必须**自己把列加回来**，否则后续用例全挂

### F · 门禁覆盖面收口

| 步骤 | 做什么 | 状态 |
|---|---|---|
| **F1** | **修 README 的"CI 跑其中 7 道"**（实际 9 道）⇒ 并**扩展 `check_readme_facts.py`** 让它也校"CI 实际跑几道"（现在只校总数 16，"7"这句说明无人守）——**这是"派生数字会腐化"的老坑**（见 memory `ui-hardcoded-number-rotates`） | ✅ **V0.130.0**（新增「CI 跑门禁」事实项；反向验证：改成 3 ⇒ 立刻报红） |
| **F2** | 把 7 道手动门禁接进 CI：`check_routes.py` / `check_freshness_consistency.py` / `check_nav_context.mjs` / `check_v084.mjs` / `check_v084_interactive.mjs` / `check_v085.mjs` / `check_v086.mjs` | ✅ **V0.130.0**（⇒ **17/17 全在 CI 里跑**） |
| **F3** | ⚠️ **接浏览器门禁的前置**：`check_v085.mjs` 单次 **138 秒**、**27 次 `page.goto`**、**没有 `setCacheEnabled(false)`** ⇒ 正是 [roadmap.md §5.1](roadmap.md) 记录的"磁盘缓存 ⇒ goto 无限期挂死"形态。**先补那一行、再评估耗时**，否则 CI 会随机挂 | ✅ **V0.130.0**（4 道浏览器门禁**全**补了；另把 Chrome 路径从写死改成 `CHROME_PATH` 优先 + 常见位置回退 + **找不到就明确报错退出**） |
| **F4** | ⚠️ `check_routes.py` 会**起真实 uvicorn → 跑 lifespan → 触发 `alembic upgrade`**，打的是**开发库**（`data/gold_etf.db`）⇒ 接进 CI 前要确认它不会在 CI 里改仓库外的库；且它**要服务在跑** ⇒ CI 里得先起服务 | ✅ **V0.130.0**（它**自己**起 in-process uvicorn ⇒ 不用外部服务；CI 里给 `DATABASE_URL` 指**临时库** ⇒ 不碰开发库） |

### G · 补齐"事实一致"的第二道闸

`check_readme_facts.py` 已守"当前版本 / 用例数 / 门禁数 / 页面数"，
但 `docs/overview.md:73` 仍写"**10 道脚本门禁**"（只数了 `.py`，实际 16）——
**说明"门禁数"这个派生数字在 facts 块之外的地方没有守**。

→ **G1**：`check_docs_claims.py` 或 facts 门禁加一条"文档里出现的门禁数必须与实际一致"的扫描
（带显式豁免清单，照 `check_docs_claims.py` 的 `ALLOW` 写法）。

✅ **V0.130.0 落地（部分）**：F1 已把「**CI 跑门禁**」纳入 facts 门禁
⇒ README facts 块里的门禁相关数字**全部有人守**了。
⚠ 但 `docs/overview.md:73` 这类**facts 块之外**的散落数字**仍未被扫**
（"10 道脚本门禁"那处已订正，但**没有机制防它再腐化**）⇒ G1 的**全文扫描**部分留待后续。

→ **G2**（顺带）：修**迁移个数的腐化数字**——`src/app/main.py:96`、
`docs/version-status.md:664/668/672`、`docs/releases/milestones/m11-*.md`
都写「**32** 个 Alembic 迁移"，实测 `migrations/versions/*.py` 是 **31** 个文件 /
`alembic history` **31** 条 ⇒ 多算了 1。这类数字正是 G1 要管的：
`check_readme_facts.py` 守住了 README 的 facts 块，**facts 块之外的散落数字无人守**。

✅ **V0.130.0 落地**：**不再写死数字** ⇒ 改成「那些迁移」/「Alembic 迁移链」
（`src/app/main.py` + `docs/version-status.md` ×3 + `docs/deployment.md` ×2 + `docs/engineering-plan.md` ×1）。
⚠ 理由：**写死的数字每次加迁移都会腐化** —— V0.129.0 加了第 32 个迁移，
「32 个」**恰好又对上了**（纯属巧合）⇒ 不能靠"偶尔对"来判定它是对的。

---

## 四、明确**不做**的事（避免范围蔓延）

| 不做 | 理由 |
|---|---|
| **把 `users` 表改成 `username` 形状** | 与 D1 相反；且要重写整个认证层（D1 已拍板） |
| **给生产 MySQL 跑 Alembic** | `migrations/env.py` 硬性拒绝；且 31 个迁移是"从零建库"脚本，在已有表上会中途失败、留下**半迁移 schema** 且版本号已推进 ⇒ 再也跑不回来 |
| **用 `migrate_sqlite_to_mysql.py --apply` 修生产** | 它是**全量替换**（drop 全部表 + 重建 + 灌数），且源（开发 SQLite）此刻还是 legacy 形状 ⇒ 搬过去还是错的，且有丢 8.9 万行 `telemetry_events` 的风险 |
| **现在就引入 MySQL service 容器跑全量测试** | 排 P2（E3）。先让 CI 跑"迁移链建的 SQLite"（E2），收益更大、复杂度更低 |
| **把 `docs/roadmap.md` 的产品条目搬进本文件** | 两份路线职责不同；roadmap 是产品能力路线 |
| **改 `require_user` 的 `load_only` 之外的单用户回退机制** | V0.97.0 的 hotfix（`load_only` + `set_committed_value`）本身是对的，只是**漏了三列** ⇒ 补列即可，不必重做机制 |
| **给 63 个一次性调试脚本做清理** | 单独一轮。本轮只保证**门禁与调试脚本在命名上可区分**（`check_*` vs `_diag_*`/`_verify_*`，现状已如此） |

---

## 五、P2 · 常规工程化（排在 P1 之后，各自独立可做）

| # | 事项 | 现状（实测） | 落点 |
|---|---|---|---|
| **H1** | **类型检查** | 无 mypy / pyright | 先宽松模式（`--ignore-missing-imports`）只拦新错；`src/app` 4.3 万行起步 |
| **H2** | **覆盖率门槛** | 无 pytest-cov；`.coverage` 停在 **2026-10-11** | 先记录基线 → 再逐步抬阈值（不设拍脑袋的数） |
| **H3** | **依赖更新** | 无 dependabot / renovate；锁文件 84 个包 | `dependabot.yml`：pip + github-actions |
| **H4** | **pre-commit** | 无 | 至少 ruff + 改到的门禁 |
| **H5** | **nightly CI** | CI 无 `schedule:` ⇒ 联网 fetcher（irfcl/h15）**永远不在 CI 跑** | 加 nightly：联网 fetcher + 迁移链 + MySQL 方言 |
| **H6** | **release workflow** | tag 只触发 docker-build；**不推 GHCR、不建 GitHub Release** | 加 GHCR 推送 + Release 生成 |
| **H7** | **health 端点探 DB** | `/api/v1/health` 只回 3 个常量 ⇒ DB 挂了仍报 ok（`docker-compose` 的 healthcheck 同理） | 加一次 `SELECT 1` |
| **H8** | **`get_settings()` 读 `.env` 而非 `.env.prod`** | 手动跑脚本会连**开发 SQLite**（V0.126.0 已知问题，仍在） | 加"生产上下文"的显式开关或启动期告警 |
| **H9** | **单进程 uvicorn** | 无 `--workers`、无横向扩展路径 | LAN 单用户场景够用 ⇒ **暂不做**，记为"将来若要多用户/公网再做" |

---

## 六、验收判据（每一步都要有可重跑的命令）

### P0 验收

```bash
# ① 线上 3 个端点恢复（全部 200，不再 500）
for p in /api/v1/auth/me /api/v1/admin/users; do
  curl -s -o /dev/null -w "$p -> %{http_code}\n" "http://127.0.0.1:8888$p"
done
# POST /api/v1/auth/register 在单用户模式下应返回 401/403（不是 500）

# ② 扫描全部 GET 端点，0 个 500
# （审计时用过的脚本：拉 openapi.json 的 paths → 逐个 curl → 收集 5xx）

# ③ 三张表的列集合完全一致
#    ORM vs 迁移链建出的库 vs 开发 SQLite vs 生产 MySQL ⇒ 逐列对账，0 差异
#    ⚠️ 比对要分「破坏性 / 无害」两类（方向见 §二 C）；
#       破坏性判据：缺列（SELECT 炸）+ 多余的 NOT NULL 无默认列（INSERT 炸）
#       + ORM 可空而库 NOT NULL 无默认（INSERT 炸）
#    实测基线（修 users 之前，生产库）：破坏性 2 处、无害 2 处
#      ⇒ 修完应为：破坏性 0 处、无害 2 处（client_ts / is_default 随 ALTER 一起消失）

# ④ drift 门禁能抓到"坏 schema"
#    反向验证：故意在临时库删掉一列 ⇒ 门禁必须变红（不能假绿）

# ⑤ CI 绿 + 三道文档门禁绿
python scripts/check_docs_claims.py && python scripts/check_links.py && python scripts/check_readme_facts.py
```

### P1 验收

```bash
# ⑥ CI 有一条 job 用迁移链建库跑全量测试（且它真的跑过——看 step conclusion，不是 skip）
# ⑦ README 的「CI 跑 N 道」与实际一致，且 facts 门禁会因它变红
# ⑧ 7 道手动门禁逐条在 CI 里跑过，且 check_v085 连跑 3 次不挂（memory：崩的门禁不是门禁）
```

---

## 七、交付顺序（建议的 commit 序列）

| 序 | 内容 | 依赖 | 风险 | 状态 |
|---|---|---|---|---|
| 1 | `require_user` 的 `load_only` 补三列（**独立可先合，零风险**） | — | 无 | ✅ **V0.129.0** |
| 2 | 新 Alembic revision 收敛 `users` + 修 `d5f81a3c9b47` 无守卫 | 1 | 中（改迁移链） | ✅ **V0.129.0** |
| 3 | 新增 `scripts/check_schema_drift.py` + 其 pytest 包装 + 接进 CI + 同步 README facts | 2 | 低 | ✅ **V0.129.0** |
| 4 | `main._bootstrap_default_user()` | 2 | 低 | ✅ **V0.129.0** |
| 5 | `conftest.py` 支持迁移链建库 + CI 新 job（E1/E2） | 2 | 中（碰两千多个用例的 fixture） | ✅ **V0.130.0** |
| 6 | 修 README 门禁数 + 扩 facts 门禁（F1/G1） | 3 | 低 | ✅ **V0.130.0** |
| 7 | 7 道手动门禁接 CI（F2–F4） | 3 | 中（浏览器门禁耗时与挂死） | ✅ **V0.130.0** |
| 8 | **生产 MySQL 定向 ALTER**（备份 → 演练 → 改 → 重启 → 验收） | 2、4 | **高（动真数据）** | ✅ **V0.129.1**（已执行，验收 0 个 5xx） |

> **第 8 步刻意排在最后**：前面的步骤都是可回滚的代码/测试改动，
> 生产库变更放在所有工具就位之后 ⇒ 万一要回滚，手上有 drift 门禁能立刻确认状态。

---

## 八、版本路线

> 本节回答：**接下来几个版本号分别装什么、什么时候打、门禁要求什么。**
> 依据：[version-status.md](version-status.md)（当前版本真源）·
> [releases/index.md](releases/index.md)（能力 × 版本）·
> [roadmap.md](roadmap.md)（产品能力路线）。

### 8.1 版本号语义（现状实测）

| 项 | 实测 | 说明 |
|---|---|---|
| 本地 tag 数 | **132** | 远端也是 132（已核对 `git ls-remote`） |
| CHANGELOG 版本段 | **73** 段（唯一版本号 72） | `V0.97.2` 占 2 段（`hotfix` 后缀段在前，**合法**） |
| 有 tag 但无 CHANGELOG 段 | **64** 个 | **全是 V0.10.0–V0.98.0 的早期版本** ⇒ 已知且故意保留（`version-status.md` §二 已登记"老版本不追溯补录"） |
| 有 CHANGELOG 段但无 tag | **2** 个 | `V0.127.2`（a11y hotfix）、`V0.128.7`（本轮待补） |
| `__version__` bump 史 | **97** 个 | |

⚠️ **本仓的版本号不是严格 SemVer**：`0.128.x` 的 patch 位被当作**功能计数器**
（`0.128.0` 危机周期拟合、`0.128.1` 拟合窗口收窄、`0.128.2` 拟合集、`0.128.3` 顶 nav 入口、
`0.128.4` 价格日历刷新、`0.128.5` 资金流三项、`0.128.6` 文档整合、`0.128.7` 移动端抽屉）⇒
**patch 位装的是 feature，不是 patch**。
⇒ **本计划沿用现状**（不重排历史、不改编号规则），但**明确每版装什么**，
免得"patch 位"继续被误读成"小修补"。

### 8.2 接下来的版本分配

| 版本 | 装什么 | 归属 | 是否打 tag |
|---|---|---|---|
| **V0.128.8** | 本轮文档侧成果（部署 runbook 重排 + 工程化审计 + 改进计划） | §一–§三 | ✅ **已发**（2026-12-10） |
| **V0.129.0** | **P0 止血**：users 表收敛 + `load_only` 修复 + drift 门禁 + `bootstrap_default_user` | §二 A/B/C | ✅ **已发**（2026-12-15）—— 落地明细见 [M14 里程碑文档](releases/milestones/m14-engineering-p0-v0.129.md) |
| **V0.129.1** | **生产 MySQL 定向 ALTER**（备份 → 演练 → 改 → 重启 → 验收） | §二 D | ✅ **已发**（2026-12-16）—— 单独打：这是**动真数据**的一步，回滚代价与代码版本不同 |
| **V0.130.0** | **P1 门禁可信**：CI 跑迁移链建库 + 7 道手动门禁接入 + README 口径门禁化 | §三 E/F/G | ✅ **已发**（2026-12-18）—— 落地明细见 [M15 里程碑文档](releases/milestones/m15-engineering-p1-v0.130.md) |
| **V0.131.0** | **X1 · 同步阻塞 I/O 改异步**（`urllib` / akshare → httpx） | §8.2.1 | 逐项独立发 —— **它是生产可用性问题**（一个慢数据源就能拖垮整个服务），排在 P2 各项之前 |
| **V0.132.0+** | **P2 常规工程化**（mypy / pytest-cov / dependabot / pre-commit / nightly / release workflow / health 探 DB / `network_enabled` 死配置） | §五 H1–H9 | 逐项独立发 |

### 8.2.1 P1 期间新发现的、**不在原计划里**的两件事

| # | 事项 | 为什么重要 | 归属 |
|---|---|---|---|
| **X1** | **服务端同步阻塞 I/O 跑在 async 端点里**（`urllib.request.urlopen` / akshare） | 在**任何**网络不稳的环境下都会**阻塞事件循环直到超时** ⇒ 整个服务失联。实测无外网时 `/api/v1/market/gold/trend` 挂 **40 秒+** ⇒ **不只是 CI 的问题**，是生产的问题。CI 里用**死代理**绕开，但**根治要改 httpx 异步** | ⬜ **未做** —— **建议提到 P2 之前**：这是**生产可用性**问题（一个慢数据源就能拖垮整个服务），而 P2 其余各项只是"规范性"。改动面在 `repositories/*`（5 个文件、约 8 处调用） |
| **X2** | `config.py` 的 `network_enabled`（:113）**定义了但全仓无人用** | 以为有个"关网络"的开关，实际没有 ⇒ 是个**死配置**，会误导后来者 | ⬜ **未做** —— 要么实现、要么删掉 |

⚠ 这两条都是**接浏览器门禁进 CI 时被环境逼出来的**——
它们的共同点：**不是"门禁红了"，而是"环境把门禁逼红了"**。
⇒ 遇到"门禁在 CI 上必红但本地是绿的"，**先怀疑环境**（网络 / 冷启动 / 时序），
再怀疑代码。

⚠️ **为什么生产 ALTER 要单独占一个版本号**：它与代码版本是**两件事**——
代码版本可 `git revert`，库结构变更要**反向 DDL + 数据回填**。
混在一个版本里，回滚时会以为"退代码就够了"。

### 8.3 发版判据（什么算"可以发一个版本"）

**必须满足（缺一不发）**：

1. **4 处版本号同步**：`src/app/__init__.py` / `pyproject.toml` / `uv.lock` / `static/sw.js`
   ⇒ 门禁 `check_version_sync.py` 自动查（**别手改 `uv.lock`**，改完 `pyproject.toml` 跑 `uv lock`）
2. **CHANGELOG 新增版本段**，且严格降序无重复 ⇒ 同门禁查
3. **当前版本出现在某份里程碑文档里**，且该里程碑在 `docs/releases/index.md` 登记 ⇒ 同门禁查
4. **`docs/version-status.md` 的基线声明** == 应用版本 ⇒ 同门禁查
5. **改了 `static/` ⇒ 必须 bump `sw.js`**（V0.100.1 规则）⇒ 门禁 `check_pwa_assets.py` 查
6. **生产库有变更 ⇒ 先 `daily_backup.sh` + `verify_backup_restore.sh` 验"能恢复"**（§二 D）

**打完 tag 后**：

7. `git tag -a vX.Y.Z -m "V0.X.Y.Z <一句话>"`（**annotated**，与既有 tag 同规格）
8. `git push origin main` + `git push origin vX.Y.Z`
9. **判据 = 远端回读**（`git ls-remote`），**不是 `git push | tail` 的退出码**（恒 0，失败会伪装成成功）
   ⇒ `refs/heads/main` 应 == `git rev-parse HEAD`；`refs/tags/vX.Y.Z^{}` 应 == tag 指向的 commit
10. 回填 `docs/version-status.md` 的「推送状态」段

⚠️ **tag 指向哪**：指向**发版 commit**，其后是纯文档 commit（既有惯例：
`v0.128.5` → `5958765` 即发版 commit）。⇒ 判据用 `git rev-parse HEAD` 只在**发版那一刻**成立。

### 8.4 本轮的具体发版动作

本轮（文档批次）的动作：

| 步骤 | 动作 | 判据 |
|---|---|---|
| 1 | 提交 5 个文件（`docs/deployment.md` + 2 份新文档 + `docs/README.md` + `scripts/check_docs_claims.py`） | `git status` 干净 |
| 2 | bump 4 处版本号 → `0.128.8` | `check_version_sync.py` 绿 |
| 3 | CHANGELOG 加 `## [V0.128.8]` 段 | 同门禁 |
| 4 | `docs/version-status.md` 加本轮段 + 基线改 `V0.128.8` | 同门禁 |
| 5 | **补 `v0.128.7` 的 tag**（有 CHANGELOG 段但一直没打 ⇒ §8.1 表里的缺口） | `git tag -l "v0.128.*"` |
| 6 | 打 `v0.128.8`（annotated） | — |
| 7 | `git push origin main` + 两个 tag | **远端回读**核对 |
| 8 | 回填推送状态 | — |

⚠️ **纯文档批次要不要 bump 版本号**：本轮**改了 `scripts/check_docs_claims.py`**（加了 `alembic_version` 豁免）
⇒ 按 §8.3 第 5 条的精神（动了门禁/脚本就是"代码变了"）⇒ **bump**。
若将来出现**纯 `docs/` 零脚本改动**的批次，可按 `[Unreleased]` 处理
（仓库有先例：`V0.97.2 hotfix` 段明确写"不 bump 版本号"）。

---

## 九、复核

本文件的每个数字都来自实跑，**复核时重跑命令而不是相信本文**
（对应 [roadmap.md §五](roadmap.md) 的元教训："文档里的『红』也会腐化"）。

| 断言 | 复核命令 |
|---|---|
| 线上 2 个端点 500 | 见 §六 ① |
| `users` 三种形状 | `PRAGMA table_info(users)`（SQLite）/ `information_schema.columns`（MySQL） |
| `alembic_version` = head 但 schema 漂移 | `alembic heads` vs 库里的 `version_num` |
| `d5f81a3c9b47` 无守卫会炸 | `alembic upgrade head` 打到有 `users` 表的库 → `table users already exists`（已复现） |
| 门禁 16 / CI 跑 9 | `ls scripts/check_*.py scripts/check_*.mjs` + 解析 `ci.yml` |
| `check_v085.mjs` 138 秒 | `time node scripts/check_v085.mjs` |
| `load_only` 缺三列 | `src/app/dependencies.py:619-626` |
| tag 132 / CHANGELOG 73 段 | `git tag \| wc -l` / `grep -cE "^## \[V" CHANGELOG.md` |

**审计日期**：2026-12-10 ｜ **基线**：`3fb56cb` / V0.128.7
