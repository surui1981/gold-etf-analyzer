# M15 · 工程化 P1 门禁可信（V0.130）

> **一句话**：让**门禁真的可信** —— 把 7 道**只存在、CI 从不执行**的门禁接进 CI，
> 并补上「测试库永远等于 ORM ⇒ 真实 schema 漂移结构上测不出来」这个洞。
>
> **发版区间**：V0.130.0 – V0.131.0 ｜ **状态**：活跃（最新里程碑）
> **本文件定位**：讲清**每道门禁接进 CI 时踩了什么坑**；
> P0 止血那一轮见 [M14](m14-engineering-p0-v0.129.md)，完整计划见 [../../engineering-plan.md](../../engineering-plan.md)。
>
> ⚠ **本版零业务代码改动** —— 改的是**门禁与流水线**，不碰 `src/app` 的业务逻辑。

---

## 〇 一页结论

| # | 事实 | 本版怎么处理 |
|---|---|---|
| ① | 16 道门禁里 **CI 只跑 9 道**，剩下 7 道**只存在于仓库、CI 从不执行** | ✅ **全部 17 道**都进 CI（V0.129.0 加的 `check_schema_drift.py` 一并算上） |
| ② | README 写「CI 跑其中 7 道」而实际是 9 道，**没有任何门禁校这句话** | ✅ `check_readme_facts.py` 新增「CI 跑门禁」一项 ⇒ 这类说明**再也不能悄悄腐化** |
| ③ | 测试库用 `create_all` 建 ⇒ **永远等于 ORM** ⇒ 真实 schema 漂移**结构上测不出来** | ✅ 新增 `PM_TEST_SCHEMA=migrations` 模式 + CI 的 `schema-migration` job |
| ④ | 4 道浏览器门禁**缺 `setCacheEnabled(false)`** | ✅ 补上（否则正是 §5.1 那个"goto 无限期挂死"的形态） |
| ⑤ | 4 道浏览器门禁的 Chrome 路径**写死** `/home/surui/...` | ✅ 改成 `CHROME_PATH` 优先 + 常见位置回退 + **找不到就明确报错退出** |
| ⑥ | 迁移个数在 5 处文档/代码里**写死**（"32 个"） | ✅ 改成**不写死**（加一个迁移就又对不上了 —— V0.129.0 加了第 32 个，纯属巧合） |

---

## 一、门禁覆盖面：7 道「只存在不跑」的门禁

| 门禁 | 此前 | 本版怎么接 | 踩的坑 |
|---|---|---|---|
| `check_freshness_consistency.py` | 手动 | 直接跑（纯静态扫描，不需要任何服务） | 无 |
| `check_nav_context.mjs` | 手动（且被 `check_static_js.py` 当**非阻塞**冒烟跑） | 独立 CI step（真门禁 ⇒ 失败必须红） | 无 |
| `check_routes.py` | 手动 | 独立 CI step + **给临时库** | ⚠ 它起**真实的** in-process uvicorn ⇒ 走 FastAPI lifespan ⇒ **会跑 `alembic upgrade head` ⇒ 会改库** ⇒ 必须 `DATABASE_URL` 指到临时文件，别让它碰 `data/gold_etf.db` |
| `check_v084.mjs` | 手动 | 进 `ci_browser_gates.sh` | ⚠ 缺 `setCacheEnabled(false)`；Chrome 路径写死 |
| `check_v084_interactive.mjs` | 手动 | 同上 | 同上 |
| `check_v085.mjs` | 手动 | 同上 | 同上（**最慢**：单次约 138 秒、27 次 `page.goto`） |
| `check_v086.mjs` | 手动 | 同上 | 同上 |

**为什么「只存在不跑」等于没有**：坏门禁比没门禁更坏，但**只存在不跑**的门禁
**连坏都发现不了** —— 它给了一种「我们有 16 道门禁」的错觉。

---

## 二、浏览器门禁接进 CI 的三个坑

### 2.1 Chrome 路径写死 ⇒ CI 上必然找不到

```javascript
// 改前
const CHROME = "/home/surui/.cache/puppeteer/chrome/linux-153.0.8010.36/chrome-linux64/chrome";
```

⇒ 改成**环境变量优先 + 常见位置回退**，并且**找不到就明确报错退出**：

```javascript
const CHROME = (() => {
  const candidates = [
    process.env.CHROME_PATH,
    "/home/surui/.cache/puppeteer/chrome/...",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium", "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const c of candidates) if (existsSync(c)) return c;
  console.error("[FAIL] 找不到 Chrome …");
  process.exit(1);       // ⚠ 门禁悄悄不跑，比门禁红更坏
})();
```

### 2.2 缺 `setCacheEnabled(false)` ⇒ `page.goto` 无限期挂死

