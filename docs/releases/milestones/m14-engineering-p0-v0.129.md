# M14 · 工程化 P0 止血（V0.129）

> **一句话**：把**「审计查出的线上缺陷」**修掉，并加一道门禁让**同类缺陷下次必被拦住** ——
> 重点不是"修了一个 bug"，而是**"为什么 2316 个测试用例全绿而线上在 500"**。
>
> **发版区间**：V0.129.0 – V0.129.1 ｜ **状态**：活跃（最新里程碑）
> **本文件定位**：讲清**根因链**与**为什么现有防线全都失效**；
> 完整计划见 [../../engineering-plan.md](../../engineering-plan.md)，实跑快照见 [../../engineering-audit.md](../../engineering-audit.md)。
>
> ⚠ **V0.129.1（生产 MySQL 定向 ALTER）不在本文件范围内** ——
> 它是**动真数据**的一步，回滚代价与代码版本不同 ⇒ 单独发版、单独记录。

---

## 〇 一页结论

| # | 事实 | 本版怎么处理 |
|---|---|---|
| ① | 生产 `GET /api/v1/auth/me`、`GET /api/v1/admin/users`、`POST /api/v1/auth/register` **三个端点 500** | ✅ 两个**独立**缺陷各修一处（见 §一） |
| ② | `users` 表有**三种形状**，而三处的 `alembic_version` 都写着 head | ✅ 新迁移收敛 + 给 V0.75.0 的建表加守卫 ⇒ **版本号不再骗人** |
| ③ | **2316 个测试用例全绿**，却测不出这个缺陷 | ✅ 找到三处「只会说绿」的地方 ⇒ 新增 `check_schema_drift.py` 补上 |
| ④ | `/auth/me` 即使 schema **完全正确**也 500 | ✅ `require_user` 的 `load_only` 漏三列 ⇒ deferred 加载 ⇒ `DetachedInstanceError` |
| ⑤ | 单用户模式的 `LEGACY_USER`（id=1）**没有任何代码创建** | ✅ 补 `_bootstrap_default_user()`（此前只存在于注释里） |

---

## 一、两个**独立**缺陷（这是最容易搞错的地方）

审计最初把 `/auth/me` 的 500 归因于"schema 缺 `role` 列"。**只修 schema 不够** ——
在**正确 schema** 的库上实测，`/auth/me` **仍然 500**。

| # | 缺陷 | 位置 | 机制 | 修法 |
|---|---|---|---|---|
| **①** | schema 缺 `role` 列 | 生产 MySQL / 开发 SQLite 的 `users` 表 | `SELECT users.role` ⇒ `Unknown column 'users.role'`（MySQL 1054） | 新迁移收敛形状（§二） |
| **②** | `load_only` 漏三列 | `src/app/dependencies.py` 的 `require_user` 单用户回退 | `created_at`/`updated_at`/`last_login_at` **未被 load** ⇒ deferred ⇒ Pydantic 序列化时触发 lazy load ⇒ **session 已关闭** ⇒ `DetachedInstanceError` | 把三列加进 `load_only` |

⚠ **缺陷 ② 与 schema 无关**：它只在**session 关闭后**读那三列时才发作 ⇒
在 `require_user` 的单元测试里**看不出来**（测试只断言 `user.role`），
只有**走完整端点路径**（真的做 Pydantic 序列化）才暴露。
⇒ 新增的回归测试刻意走端点路径。

---

## 二、`users` 表的三种形状与收敛

| 来源 | 列 |
|---|---|
| 迁移链建的 | `email` + `role` ✅ 与 ORM 一致 |
| 开发 SQLite `data/gold_etf.db` | `username`，**无** `role` ❌ |
| 生产 MySQL `gold_etf` | `username`，**无** `role` ❌ |

### 2.1 为什么 `alembic_version` 说一切正常

生产 MySQL 的 `alembic_version` = `t2u3v4w5x6y` = `alembic heads`。
但拿一个**已有 `users` 表**的库跑 `alembic upgrade head`，会炸：

```
sqlite3.OperationalError: table users already exists
```