[roadmap.md §5.1](../../roadmap.md) 记录的机制：`/static/*.html` 的响应头**只有**
`etag` + `last-modified`、**没有 `Cache-Control`** ⇒ Chrome 套用「启发式缓存」
⇒ 同一浏览器上下文里再次访问同一页面时主文档从磁盘缓存命中
⇒ Chrome **不再发 `Page.lifecycleEvent`** ⇒ puppeteer 的 `waitUntil` 全都等不到
⇒ **`page.goto` 无限期挂死**。

实测：缓存开 + `domcontentloaded` → 6 次导航挂 4 次；**缓存关 → 8 次全过**。

⚠ 这 4 道门禁**恰好都是 goto 次数多的**（`check_v085` 是 9 页 × 3 语 = 27 次）
⇒ 接进 CI **必须**先补这一行。

### 2.3 固定 sleep ⇒ 冷启动时 i18n 还没 apply ⇒ 断言「翻译缺失」

实测（CI 式的**冷**服务上）：`page.goto(domcontentloaded)` + 固定 `sleep(2000)`
⇒ 部分页面的 `document.body[data-lang]` 还是 `null`（i18n 没 apply）
⇒ 断言报「title text 缺 i18n 'Health'」—— **假红**，页面其实没问题。

⇒ 改成**轮询**到 `document.body[data-lang]` 有值为止（最多 15s）。
`data-lang` 是 i18n.js 写下的**确定信号**（`static/i18n.js:119/254`）。

⚠ 顺带发现：**4 道门禁的 `BASE` 原来也写死** `http://127.0.0.1:8888`
⇒ 改了端口也不生效 ⇒ 改端口后门禁**仍在打本机的生产服务**（不是 CI 的隔离实例）
⇒ 改成 `process.env.BASE_URL || "http://127.0.0.1:8888"`（与 `_verify_*` 家族一致）。

### 2.4 health chip 在「没有数据源」时渲染「数据加载中…」⇒ 必红

`health-summary.js` 的渲染分支是 `s.total === 0` ⇒ 渲染**「数据加载中…」**
（而不是 live/total）。而 `sources` 来自 `repo.source_status()`（**进程级**状态）
⇒ **没有外网**的 CI 里没有任何一次取数成功 ⇒ `sources` 恒为 `{}` ⇒ total 恒为 0
⇒ chip 永远停在「加载中」⇒ 断言 `\d+/\d+` 必红。

⇒ **桩掉** `/api/v1/market/health`（固定载荷）⇒ 断言跑在**确定的**输入上
（比依赖真实数据源更稳，也不用等网络超时）。

### 2.5 ⚠⚠ 服务端的**同步阻塞**网络调用 ⇒ CI 上页面加载直接超时

**这是把浏览器门禁接进 CI 时最致命的一个坑**，而且它**不是门禁的问题、是环境的问题**。

本仓的服务端有**同步阻塞**的网络调用，而且都跑在 async 端点里：
`urllib.request.urlopen`（`market_data.py` / `macro_sources.py` / `money_flow_sources.py` /
`central_bank_data.py` / `market_providers.py`）与 akshare（`pandas.read_html` 底层）。

⇒ 在**没有外网**的环境里，它们会**阻塞事件循环直到超时**：
实测 `/api/v1/market/gold/trend` 挂 **40 秒+** ⇒ 页面加载被拖死
⇒ puppeteer 报 **`Navigation timeout of 30000 ms exceeded`**
⇒ **门禁在 CI 上必红**（而代码其实没问题）。

**修法：死代理** —— 把外网请求全部导向一个「立刻拒绝」的本地端口：

```bash
export HTTP_PROXY="http://127.0.0.1:1" HTTPS_PROXY="http://127.0.0.1:1"
export NO_PROXY="127.0.0.1,localhost,::1"   # 本地通信放行
```

⇒ 连接**立刻失败**（而不是等超时）⇒ 实测同一个端点 **40s+ → 0.05s**。

⚠ 这条**暴露了一个更深的问题**：同步 I/O 跑在 async 端点里，
在**任何**网络不稳的环境下都会拖垮整个服务（不只是 CI）。
把它改成 httpx 异步是**独立的架构改造**，留待后续（P2 或单独一轮）。

### 2.6 `MARKET_PROVIDER=mock` 是必需的 —— 否则 sources 恒为空

health chip 的渲染分支是 `s.total === 0` ⇒ 渲染「数据加载中…」；
而 `sources` 来自 `repo.source_status()`（**进程级**状态）⇒
**只有真的取过一次数**才会有内容 ⇒ 没有外网时 sources 恒为 `{}`。

⇒ `MARKET_PROVIDER=mock` 让取数**不依赖外网**也能成功（`_mark(key, ok=True)`）
⇒ sources 非空 ⇒ chip 渲染 live/total ⇒ 断言可跑。
（实测：不设它 ⇒ sources 恒为 `{}` ⇒ chip 永远「加载中」⇒ 断言必红）

### 2.7 轮询条件里的两个细节（各自都造成过假红/超时）

| 细节 | 若写错 | 实测症状 |
|---|---|---|
| i18n 标记在 **`document.body`** 上（`static/i18n.js:119/254`），不是 `documentElement` | 条件**永远不成立** | 每次迭代白等 15 秒 ⇒ 51 次 = 765 秒 ⇒ **必然超时**（exit 124） |
| 「加载中」有**三种**写法：加载中 / 加載中 / Loading | 只认简中 | **zh-TW 提前返回** ⇒ 断言报「缺 live/total」（假红） |

### 2.8 `uv run` 会重建本项目包 ⇒ 只读 site-packages 上报 Permission denied

CI 脚本里起服务时用 `uv run python -m uvicorn …` ⇒ `uv run` 会重新 sync 环境
⇒ 试图重建本项目包 ⇒ 在只读 site-packages 上报
`Permission denied … INSTALLER`。
⇒ 改用 venv 的 python **直跑**（`.venv/bin/python -m uvicorn …`）。

---

## 三、「按迁移链建库」的测试模式 —— **它当场抓出了 4 个真 bug**

⭐ **这是本轮最有价值的产出**：迁移链测试模式不是"多跑一遍测试"，
它**当场抓出了 4 个只影响"按迁移链新建的库"的真缺陷**。

| # | 缺陷 | 症状 | 影响面 |
|---|---|---|---|
| ① | `s1t2u3v4w5x`（gold_inventory_daily）的 `id` **漏了 `primary_key=True`** | SQLite 里 `id` 就**不是 rowid 别名** ⇒ 插入时**不自动赋值** ⇒ `NOT NULL constraint failed: gold_inventory_daily.id` | 只影响**按迁移链新建的库** |
| ② | `a3f2c1d5e6f7` 的 **手写重建** DDL 里 `push_subscriptions.created_at` **漏了 `DEFAULT CURRENT_TIMESTAMP`** | 重建后该列没有库侧默认值 ⇒ ORM 省略该列 ⇒ `NOT NULL constraint failed: push_subscriptions.created_at` | 同上 |
| ③ | 同一处重建里 `news_scores.scored_at` / `updated_at` **漏了默认值** | 同上（`scored_at` 变可空 ⇒ 静默存 NULL） | 同上 |
| ④ | `a3f2c1d5e6f7` 的 `users` 建表**无存在性守卫** | 在已有 `users` 的库上炸 `table users already exists` | 同上（V0.129.0 已修） |

⚠ **为什么生产没踩到**：生产与开发库的表**都是 `create_all` 建的**
（`create_all` 以 ORM 为准 ⇒ 形状本来就对）⇒ **只有"按迁移链从零建库"才会撞上这 4 个**。
⇒ 也就是说：**这个仓库从来没有真正验证过"从零部署"这条路** ——
而那正是新环境部署时会走的路。

⚠ **修法不影响生产**：改的是**迁移文件**，而生产的 `alembic_version` 已经越过那些
revision ⇒ 文件**再也不会被读到** ⇒ 生产**零影响**（已实测生产这三张表都正确）。

⇒ **这就是"迁移链测试模式"存在的意义**：它把一条**从未被走过的部署路径**变成了
**每次 CI 都走的路径**。

---

## 三·补、「按迁移链建库」的测试模式

### 3.1 为什么需要

默认模式（`Base.metadata.create_all`）⇒ 测试库**永远等于 ORM**
⇒ 「ORM 与真实库的差异」这类问题**结构上测不出来**。
V0.129.0 的生产事故正是这样活到线上的（2316 个用例全绿，生产三个端点 500）。

### 3.2 两条路径

| 模式 | 建库方式 | 每个用例前 | 用在哪 |
|---|---|---|---|
| `PM_TEST_SCHEMA=orm`（默认） | `create_all` | drop + create | 日常开发（快） |
| `PM_TEST_SCHEMA=migrations` | **`alembic upgrade head` + `ensure_sqlite_columns`** | **只清数据** | CI 的 `schema-migration` job |

⚠ **必须复现完整启动路径**（含运行时补列那一步）：`positions.deleted_at` 之类是
`db_migrate.py` 补的、迁移链里没有 ⇒ 只跑 alembic 的库**不是生产启动后的库**。

### 3.3 踩过的两个坑