⇒ **V0.75.0 的 `d5f81a3c9b47` 从未真正执行过**（它用裸 `op.create_table("users")`、
**无 `has_table` 守卫`），而版本号却越过了它。
⇒ 那张 legacy 表**早于 git 历史**（`git log -S'__tablename__ = "users"'` 只有 V0.75.0 那一条）。

**与 V0.92.0 的同类事故**（`c4d5e6f7a8b9_pre_v092_baseline_sync.py` 那个 no-op 占位迁移）
是**同一个病根**：`alembic_version` 推进了，但 schema 状态没跟上。

### 2.2 收敛迁移（`u3v4w5x6y7z`）

| 动作 | 说明 |
|---|---|
| `email` ← `username` | legacy 的 `username='owner'` 不是合法邮箱（`email` 是登录名）⇒ 补 `@localhost.local` |
| `role` 新增 | NOT NULL DEFAULT `'member'`；**id=1 那行给 `owner`**（它是这台机器的主人 ⇒ 给 member 会让 `require_owner` 403） |
| 丢弃 `username` / `is_default` | **全仓代码与前端都不读**（`grep` 确认；`accounts.is_default` 是另一张表） |
| 重建方式 | `batch_alter_table(recreate="always")` —— ⚠ **必须**重建：SQLite 直接 `DROP COLUMN` 会失败（`uq_users_username` 建了自动索引），实测报 `error in table users after drop column: no such column: username` |
| 幂等 | 已是目标形状 ⇒ no-op；**新建库路径也是 no-op**（`d5f81a3c9b47` 建的形状不被破坏） |

### 2.3 给 V0.75.0 的建表加守卫

`d5f81a3c9b47` 的 `users` **与** `sessions` 都加存在性守卫。⚠ 两条踩过的坑：

| 坑 | 症状 | 修法 |
|---|---|---|
| 守卫包住**整个** `upgrade()` | 「users 已存在」⇒ `sessions` 也被跳过 ⇒ `no such table: sessions` | 守卫**只包住各自那一张表** |
| 建表**之后**再判存在性 | 新建库的 `ix_users_email` 被跳过（表已经在了） | 存在性要在建表**之前**判断一次**并记住** |

---

## 三、为什么 2316 个用例全绿（三处「只会说绿」）

| # | 地方 | 为什么漏掉 |
|---|---|---|
| ① | `tests/conftest.py` 用 `Base.metadata.drop_all` + `create_all` 建测试库 | 测试库**永远等于 ORM** ⇒ 「ORM vs 真实库」的差异**结构上测不出来** |
| ② | **CI 只跑 SQLite、且不跑迁移链** | 生产用的建库路径（`scripts/migrate_sqlite_to_mysql.py`）**在 CI 里从未被执行过** |
| ③ | `src/app/main.py::_verify_mysql_schema()` **只比表名** | `set(Base.metadata.tables)` vs `SHOW TABLES` ⇒ **列级漂移完全不可见** |

⇒ `check_schema_drift.py` 是这三处的**补集**：拿**真实库**（或按真实建库路径重建的库）
跟 ORM **逐列**对账。

### 3.1 门禁设计里踩过的三个坑（都是**误报**方向）

误报让门禁失信 ⇒ **比没有门禁更坏**。

| 坑 | 若不处理的后果 | 处理 |
|---|---|---|
| CI 模式**只跑 alembic** | 误报 `positions.deleted_at` 缺失（那列是 `db_migrate.py` **运行时补**的，迁移链里没有） | CI 模式**复现完整启动路径**（alembic **+** `ensure_sqlite_columns`） |
| 可空性**不分方向** | 本仓 6 处「ORM NOT NULL / 库可空」全是**安全**方向 ⇒ 每张表都误报 | **只报危险方向**（ORM 可空 + 库 NOT NULL 无默认 ⇒ INSERT 炸） |
| 类型**比长度** | SQLite 与 MySQL 的 VARCHAR 长度语义本就不同 ⇒ 必误报 | **只比类型家族**（int / text / num / bool / datetime / date） |

⚠ **MySQL 的 `BOOLEAN` 是 `TINYINT(1)` 的别名**，且 `information_schema.columns.data_type`
报的是 `tinyint`（**不带 (1)**）⇒ 必须读 **`column_type`** + 认 `tinyint(1)⇒bool`，
否则本仓 **7 个** Boolean 列会全部误报。

### 3.2 反向验证（门禁真能抓到问题）

| 场景 | 期望 | 实测 |
|---|---|---|
| 收敛前的 dev SQLite（legacy 形状） | 报红 | ✅ 3 处：缺 `users.role` / 多 `users.username`（标出「INSERT 会炸」）/ 多 `users.is_default` |
| **生产 MySQL**（当前仍是 legacy 形状） | 报红 | ✅ 同样 3 处，**无一条假红** |
| 收敛后的库 | 全绿 | ✅ |

⚠ **我自己写的测试抓出了门禁的两个真 bug**：
SQLite 侧漏算 `notnull_no_default` ⇒ 「INSERT 会炸」判定失效。已修。

---

## 四、`_bootstrap_default_user()`：只存在于注释里的函数

`src/app/dependencies.py` 与 `tests/` 的多处注释引用过一个叫
`main._bootstrap_default_user` 的函数 —— **代码里从来没有**。

单用户模式（`AUTH_ENABLED=false`）下，`require_user` 回退去读 `users` 表 **id=1** 那一行
⇒ 那一行必须存在 ⇒ 否则所有走 `Depends(require_user)` 的端点
（`/ask`、`/api/v1/auth/me`、收藏…）在单用户部署下**直接 401**。

生产那一行是**史前代码**（早于 git 历史）写的 ⇒ 换个环境 / 重建库就没了。

| 设计点 | 决定 | 理由 |
|---|---|---|
| 幂等 | 已存在则**不动** | 不覆盖既有数据 |
| 两种形状 | 按**实际存在的列**拼 INSERT | 生产 MySQL 在 V0.129.1 的 ALTER 前**还没有 `role` 列** ⇒ 用 ORM 建行会报 `Unknown column 'role'` |
| 读列 | **按方言分支**（SQLite 用 `PRAGMA table_info`，MySQL 用 `information_schema`） | `PRAGMA` 是 SQLite 专用，MySQL 上直接语法错 |
| 失败处理 | **不阻断启动** | 与 `_ensure_default_account` 同策略：缺这行 ⇒ 那些端点 401，其余功能仍可用 |

---

## 五、版本一览

| 版本 | 日期 | 内容 |
|---|---|---|
| V0.129.1 | 2026-12-16 | **生产库收敛** —— ① **生产 MySQL 的 `users` 表定向 ALTER**（legacy → ORM 形状，8 步：加 role / email 回填 / role=owner / email 改 NOT NULL / 丢 uq_users_username / 丢 username / 丢 is_default / 索引改名）—— ⚠ **MySQL 分支禁跑 Alembic** ⇒ 定向 ALTER 是唯一路 ② 新工具 `scripts/converge_users_mysql.py`（`--rehearse` 影子表演练 / `--dry-run` / `--apply` / `--rollback` 反向 DDL）③ **顺带修掉一个真实缺陷：生产注册端点此前是开着的**（`.env.prod` 缺 `ALLOW_REGISTRATION` ⇒ 默认 `true` ⇒ 实测注册返回 200 并真的建了用户）④ 验收：服务已重启 ⇒ `/auth/me` 200 · `/admin/users` 200 · `POST /auth/register` **403** ⇒ **全部 90 个 GET 端点 0 个 5xx** |
| V0.129.0 | 2026-12-15 | **工程化 P0 止血** —— ① 修 `/auth/me` 的两个**独立**缺陷（`load_only` 漏三列 + schema 缺 `role` 列）② 新迁移 `u3v4w5x6y7z` 收敛 `users` 形状（legacy → ORM：email 取值 / role=owner / 丢弃 username 与 is_default）③ 给 V0.75.0 的 `users`/`sessions` 建表加存在性守卫 ④ **新增 `check_schema_drift.py`**（ORM ↔ 真实库逐列对账，补上三处「只会说绿」的洞）⑤ 补 `_bootstrap_default_user()`（此前只存在于注释里）· 新增测试 34 例（10 迁移 + 21 门禁 + 3 引导），反向验证逐条做过 |

> ⚠ **V0.129.1（生产 MySQL 定向 ALTER）另发**：它是**动真数据**的一步 ——
> 代码版本可 `git revert`，库结构变更要**反向 DDL + 数据回填** ⇒ 混在一版里
> 回滚时会以为"退代码就够了"。
> ✅ **已执行**（2026-12-16）：备份 → 验"能恢复"（dump 里的 users 恢复到影子表逐行比对一致）
> → 影子表演练 8 步全过 → 才动真表 → 验收 **0 个 5xx**。