| 坑 | 症状 | 修法 |
|---|---|---|
| `engine` 是模块级单例、导入时就建好连接池 | 删掉库文件后 SQLite **继续用已删除但仍打开的旧 inode** ⇒ alembic 建了新表，测试读的却是旧表（**没有 `role` 列**）⇒ 实测报 `no such column: users.role` | 删文件前**先 `await engine.dispose()`** |
| `test_fallback_survives_role_column_missing` **故意 DROP 掉 `role` 列** | 默认模式下每个用例重建表 ⇒ 没事；迁移链模式**只清数据** ⇒ 后续用例全挂在 `no such column: users.role`（实测 `/auth/me` 与收藏两个用例连带变红） | 让那个用例**自己把列加回来**（它是全仓唯一会动 schema 的用例） |

---

## 四、「CI 跑几道」这个派生数字也要守

README 的 facts 块里「脚本门禁 | 17 | `scripts/check_*`，CI 跑其中 8 道（其余手动）」
—— 这句**说明文字**此前**没有任何门禁校** ⇒ 长期腐化（V0.128.8 审计实测：写 7、实际 9）。

⇒ V0.130.0 起 `check_readme_facts.py` 新增一项 **「CI 跑门禁」**，
口径是三类的**并集**：
① `ci.yml` 里 `run:` 步骤直接调的 ② 经 pytest 包进去的 ③ 经 shell 脚本包进去的。

反向验证：把它改成"CI 跑 3 道" ⇒ 门禁立即报红。

---

## 五、迁移个数：从「写死 32 个」改成不写死

5 处文档/代码里写着「**32 个** Alembic 迁移」——
而 V0.129.0 加了第 32 个迁移，**恰好又对上了**（纯属巧合）。

⇒ 改成**不写数字**（「那些迁移」「Alembic 迁移链」）。
理由：写死的数字**每次加迁移都会腐化**，而 memory 里已有两条同源的教训
（「写死的页面数字会腐化」「文档里的实测数字要重跑复核」）。

---

## 六、版本一览

| 版本 | 日期 | 内容 |
|---|---|---|
| V0.131.0 | 2026-12-25 | **文档瘦身** —— 用户要求「优化 docs，保留技术演进与路线，去除冗长的小版本说明文档，简明保存版本信息」。实测到 `version-status.md` 的 37 个逐版本发版段与 CHANGELOG **100% 重合** ⇒ 换成 68 行的精简版本索引表（1197 → 82 行）；压缩 `roadmap.md` 的 12 个已修条目（444 → 约 190 行，保留「根因 + 修法 + 教训」+ 指向里程碑）；`engineering-audit.md` 并进 `engineering-plan.md` §〇（独立文件删除）⇒ **docs 11913 → 10123 行**、文档份数 17 → 15。**CHANGELOG 全量保留**（逐版本详述的唯一真源），**16 份里程碑全保留**（技术演进正本） |
| V0.130.1 | 2026-12-22 | **迁移链测试模式抓出的 4 个真 bug** —— ① `gold_inventory_daily.id` 漏 `primary_key=True`（SQLite 里不是 rowid 别名 ⇒ 插入不自动赋值）②③ `a3f2c1d5e6f7` 的**手写重建** DDL 漏了 `DEFAULT CURRENT_TIMESTAMP`（⇒ 重建后没有库侧默认值 ⇒ ORM 省略该列 ⇒ INSERT 炸 / 静默存 NULL）④ `users` 建表无守卫（V0.129.0 已修）。⚠ **生产没踩到**（表都是 `create_all` 建的）⇒ **这个仓库从来没真正验证过「从零部署」这条路** —— 而那正是新环境部署会走的路。⚠ 修迁移文件对生产零影响（版本号已越过那些 revision ⇒ 文件再也不会被读到）。另：drift 门禁补上「默认值」这一维；修一个「碰巧绿」的测试（`last_message_at` 秒级精度 ⇒ ORDER BY 并列） |
| V0.130.0 | 2026-12-18 | **工程化 P1 门禁可信** —— ① **7 道「只存在不跑」的门禁全部接进 CI**（含 4 道浏览器门禁经 `ci_browser_gates.sh`）⇒ **17/17 全在 CI 里跑** ② 4 道浏览器门禁**补 `setCacheEnabled(false)`** + Chrome 路径改 `CHROME_PATH` 优先 + **找不到就明确报错退出** ③ `check_readme_facts.py` 新增「**CI 跑门禁**」事实项 ⇒ 这类说明不再悄悄腐化 ④ 新增 **`PM_TEST_SCHEMA=migrations`** 测试模式（按生产启动路径建库）+ CI 的 **`schema-migration`** job（与 quality job 并行）⑤ 迁移个数从写死改成不写死 · **零业务代码改动** |
