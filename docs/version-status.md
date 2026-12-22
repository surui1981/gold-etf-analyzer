# 应用版本状态（单一真源）

> **基线：V0.130.1** ｜ **最近更新**：2026-12-22 ｜ **状态**：代码一致，**服务待重启**（运行中 = `0.129.1`）**
>
> 这份文档回答一个问题：**「这个应用现在到底是哪个版本？」**
> 答案散落在 6 个地方（4 处代码版本号 + CHANGELOG + git tag + release notes），
> 历史上它们互相矛盾过。本文档把结论收在一处，并把每个结论的**验证方式**写出来 ——
> 你可以自己跑命令复核，不必相信本文。

## 一句话结论

**当前版本 = 0.130.0**，代码里 4 处版本号完全一致（`__init__.py` / `pyproject.toml` / `uv.lock` / `static/sw.js`），
但**运行中的 8888 服务仍报 `0.129.1`** ⇒ **服务待重启**。
⚠ 本版**零业务代码改动**（只改门禁与流水线）⇒ **不重启也无任何功能影响**。
✅ **线上三个 500 端点已全部恢复**：`/auth/me` 200 · `/admin/users` 200 ·
`POST /auth/register` **403 registration_disabled**（生产注册端点已关闭）。
⇒ **全部 90 个 GET 端点扫一遍：0 个 5xx**。
**V0.117.0 是「规划中」，一行代码都还没写**（它是改进方向记录，不是交付）。
工程化路线见 [engineering-plan.md](engineering-plan.md) §八。

---

## 一、当前版本

| 位置 | 文件 | 值 | 谁读它 |
|---|---|---|---|
| 运行时真源 | [src/app/__init__.py](../src/app/__init__.py) `__version__` | `0.130.1` | FastAPI `version=` → `/openapi.json` 的 `info.version` |
| 包元数据 | [pyproject.toml](../pyproject.toml) `[project].version` | `0.130.1` | `pip` / `uv` 装包 |
| 锁文件 | [uv.lock](../uv.lock) `package.gold-etf-analyzer` | `0.130.1` | `uv sync --frozen`（CI） |
| PWA 缓存 | [static/sw.js](../static/sw.js) `const VERSION` | `v0.130.1` | Service Worker 缓存名 `gold-shell-*` / `gold-runtime-*` |

**运行中验证**（主入口 `192.168.0.204:8888`）：

```
GET /openapi.json  →  info.version = 0.129.1   ← ⚠ 服务未重启（零业务改动，见下）
GET /              →  307 → /static/trend.html → 200
```

> ✅ **服务已用 systemd 重启**（`gold-etf-analyzer.service`），运行中 = `0.129.1`。
> **线上三个 500 端点已全部恢复**：
> - `GET /api/v1/auth/me` → **200**（V0.129.0 的 `load_only` 补三列）
> - `GET /api/v1/admin/users` → **200**（V0.129.1 的生产 MySQL 定向 ALTER）
> - `POST /api/v1/auth/register` → **403 registration_disabled**（生产注册端点已关闭）
>
> ⇒ **全部 90 个 GET 端点扫一遍：0 个 5xx**。
> ⚠ 回归本版时**两个版本号要一起看**：V0.129.0 = 代码侧（SQLite 迁移 + `load_only`），
> V0.129.1 = 库侧（生产 MySQL 定向 ALTER）⇒ **只升代码不 ALTER 库，端点仍会 500**。

> ✅ **服务已用 systemd 重启**（`gold-etf-analyzer.service`，2026-11-07 10:06 首次拉起、
> 2026-12-06 重启加载 V0.128.7）。这台机器上 8888 本来就是 systemd 托管的，
> **不需要**手动 `kill` + `setsid` 起进程 —— 用下面这条即可：

```bash
sudo systemctl restart gold-etf-analyzer.service
sleep 12 && curl -s http://192.168.0.204:8888/openapi.json | grep -o '"version":"[^"]*"'
```

> 📌 unit 文件：`/etc/systemd/system/gold-etf-analyzer.service`
> （`WorkingDirectory=/home/surui/gold-etf-analyzer`、
> `EnvironmentFile=…/.env.prod`、`Environment=PYTHONPATH=…/src`、
> `ExecStart=…/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8888 --no-access-log`、
> `Restart=on-failure`）。
> ⚠ **用 systemd 而不是手动起进程**：手动起的实例不会跟着 systemd 走
> （机器重启后就没了），而且会和 systemd 的实例**抢 8888 端口**。
> ⚠ 旧的「`kill <pid>` + `setsid`」写法仍可用于**临时**实例，
> 但**不要**用它替代 systemd（`setsid` 脱离会话是为了会话结束后进程不死 ——
> 这在 systemd 托管下是多余的）。

### 为什么这 4 处必须一样

| 漏同步的后果 | 实测过的现象 |
|---|---|
| `sw.js` 落后 | 浏览器**不重装 SW** ⇒ 不清缓存 ⇒ 「HTML 新 + JS 旧」错配（V0.100.1 home.html 今日要闻不显示标题） |
| `uv.lock` 落后 | CI 的 `uv sync --frozen` 直接失败（lockfile 与 pyproject 不一致） |
| `pyproject.toml` 落后 | 装出来的包版本号是错的，`pip show` 与运行时对不上 |

前两条**有门禁管**（`check_pwa_assets.py` 查 `__init__.py` ↔ `sw.js`；
CI 的 `uv sync --frozen` 查 `pyproject.toml` ↔ `uv.lock`），
但 2026-10-24 之前**本地跑任何门禁都发现不了 `uv.lock` 漂移** ——
所以新增了 `scripts/check_version_sync.py`（见下）。

---

## 二、版本状态矩阵

四个来源对「有哪些版本」的覆盖并不一致 —— **这是正常的**，
因为它们回答的是不同问题。但差异必须**已知且可查**。

| 来源 | 数量 | 回答什么问题 |
|---|---|---|
| `__version__` bump 史 | **97** 个版本 | 哪些版本真正 bump 过版本号（= 发过版） |
| [CHANGELOG.md](../CHANGELOG.md) | **74** 段 / 73 个唯一版本号 | 发版史的**人读**记录 |
| [docs/releases/](releases/) | **14** 份**里程碑文档**（V0.120.5 起替代逐版 notes） | 阶段的演进脉络（根因 / 修法 / 验证 / 教训） |
| git tag | **132** 个（本地 132 / 远端 132，V0.128.8 发版后同步） | 按版本 checkout 的锚点 |

> ⚠️ **上表 4 个计数是 V0.121.0 逐项实测改写的** —— 上一版写的是
> 「74 / 49 段·48 个 / 58 份 / 113 个」，其中 **3 个都偏低**
> （实测 bump 史 78 而非 74、CHANGELOG 53 段而非 49、releases 已合并为 7 份而非 58 份）。
> ⇒ 这正是 §3.3 说的那类「**内容腐化**」：**门禁只校验版本号，不校验计数**，
> 所以计数腐化不会报红，只能靠人工复核 —— 本轮顺手订正。
> （V0.121.2 只加了 1 段 CHANGELOG / 1 次 bump / 1 个 tag ⇒ 79→80、54 段→55 段、115→116；
> V0.121.3 同理 ⇒ 80→81、55 段→56 段、116→117；
> V0.121.4 同理 ⇒ 81→82、56 段→57 段、117→118；
> V0.122.0 同理 ⇒ 82→83、57 段→58 段、118→119，**另加 1 份里程碑文档**（M7）⇒ 7→8 份；
> V0.123.0 同理 ⇒ 83→84、58 段→59 段、119→120，**另加 1 份里程碑文档**（M8）⇒ 8→9 份；
> V0.124.0 同理 ⇒ 84→85、59 段→60 段、120→121，**另加 1 份里程碑文档**（M9）⇒ 9→10 份；
> V0.125.0 同理 ⇒ 85→86、60 段→61 段、121→122，**另加 1 份里程碑文档**（M10）⇒ 10→11 份；
> V0.126.0 同理 ⇒ 86→87、61 段→62 段、122→123，**另加 1 份里程碑文档**（M11）⇒ 11→12 份；
> V0.127.0 同理 ⇒ 87→88、62 段→63 段、123→124，**另加 1 份里程碑文档**（M12）⇒ 12→13 份；
> V0.127.1 同理 ⇒ 88→89、63 段→64 段、124→125，**里程碑仍是 13 份**（hotfix 并入 M12）。）
>
> **60 段 ≠ 59 个唯一版本号**：`V0.97.2` 有 2 段 —— `## [V0.97.2 hotfix]` 在前、
> `## [V0.97.2]` 在后。hotfix **没有 bump 版本号**（该段自己写明了这点），
> 所以它是同一个版本号的第 2 段，不是重复 bug。门禁 `check_version_sync.py`
> 把 hotfix 后缀排在同版本基础段**之上**，因此这段顺序是合法的。
>
> **121 个 tag = 120 个版本号 tag + 1 个 `v0.97.2-hotfix`**（后者不是版本号形态的 tag，
> 但确实是真实存在的发布锚点，**而且它也是 annotated**）。
> 其中 annotated **115** / lightweight **6**（115 + 6 = **121** ✅ 自洽）。
> （**已推送的 114 个**此前逐个比对 `git rev-parse <tag>^{commit}` 与
> `git ls-remote --tags` 的 `^{}` 行，**指向不一致的 0 个** ⇒ 本地与远端一致；
> 本轮新增的 2 个也已逐一比对：`v0.121.1` → `a3153db`、`v0.121.2` → `f823909`，**均一致**。）
> （⚠️ 上一版此处写的「annotated 102 / lightweight 7」**两个数都差 1** —— lightweight 实为 6 个
> （v0.51.0 / v0.51.1 / v0.64.0 / v0.65.0 / v0.66.0 / v0.82.0，见本文件下方那张表）。
> 本版按 `git for-each-ref --format='%(objecttype)'` **实测**改写。）
> 📌 **V0.122.0 又订正了一处**：上一版写「annotated 111 / lightweight 6」⇒ 和为 117，
> **与它自己写的 118 个 tag 对不上**；实测 118 个里有 **112** 个 annotated，
> 加本轮新 tag（annotated）⇒ **113**。这类「同一段里两个数互相矛盾」只有实测能发现。
>
> ✅ **V0.121.1 与 V0.121.2 都已推送**（2026-11-07）—— 远端与本地**一致**。
> - 起因是**本机 DNS 解析不了境外域名**（路由器 `192.168.0.1` 只解析国内域名；
>   `ping 8.8.8.8` 通、`getent hosts github.com` 不通）⇒ 首次推送失败；
>   收尾时 DNS 已恢复（`getent hosts github.com` → `20.205.243.166`、`curl https://github.com` → 200）。
> - 推送走 **`GH_TOKEN` 环境变量 + `gh auth git-credential`** ⇒ token **不进 argv、不落盘、
>   不进 `remote.origin.url`**。
> - ✅ **远端已核实**：`git ls-remote --tags` 去掉 `^{}` 行后 **116 个**（此前 114）
>   ⇒ 本地与远端一致；`v0.121.1` → `a3153db`、`v0.121.2` → `f823909`；
>   `refs/heads/main` = `eec4ddd` = 本地 HEAD。
> - ⚠️ 本枚 PAT 在 chat 里明文出现过 ⇒ **建议用完即轮换**。
>
> ✅ **V0.121.3 已推送**（2026-11-07 11:01）—— 远端与本地**一致**。
>
> | 项 | 值 |
> |---|---|
> | `refs/heads/main` | `1e41af5` = 本地 HEAD ✅ |
> | `refs/tags/v0.121.3` | tag 对象 `ac170e8`；`^{}` 行 = `1e41af5` ✅ 与本地 `git rev-parse v0.121.3^{commit}` 一致 |
> | 远端 tag 数（去掉 `^{}` 行） | **117** = 本地 117 ✅ |
>
> **这次推送是被网络逼出来的**：本机到 GitHub 的通道**绝大部分时间是断的** ——
> 路由器 DNS `192.168.0.1` 解析 `baidu.com` 成功、解析 `github.com` / `pypi.org` 超时；
> 12+ 个裸 IP（`curl --resolve`）绝大多数超时，SSH 22/443 不通；本机**没有 IPv6**。
> ⇒ 走的是「**持续重试直到窗口打开**」的路子：
> ① 先用 **DoH**（`dns.alidns.com` / `doh.pub`）绕开系统 DNS 拿到 GitHub IP；
> ② 并行探测这些 IP，通了就用 **git 2.43 的 `http.curloptResolve`**（`host:port:address`，
>    SNI 仍带 github.com）**完全绕开 DNS**；
> ③ **不依赖 `git push` 管道末尾的 `tail`**（它的退出码恒为 0，会把失败伪装成成功）——
>    必须取 `${PIPESTATUS[0]}` 或不接管道；
> ④ 成功判据 = **`ls-remote` 读回的 `refs/heads/main` == 本地 HEAD**，不是「命令没报错」。
>
> ⚠️ **两个独立的前提**：网络窗口 + **classic PAT**（gh keyring 里那枚
> `github_pat_` fine-grained 的**没有写权限**，只有 classic 能 push）。
> 本枚 classic PAT 同样在 chat 里明文出现过 ⇒ **用完即轮换**。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.120.1` 是 **tag 对象**
> 的 SHA，`refs/tags/v0.120.1^{}` 才是它指向的 **commit** SHA；统计数量时
> 必须把 `^{}` 行去掉再数，否则 114 个 tag 会数成 222 行左右（实测 `ls-remote --tags` 原始行数
> = 220 + 2 = 222）。**本地与远端的 116 个同理**（`v0.121.1` 与 `v0.121.2` 都是 annotated
> ⇒ 原始行数已从 222 变成 **222 + 2 + 2 = 226**，实测 `ls-remote --tags` 原始行数 **226**，与推算一致）。
> （`v0.121.3` 也是 annotated ⇒ 本地 `ls-remote --tags` 原始行数将为 **228**。）

> **本轮把 `## [Unreleased]` 段转正成了 `## [V0.116.1]`** —— 起因是 CI 修绿这轮
> **改了 `static/*.html` 与 `static/i18n/*.js`**（`ask.html` / `weights.html` / 3 个 i18n 文件），
> 按 V0.100.1 规则**必须 bump `sw.js` VERSION** ⇒ 应用代码变了 ⇒ 不能留在 Unreleased。
> 门禁 `check_version_sync.py` 只匹配 `## [V...]`，**不把 Unreleased 当版本段** ——
> 所以 Unreleased 存在不会让「CHANGELOG 最新版本段 == 应用版本」这条断言失真。

### 已知且**故意**保留的缺口

> ⚠️ 下表是 **V0.121.0 逐项实测重算**的（脚本对比「tag 集合 / CHANGELOG 段集合 /
> `__version__` bump 史集合」三个集合的两两差集），
> 口径随 V0.120.5 的文档收敛而变过：**逐版 release notes 已移出仓库**（改由 git tag 承载），
> 所以「有没有 release notes」不再是可查的仓库内事实 —— 缺口改用**可查的三集合**来表述。

| 缺口 | 数量 | 为什么保留 |
|---|---|---|
| 有 tag 但 CHANGELOG 无段 | 63 | V0.10.0~V0.98.0 的早期版本只打了 tag，没进 CHANGELOG（CHANGELOG 体系本身是后建的）。**老版本不追溯补录**，以 git 历史为准 |
| 有 CHANGELOG 段但无 tag | 2 | V0.101.0 / V0.102.0 —— 这两个是**从未 bump 过版本号**的功能批次标签（代码已随 V0.103.0 上线），刻意不占版本号 |
| 有 `__version__` bump 但 CHANGELOG 无段 | 32 | V0.74.0~V0.98.0 的中段版本（bump 了版本号但没写 CHANGELOG 段）。同上，**不追溯补录** |

> **V0.117.0 的 release notes 存在但无 CHANGELOG 段 / 无 `__version__` bump / 无 tag ——
> 这是正确的**。它是**规划文档**，还没发版。三者都缺席 = 状态自洽。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。

---

## 三、当前在途：V0.117.0（规划中，0% 实施）

| 项 | 状态 |
|---|---|
| 方向文档 | ✅ [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)（标 `planning · 未实施`） |
| 完整推理 | ✅ [roadmap.md](roadmap.md) |
| 缺陷清单 | ✅ [roadmap.md](roadmap.md) |
| **代码** | ❌ 一行都没有 |
| `__version__` | ❌ 未 bump（V0.117.0 是方向文档，**不占版本号**） |
| CHANGELOG 段 | ❌ 无（未发版） |
| git tag | ❌ 无（未发版） |

**判据**：文件头写着 `planning · 未实施` 的 release notes = 方向记录，不是交付记录。
[releases/index.md](releases/index.md) 里对应行带 📋。

### 另一条线：CHANGELOG 的 `## [Unreleased]`（已转正为 V0.116.1）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 版本状态整合（发版史对账 / 单一真源文档 / 两道新门禁 / tag 补推与核对）**+ CI 修绿**（ruff ×2 + 10 个预存 pytest 失败） |
| `__version__` | ✅ 已 bump 到 `0.116.1`（4 处同步） |
| git tag | ✅ `v0.116.1` |

> **原本计划不改版本号**：当时那轮只改**记录与门禁**、不动应用代码，
> 按 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 的约定该留在 `[Unreleased]`。
> 后来的 CI 修绿这轮**改了 `static/*.html` 与 `static/i18n/*.js`** ⇒ 按 V0.100.1 必须 bump sw.js
> ⇒ 应用代码变了 ⇒ 整段转正为 `## [V0.116.1]`。
> （仓库里有同样的先例：`V0.97.2 hotfix` 段明确写了「不 bump 版本号」。）

### 更早一轮：V0.116.2（2026-10-25）

同样的规则、同样的判据，又触发了一次**真实发版**：

| 项 | 状态 |
|---|---|
| 内容 | ✅ 3 处静默失效的前端缺陷（`admin/users.html` 整页渲染成 i18n 键字面量 / `/ask` 状态条带 `hidden` 永不可见 / dismiss 勾选框没接上 `warning.js`）+ 2 处门禁缺陷（i18n 门禁只扫顶层目录 / 浏览器门禁缺端到端断言） |
| `__version__` | ✅ 已 bump 到 `0.116.2`（4 处同步） |
| git tag | ✅ `v0.116.2` |

> 触发条件同样是**改了 `static/*.html`**（`ask.html` / `admin/users.html`）
> ⇒ 按 V0.100.1 必须 bump `sw.js` ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。
>
> 📌 **这轮还留了一件没做的事**：生产库 `users` 表缺 `role` 列
> ⇒ `GET /api/v1/admin/users` / `POST .../reset-password` / `GET /api/v1/auth/me` 三个端点返 500。
> 修它要**改生产 SQLite 库** ⇒ 留给用户决定，本轮只报告不改。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md §5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。

### 更早一轮：V0.116.3（2026-10-25）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 命令面板自动聚焦被 V0.113.0 的 `visibility` 过渡打没了（`focus()` 被浏览器**静默丢弃**）+ 聚焦断言从 flaky 改成**确定性**判据（`transition-delay` 钉住可见时刻） |
| `__version__` | ✅ 已 bump 到 `0.116.3`（4 处同步） |
| git tag | ✅ `v0.116.3` |

> 触发条件同样是**改了 `static/*.js`**（`command-palette.js`）
> ⇒ 按 V0.100.1 必须 bump `sw.js` ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。
>
> 📌 **这轮的一条元教训**：判据本身也会骗人 —— 我第一版判据用
> `transition-duration` 拉长过渡，回退实现后门禁**连报两次「全绿」**；
> 而 `visibility` 是离散插值（第一帧就翻），加长 duration **根本不管用**，
> 正确杠杆是 `transition-delay`。**断言没被证伪过，就不算数。**

### 更早一轮：V0.116.4（2026-10-25）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 命令面板输入「决策」落到趋势追踪（场景落地页被第一个子页顶掉）+ 命中分析 Tab 异常路径不再整块崩 + 门禁不再把 429 限流误判成 JS 错误 |
| `__version__` | ✅ 已 bump 到 `0.116.4`（4 处同步） |
| git tag | ✅ `v0.116.4` |

> 起因是**用户反馈**：「点击决策的时候看到的页面是趋势追踪」。
> 但实测发现**顶栏 / 首页场景卡 / 手机抽屉三处「决策」一直是对的**（都指向 `/scoring`），
> 全站 60+ 个「决策」链接没有一个指向 trend —— 唯一的例外是**命令面板**。
>
> 触发条件是**改了 `static/*.js`**（`command-palette.js` + `scoring.js`）
> ⇒ 按 V0.100.1 必须 bump `sw.js` ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。
>
> 📌 **这轮的一条教训**：同一个入口（进「决策」）在实现上有 **4 条独立路径**
> —— 顶栏 / 场景卡 / 抽屉 / 面板。前三条共用 `SCENES.path`（同源，不会漂移），
> 面板是**另外派生**的 ⇒ 漂移就发生在派生那一层。
> **同源派生的东西要连「顺序」一起同源**，不只是「集合」同源 ——
> 而面板里「第一条命中」是**有语义的**（默认选中 + 回车）。

### 再上一轮：V0.118.1（2026-10-26）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 宏观因子新增「末次落库」兜底层（上游源挂时退回**真实读数**而不是 2026-08-28 的内置常量，`dxy` 96.5 → 101.81）；`MacroFactorOut` 新增 `tier` 字段让降级可辨认；权重页「当前生效」列的滞后提示覆盖**所有**源（原先只对手动值生效）；顺带修掉 `/ask` 的 `get_market_overview` 工具**每次调用都失败**这个线上真 bug（`TrendService` 第 2 位位置参数误传 `MarketDataRepository`） |
| `__version__` | ✅ 已 bump 到 `0.118.1`（4 处同步） |
| git tag | ✅ `v0.118.1` |

> 起因是**用户诉求**：「宏观因子手动校准的数值没有跟踪关键参数更新来更新，
> 修复这个 BUG」。
>
> 实测触发条件是**本机 DNS 解析不了境外域名**（路由器只解析国内域名，
> 且间歇性发生）⇒ 3 个宏观自动源同时不可用 ⇒ 全部退回 2026-08-28 的常量，
> 而 `daily_macro_factors` 里明明存着前几轮抓到的真值。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。

#### 推送状态：✅ **已推送**（2026-12-16 · **SSH**，tags `v0.129.0` + `v0.129.1`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `7f8d951` | `7f8d951` | ✅ |
| `refs/tags/v0.129.0` / `^{}` | `26dcc37` / `a7c5489` | 同 | ✅ |
| `refs/tags/v0.129.1` / `^{}` | `d6e8343` / `7f8d951` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **136** | **136** | ✅ 差 0 |

> 📌 推送走 **SSH**（remote = `git@github.com:surui1981/gold-etf-analyzer.git`）⇒ 无需 token。
> 判据是**远端回读**（`git ls-remote`），不是 `git push | tail` 的退出码（恒 0）。
> ⚠ 两个 tag **各指向自己的发版 commit**（`v0.129.0` → `a7c5489`，`v0.129.1` → `7f8d951`），
> 其后是纯文档 commit —— 与既有 tag 的指向约定一致。

#### 推送状态：✅ **已推送**（2026-12-18 · **SSH**，tag `v0.130.0`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `f1b801f` | `f1b801f` | ✅ |
| `refs/tags/v0.130.0` / `^{}` | `de41588` / `f1b801f` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **137** | **137** | ✅ 差 0 |

#### 推送状态：✅ **已推送**（2026-12-22 · **SSH**，tag `v0.130.1`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `83581cf` | `83581cf` | ✅ |
| `refs/tags/v0.130.1` / `^{}` | 同上 / `83581cf` | 同 | ✅ |
| `refs/tags/v0.130.0` / `^{}` | 同上 / `f1b801f` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **138** | **138** | ✅ 差 0 |

> 📌 推送走 **SSH** ⇒ 无需 token。判据是**远端回读**（`git ls-remote`），不是 `git push | tail` 的退出码（恒 0）。

### 本轮：V0.130.1（2026-12-22 发版 · 迁移链的 4 个 bug 修掉）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 修 V0.130.0 的**迁移链测试模式**当场抓出的 4 个真缺陷 + drift 门禁补「默认值」这一维 |
| 🐛 **4 个 bug** | ① `gold_inventory_daily.id` 漏 `primary_key=True`（SQLite 里不是 rowid 别名 ⇒ 插入不自动赋值）②③ `a3f2c1d5e6f7` 的**手写重建** DDL 漏 `DEFAULT CURRENT_TIMESTAMP`（⇒ 重建后没有库侧默认值 ⇒ ORM 省略该列 ⇒ INSERT 炸 / 静默存 NULL）④ `users` 建表无守卫（V0.129.0 已修） |
| ⚠ **为什么生产没踩到** | 生产与开发库的表**都是 `create_all` 建的**（形状本来就对）⇒ **只有「按迁移链从零建库」会撞上** ⇒ **这个仓库从来没真正验证过「从零部署」这条路** —— 而那正是新环境部署会走的路 |
| ⚠ **对生产零影响** | 修的是**迁移文件**，而生产的 `alembic_version` 已越过那些 revision ⇒ 文件再也不会被读到（已实测生产这三张表都正确：都有 PK、都有 `now()` 默认） |
| ✨ **drift 门禁补「默认值」** | 此前只比列集合 / 类型 / 唯一性 / 可空性 ⇒ 漏掉「ORM 省略该列、库里没默认值 ⇒ INSERT 炸」这一类。⇒ 已知豁免 1 条（`news_scores.scored_at`：契约不符但实测库里无 NULL） |
| 🧪 **修一个「碰巧绿」的测试** | `test_ai_chat` 的排序断言依赖 `ORDER BY last_message_at DESC` 的**并列顺序** ⇒ 而 `CURRENT_TIMESTAMP` 只有**秒级精度** ⇒ 同一秒建的行时间戳相同 ⇒ 顺序由查询计划决定 ⇒ 不可依赖 ⇒ 改成显式给不同时间戳 |
| 迁移 | ⚠ 改了 **3 个迁移文件**（`s1t2u3v4w5x` / `a3f2c1d5e6f7`）⇒ **只影响「从零建库」**；生产**零影响**（版本号已越过）· **零生产库写入** |
| `__version__` | ✅ 已 bump 到 `0.130.1`（4 处同步；`uv.lock` 由 `uv lock --offline` 生成） |

### 本轮：V0.130.0（2026-12-18 发版 · 工程化 P1 门禁可信）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **工程化 P1**（[engineering-plan.md](engineering-plan.md) §三 E/F/G）—— 让**门禁真的可信** |
| 起因 | V0.128.8 审计查到的缺口：**16 道门禁里 CI 只跑 9 道**，剩下 7 道**只存在于仓库、CI 从不执行**（**只存在不跑**的门禁连坏都发现不了） |
| ✨ **7 道手动门禁全部接进 CI** ⇒ **17/17 全在 CI 里跑** | ① `check_freshness_consistency.py`（纯静态）② `check_nav_context.mjs`（此前只被 `check_static_js.py` 当**非阻塞**冒烟跑 ⇒ 真门禁必须能红）③ `check_routes.py`（⚠ 它起**真实** in-process uvicorn ⇒ 走 lifespan ⇒ **会跑 alembic ⇒ 会改库** ⇒ 必须给**临时库**）④ 4 道**浏览器**门禁经 `scripts/ci_browser_gates.sh`（临时库起服务、跑完清理） |
| 🐛 **浏览器门禁三个坑** | ① **缺 `setCacheEnabled(false)`** ⇒ 正是 [roadmap.md §5.1](roadmap.md) 的「goto 无限期挂死」形态（实测：缓存开 6 次导航挂 4 次、缓存关 8 次全过）② **Chrome 路径写死** `/home/surui/...` ⇒ 改成 `CHROME_PATH` 优先 + 常见位置回退，**找不到就明确报错退出**（门禁悄悄不跑比门禁红更坏）③ `uv run` 会重建本项目包 ⇒ 只读 site-packages 上报 Permission denied ⇒ 改用 venv 的 python 直跑 |
| ✨ **「CI 跑几道」这个派生数字也守** | `check_readme_facts.py` 新增「**CI 跑门禁**」一项 ⇒ README 的「CI 跑其中 N 道」此前**无人校** ⇒ 长期腐化（实测写 7、实际 9）。口径 = ①`ci.yml` 直接调的 ②经 pytest 包的 ③经 shell 包的三类**并集** |
| ✨ **`PM_TEST_SCHEMA=migrations` 测试模式** + CI 的 **`schema-migration`** job | 默认 `create_all` ⇒ 测试库**永远等于 ORM** ⇒ 真实 schema 漂移**结构上测不出来**（V0.129.0 的生产事故正是这样活到线上的）⇒ 新模式按**生产启动路径**建库（`alembic upgrade head` **+** `ensure_sqlite_columns`），每用例**只清数据不重建表** ⇒ 跑在与生产同源的 schema 上。⚠ 踩坑：删库文件前必须先 `engine.dispose()`（否则 SQLite 继续用旧 inode）；唯一会动 schema 的那个用例要自己把列加回来 |
| 🔧 **迁移个数不再写死** | 5 处「32 个」改成「那些迁移」—— V0.129.0 加了第 32 个、**恰好又对上了**（纯属巧合）⇒ 写死的数字每次加迁移都会腐化 |
| 门禁 | ✅ **17/17 道在 CI 里跑**（新增 4 个 step + 1 个 job）· 反向验证：把 facts 的「CI 跑门禁」改成 3 ⇒ 门禁立即报红 |
| 🐛 **浏览器门禁接进 CI 时实测抓出的 4 个坑** | ① 4 道门禁**缺 `setCacheEnabled(false)`**（⇒ roadmap §5.1 那个 goto 挂死形态）② **Chrome 路径写死** `/home/surui/...` ⇒ CI 上必然找不到 ③ **固定 sleep**（2s/1.5s/4s）在冷启动服务上不够 ⇒ i18n 还没 apply ⇒ 断言误报「翻译缺失」⇒ 改成**轮询** `document.body[data-lang]` ④ **health chip 在「没有数据源」时渲染「数据加载中…」**（`sources` 恒为 `{}` ⇒ total=0）⇒ 断言 `\d+/\d+` 必红 ⇒ 改成**桩掉** `/api/v1/market/health`（固定载荷）⇒ 断言跑在确定输入上 |
| 🐛 **迁移链测试模式当场抓出 4 个真 bug** | 都只影响「**按迁移链从零建库**」：① `gold_inventory_daily.id` 漏 `primary_key=True`（SQLite 里不是 rowid 别名 ⇒ 插入不自动赋值）②③ `a3f2c1d5e6f7` 的**手写重建** DDL 漏了 `DEFAULT CURRENT_TIMESTAMP`（⇒ 重建后没有库侧默认值 ⇒ ORM 省略该列 ⇒ INSERT 炸 / 静默存 NULL）④ `users` 建表无守卫（V0.129.0 已修）。⚠ **生产没踩到**：生产与开发库的表**都是 `create_all` 建的**（形状本来就对）⇒ **这个仓库从来没真正验证过「从零部署」这条路** —— 而那正是新环境部署会走的路。⚠ **修迁移文件对生产零影响**（版本号已越过那些 revision ⇒ 文件再也不会被读到；已实测生产这三张表都正确） |
| 🐛 **drift 门禁补上「默认值」这一维** | 此前只比列集合/类型/唯一性/可空性 ⇒ 漏掉了「ORM 会省略该列、库里没默认值 ⇒ INSERT 炸 / 静默存 NULL」这一类。⇒ 已知豁免 1 条（`news_scores.scored_at`：契约不符但实测无 NULL） |
| ✅ **CI 条件下的浏览器门禁实测全绿** | 隔离实例（临时库 + 死代理 + `MARKET_PROVIDER=mock`）⇒ `check_v084` 27 · `check_v084_interactive` 通过 · `check_v085` 51 · `check_v086` 36 ⇒ **4/4 通过** |
| 🔧 **开发 SQLite 也收敛了** | `data/gold_etf.db` 的 `users` 此前还是 legacy 形状（`alembic_version` 停在 `t2u3v4w5x6y`）⇒ 跑迁移链后收敛（`u3v4w5x6y7z`）⇒ **drift 门禁对开发库也全绿**（已实测）· 改前先备份到 `data/backups/gold_etf-dev-pre-converge-*.db` |
| 迁移 | ✅ **零业务代码改动**（只改门禁与流水线，不碰 `src/app` 的业务逻辑）· **零生产库写入** |
| `__version__` | ✅ 已 bump 到 `0.130.0`（4 处同步；`uv.lock` 由 `uv lock --offline` 生成） |
| 服务 | ⚠ **待重启** —— 但本版**零业务代码改动** ⇒ **不重启也无任何功能影响**（只影响 `/openapi.json` 的 `info.version`） |

### 本轮：V0.129.1（2026-12-16 发版 · 生产库收敛）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **生产 MySQL 的 `users` 表定向 ALTER**（legacy 形状 → ORM 形状）+ **关闭生产注册端点** |
| 起因 | V0.129.0 只在 **SQLite** 侧收敛了形状；**生产 MySQL 禁跑 Alembic** ⇒ 只能定向 ALTER |
| ✨ **做了什么** | 8 步：加 `role` → email 从 username 回填（`owner` → `owner@localhost.local`）→ `role='owner'` → email 改 NOT NULL → 丢 `uq_users_username` → 丢 `username` → 丢 `is_default` → 索引改名 `ix_users_email` |
| 🔧 **工具** | 新增 `scripts/converge_users_mysql.py`：`--rehearse`（同库**影子表**跑完整套 ALTER，验完删掉，**不需要 root**）/ `--dry-run` / `--apply` / `--rollback`（**反向 DDL**）· 幂等（已是目标形状 ⇒ 空计划）· 日志密码打码 |
| 🔒 **顺带修掉一个真实缺陷** | **生产注册端点此前是开着的**：`.env.prod` **没有** `ALLOW_REGISTRATION` ⇒ 取默认 `true` ⇒ 实测 `POST /api/v1/auth/register` 返回 **200 并真的建了一行用户** ⇒ 已补 `ALLOW_REGISTRATION=false`。⚠ `.env.prod.example` 里**本来就有**这一项 ⇒ **从 example 拷出来的老 `.env.prod` 未必有** ⇒ 升级时要逐项对一遍（已写进 `deployment.md` §1.3） |
| 🔒 **安全前置**（`engineering-plan.md` §二 D 逐条做完） | ① 备份 `data/backups/gold_etf-2026-12-16.sql.gz`（25 张表）② 验"能恢复"：gzip 流完整 + CREATE TABLE 数与库一致 + **把 dump 里的 `users` 恢复到影子表逐行比对 ⇒ 逐行一致**（官方 `verify_backup_restore.sh` 需 root 的 `debian.cnf` ⇒ 用了等效的自验）③ **影子表演练** 8 步全过 + 核对通过 + 影子表已清理 + **真表未被触碰** ④ 才动真表 ⑤ 反向计划已备 |
| ✅ **验收** | 服务已重启（`info.version = 0.129.1`）⇒ `/auth/me` **200**（此前 500）· `/admin/users` **200**（此前 500）· `POST /auth/register` **403 registration_disabled**（此前 200 建用户）⇒ **全部 90 个 GET 端点扫一遍：0 个 5xx** |
| ⚠️ **回滚** | 代码可 `git revert`；**库结构要反向 DDL**（`--rollback`）⇒ 这正是本版**单独占版本号**的原因 |
| 迁移 | ⚠️ **改了生产数据库结构**（ADD/DROP COLUMN + 索引改名）· 零 Alembic（MySQL 分支禁跑） |
| `__version__` | ✅ 已 bump 到 `0.129.1`（4 处同步；`uv.lock` 由 `uv lock --offline` 生成，**非手改**） |

### 本轮：V0.129.0（2026-12-15 发版 · 工程化 P0 止血）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **工程化 P0 止血**（[engineering-plan.md](engineering-plan.md) §二 P0 的 4 步）—— 修 V0.128.8 审计查出的线上缺陷，并加门禁让**同类缺陷下次必被拦住** |
| 🔴 **根因** | `users` 表有**三种形状**（迁移链建的 `email`+`role` / 开发 SQLite 与生产 MySQL 的 `username`+**无 `role`**），而三处的 `alembic_version` 都写着 head ⇒ **版本号在骗人**（V0.75.0 的 `op.create_table("users")` **无守卫** ⇒ 在已有该表的库上必炸 `table users already exists`，实测复现） |
| 🐛 **两个独立缺陷** | ① schema 缺 `role` 列 ⇒ `SELECT` 报 1054 ② **`require_user` 的 `load_only` 漏了 `created_at`/`updated_at`/`last_login_at`** ⇒ deferred 加载 ⇒ session 关闭后读 ⇒ `DetachedInstanceError` ⇒ **即使 schema 完全正确也 500**（已在正确 schema 的库上实测复现）⇒ 只修 schema **不够** |
| ✨ **新迁移 `u3v4w5x6y7z`** | 收敛 legacy → ORM（email 从 username 取值 / role=owner / 丢弃 username 与 is_default —— 全仓不读）；⚠ 必须 `batch_alter_table(recreate="always")`（SQLite 直接 DROP COLUMN 会失败）；幂等 + 新建库路径 no-op |
| 🔧 **建表守卫** | `d5f81a3c9b47` 的 `users`/`sessions` 加存在性守卫。⚠ 守卫只包住各自那一张表（否则 sessions 被跳过 ⇒ `no such table: sessions`）；⚠ 存在性要在建表**之前**判断并记住（否则新建库的 `ix_users_email` 被跳过） |
| ✨ **新门禁 `check_schema_drift.py`** | **ORM ↔ 真实库逐列对账**（列集合/类型家族/唯一性/可空性），补上三处「只会说绿」的洞：① 测试库 `create_all` ⇒ 永远等于 ORM ② CI 不跑迁移链 ③ `_verify_mysql_schema()` 只比表名。⚠ CI 模式**必须复现完整启动路径**（alembic + `ensure_sqlite_columns`，否则误报 `positions.deleted_at`）；⚠ 可空性**只报危险方向**；⚠ MySQL 的 `BOOLEAN` 是 `tinyint(1)` 别名（必须读 `column_type`） |
| ✨ **`_bootstrap_default_user()`** | 它此前**只存在于注释里**（代码里从来没有）⇒ 单用户模式下 `/ask`、`/auth/me`、收藏等端点**直接 401**。⇒ 补上（幂等 / 两种形状都兼容 / 按方言读列 / 失败不阻断启动） |
| 门禁 | ✅ 新增 `check_schema_drift.py`（CI 已接入）+ **34 个新测试**（迁移 10 + 门禁 21 + 引导 3），**反向验证逐条做过**（临时回退修复 ⇒ 各自变红） |
| 迁移 | ⚠ **1 个新 revision**（`u3v4w5x6y7z`，SQLite）· **零生产库写入**（生产 MySQL 的收敛是定向 ALTER ⇒ 独立发 **V0.129.1**） |
| `__version__` | ✅ 已 bump 到 `0.129.0`（4 处同步；`uv.lock` 由 `uv lock --offline` 生成，**非手改**） |
| 服务 | ⚠ **待重启** —— 重启后 `/auth/me` 恢复；但 **`/admin/users` 与 `/auth/register` 仍 500**（生产 MySQL 未收敛 ⇒ V0.129.1） |

### 本轮：V0.128.8（2026-12-10 发版 · 文档批次：部署 runbook 重排 + 工程化审计与计划）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **纯文档批次**（只改 `docs/` 与 `scripts/`）：① `docs/deployment.md` 按**实际生产**重排（主线从「Docker + SQLite」改成「systemd + uvicorn + MySQL 8」，Docker 降为备选，两条同骨架）② 新建 `docs/engineering-audit.md`（工程化现状实跑审计）③ 新建 `docs/engineering-plan.md`（P0/P1/P2 改进计划 + 版本路线）④ `scripts/check_docs_claims.py` 加 `alembic_version` 豁免 |
| 起因 | 用户要求「提交到 GIT，并给出版本变化路线」⇒ 提交前先做了一次**实跑审计**，顺带把部署文档与实际生产对齐 |
| 🔴 **审计中查出的线上缺陷（本轮只记录，未修）** | ① **生产 MySQL 的 `users` 表与 ORM 脱节** ⇒ `GET /api/v1/auth/me`、`GET /api/v1/admin/users`、`POST /api/v1/auth/register` **三个端点在生产返回 500**（实测 `Unknown column 'users.role'`）· 根因：`users` 表有**三种形状**（迁移链建的 / 开发 SQLite 的 / 生产 MySQL 的），而 `alembic_version` 三处都写着 head ⇒ **版本号在骗人**（V0.75.0 的 `op.create_table("users")` 无 `has_table` 守卫，在真实库上必炸 `table users already exists`）· 另：`require_user` 的 `load_only` 漏了 `created_at`/`updated_at`/`last_login_at` ⇒ Pydantic 序列化触发 deferred load → `DetachedInstanceError` ⇒ **即使 schema 正确也 500** ② **CI 不验证生产同款 schema**（测试库用 `create_all` 建 ⇒ 永远等于 ORM ⇒ 这类脱节**结构上测不出来**；CI 也不跑迁移链、不跑 MySQL） |
| 修法与排期 | ✅ 已写入 [engineering-plan.md](engineering-plan.md)：**V0.129.0** = P0 止血（users 表收敛 + `load_only` 修复 + `check_schema_drift.py` 门禁 + `_bootstrap_default_user`）· **V0.129.1** = 生产 MySQL 定向 ALTER（**单独占版本号**：代码可 `git revert`，库结构变更要反向 DDL + 数据回填）· **V0.130.0** = P1 门禁可信 |
| 迁移 | ✅ **零 DDL、零生产库写入**（只改 `docs/` 与 `scripts/`；`src/` 只动了 `__init__.py` 的 `__version__`） |
| `__version__` | ✅ 已 bump 到 `0.128.8`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock`（`uv lock` 生成，**非手改**）/ `static/sw.js`） |
| 服务 | ⚠ **未重启**（运行中仍报 `0.128.7`）—— 本版**无任何业务代码变化** ⇒ 重启与否都不影响行为；要让 `/openapi.json` 也报 `0.128.8` 才需 `sudo systemctl restart gold-etf-analyzer.service` |
| 门禁 | ✅ `check_version_sync.py` **9 passed**（4 处版本号一致 / CHANGELOG 严格降序 / 当前版本有 release notes 且已登记 / version-status 基线未过期）· `check_docs_claims.py` 259 处声明全命中 · `check_links.py` 494 条链接全有效 · `check_readme_facts.py` 8 项事实一致 · `ruff check` + `ruff format --check` 全绿 |

#### 推送状态：✅ **已推送**（2026-12-10 · **SSH**，tag `v0.128.8`；并**补推**了 `v0.128.7`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `c10f366` | `c10f366` | ✅ |
| `refs/tags/v0.128.8` / `^{}` | `feb4140` / `c10f366` | 同 | ✅ |
| `refs/tags/v0.128.7` / `^{}` | `09d178c` / `3fb56cb` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **134** | **134** | ✅ 差 0 |

> 📌 推送走 **SSH**（remote = `git@github.com:surui1981/gold-etf-analyzer.git`，
> 密钥 `~/.ssh/id_ed25519_github`）⇒ **不需要任何 token**、不会过期、不进对话。
> 判据是**远端回读**（`git ls-remote`），**不是** `git push | tail` 的退出码（恒 0）。
>
> ⚠ **顺带补推了 `v0.128.7`**：该版 2026-12-06 就已发版（4 处版本号 + CHANGELOG 段 +
> 里程碑登记齐备），但当时**没打 tag** ⇒ 留下「有 CHANGELOG 段、无 tag」的缺口
> （§二 表里那 2 个缺口中的一）。本轮补打，指向该版的**发版 commit** `3fb56cb`
> （**不是** HEAD —— 其后还排着纯文档 commit），与既有 tag 的指向约定一致。

### 本轮：V0.128.7（2026-12-06 发版 · 移动端抽屉补齐子页）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户说「按照建议修改」⇒ 核查发现 `/crisis-fit` **早已在顶 nav「决策」子页**（V0.128.3 加的，命令面板也从 SCENES 派生自动收录）⇒ 真正剩下的缺口是**移动端抽屉** |
| 🐛 根因 | 抽屉 `build()` 是「**拷贝 `.links` 的所有 a**」⇒ 抽屉里只有 **8 个场景**，15 个子页（`/crisis-fit`、`/scoring`、`/review`、`/price-forecast` …）在手机端**发现不了**（只能靠每页底部的 subnav 标签条） |
| 改法 | 改成从 **`window.PM_Topnav.SCENES` 派生「场景 → 子页」分组**（8 场景 + 15 子页 = **23 个链接**）；抽屉标签走 `data-i18n`（与顶栏同一套写法）+ 建好后调 `i18n.apply()` ⇒ 切 en-US / zh-TW 时不再是中文兜底（实测 `📉Cycle fit` 正确翻译） |
| 🐛 连带 bug | 首版实测截图里 6 个子页**挤成两行压在一起** ⇒ 根因：组内 `<a>` 默认 **inline** ⇒ `.pm-drawer-group` 必须是 **flex 列**；同时去掉冗余的分组标签（场景链接就在上面），改用左侧竖线示意层级 ⇒ 重叠 **0** 处 |
| 门禁 | ✅ `_verify_mobile.mjs` 新增【9】**7 条**（汉堡按钮 / 8 场景 / **15 子页** / 按场景分组 / **子页不重叠** / 含 `/crisis-fit` / 含 `/scoring`）⇒ **42 passed / 0 failed**；反向验证两条都真正变红（① 改回只拷贝 8 场景 ⇒ 5 条红；② 去掉组内 flex 列 ⇒ 重叠 11 处） |
| 迁移 | ✅ 零 DDL、零生产库写入（只改 `static/nav-drawer.js` + 门禁 + 4 处版本号） |
| `__version__` | ✅ 已 bump 到 `0.128.7`（改了 `static/` ⇒ **必须** bump `sw.js`） |

### 上一轮：V0.128.6（2026-12-06 发版 · 文档整合）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户要求「整合 readme.md，建立一个计划 方便用户使用」⇒ 根 README **瘦身为用户门面** + 新建**按任务**的使用指南 + 新门禁防数字再腐化 |
| 实测问题 | ⚠ 根 README **落后 7 个版本**（写 V0.127.1 / 实际 V0.128.5）；派生数字**全错**（用例数 2285 vs **2316**、门禁 10 vs **16**、里程碑 13 vs **14**、子页 14 vs **15**、i18n key 1569/1570/1455 vs **1630/1516/1631**）；缺 7 个版本行、缺 `/crisis-fit` 页、缺 `crisis-cycle-fit.md`；且**没有任何「怎么用」的文档**（`getting-started.md` 只讲安装、`overview.md` 只列能力、应用内 `help.js` 只覆盖 8 页） |
| 根 README | ✅ 374 → ~150 行：**留** 定位 / 快速开始 / 三个入口 / 页面地图（8 场景 15 子页，按「我要做什么」分组）/ 文档导航 / 开发与测试 / 技术栈速览；**删**（真源在别处，**都留了指针**）：宏观 11 因子表 + 资金流 6 因子表（→ `composite-trend-index.md`）· 30+ 行版本历程（→ `CHANGELOG.md`，71 段）· 技术栈细节（→ `architecture.md`）· 20 条能力 bullet（→ `overview.md`） |
| 新文档 | ✅ `docs/user-guide.md`（**按任务**而非按功能）：第一次打开 / 每天看盘 / 打消息面分（3 槽位 1:2:3）/ 记一笔交易（双单位·多账本）/ 读懂指数（5 档等级 + pending vs 不可用）/ 看命中率（★ 基准对照）/ 调参数 / 两个形态页（⚠ 方向性相反）/ 设告警（4 类规则 × 4 渠道）/ 排查（3 步）+ 页面速查表 |
| 新门禁 | ✅ `scripts/check_readme_facts.py`（**CI 已接入**）：核对 README/docs 里被 `facts` 锚点包住的派生事实（当前版本 / 静态页数 / 场景·子页数 / 门禁数 / 里程碑份数 / pytest 用例数（CI 口径）/ 三语 i18n key 数）。⚠ 锚点**刻意独特**（`facts:begin` / `facts:end`）⇒ 正文提到门禁不误判；**锚点外的历史值一律不管** |
| 门禁自检 | ✅ 反向验证：版本号改回 V0.127.1 ⇒ 变红；用例数改回 2285 ⇒ 变红；还原后 8 项全绿 |
| `docs/README.md` | ✅ 同步：导航表 +2 行（形态拟合口径 / 使用指南）、目录结构、门禁表 +1 行、状态表 +2 行、写作约定第 0 条（面向用户的「怎么用」只写在 user-guide.md） |
| 迁移 | ✅ **零 DDL、零生产库写入**（只改 `docs/` + `scripts/` + `.github/workflows/` + 4 处版本号） |
| `__version__` | ✅ 已 bump 到 `0.128.6`（4 处同步） |

#### 推送状态：✅ **已推送**（2026-12-06 · **SSH**，tag `v0.128.6`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.128.6` 的 `^{}`） | `440764b` | `440764b` | ✅ |
| `refs/tags/v0.128.6` / `^{}` | `b0fb8ea` / `440764b` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **132** | **132** | ✅ 差 0 |

> 📌 推送走 **SSH**（remote = `git@github.com:surui1981/gold-etf-analyzer.git`，
> 密钥 `~/.ssh/id_ed25519_github`）⇒ **不需要任何 token**、不会过期、不进对话。
> 判据永远是**远端回读**（`git ls-remote`），不是 `git push | tail` 的退出码（恒 0）。
>
> ⚠ **发布登记**：本版是**纯文档 + 一道新门禁** ⇒ 未登记进 `docs/releases/index.md`
> 的「能力 × 版本」表（那张表只登记**能力首次落地**；文档导航的更新在 `docs/README.md`）。

### 上一轮：V0.128.5（2026-11-26 发版 · 资金流跟踪三项改进）

| 项 | 状态 |
|---|---|
| 起因 | ✅ 对综合指数做**实测评估**（生产真实数据）⇒ 发现三个结构性问题；用户拍板执行三项改进（**消息面不在其中，由用户自行细分**） |
| ① 贴边显式化 | ✅ 实测 6 个因子里 **3 个常年贴边**（ETF 0 分 / 融资余额 100 分 / M1-M2 0 分）⇒ 面的分数由它们决定，其余 46% 权重的 53–57 分不产生区分。⚠ 根因：线性评分**截断**到 0/100 ⇒ 「刚好贴边」与「远远在外」长得一样（实测融资余额实际在带的 **127.5%** 处）⇒ 新增 `position_pct`（**未截断**位置）+ `saturated` ⇒ 页面标「贴顶·极值 / 贴底·极值」+ 带内位置 |
| ② 月度滞后收紧 | ✅ `max_lag_days` 此前**只被上报、没参与判定** ⇒ **26 天前**的月度读数能拿满分贡献而无人看见，而这三个占 **46% 权重** ⇒ 收紧到 **45 天** + 页面显示「滞后 N 天」（超期用警示样式） |
| ③ 命中率基准对照 | ✅ 命中率**单看一个数没意义**：单边下跌里「恒看跌」拿 **74%**，指数 72% 看着不错但**不如闭眼猜** ⇒ 新增 `compute_hit_benchmark()`（恒看涨/恒看跌/恒看平，只依赖实际涨跌，与 `judge_hit` 同口径）⇒ scoring 页命中分析 tab 新增第 4 张卡 + 一行结论（**低于**基准时明确写出）。⚠ 实测当前区间：**50.0% vs 基准 67.7% ⇒ 低 17.7pp**（页面已标红） |
| 门禁 | ✅ `_verify_scoring_robust.mjs` 新增【E】**7 条** ⇒ **21/0**；新增单测 **16 条**（`_band_position` / `_lag_days` / 月度滞后上限 / 基准计算 / 权重回归）⇒ **16 passed** |
| 反向验证 | ✅ 三条全部**真正变红**：去掉贴边判定 ⇒ 1 条红；滞后徽标置空 ⇒ 1 条红；不渲染基准 ⇒ 2 条红（还原后 21/0 全绿） |
| ⚠️ 消息面 | ✅ **未改**（用户 2026-11-26 说明要自行细分修改） |
| `__version__` | ✅ 已 bump 到 `0.128.5`（4 处同步） |

#### 推送状态：✅ **已推送**（2026-11-26 · **SSH**，tag `v0.128.5`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.128.5` 的 `^{}`） | `5958765` | `5958765` | ✅ |
| `refs/tags/v0.128.5` / `^{}` | `7e45768` / `5958765` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **131** | **131** | ✅ 差 0 |

> 📌 推送走 **SSH**（remote = `git@github.com:surui1981/gold-etf-analyzer.git`，
> 密钥 `~/.ssh/id_ed25519_github`）⇒ **不需要任何 token**、不会过期、不进对话。
> 判据永远是**远端回读**（`git ls-remote`），不是 `git push | tail` 的退出码（恒 0）。

### 上一轮：V0.128.4（2026-11-24 发版 · 修「scoring 页金价数据不更新」）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户报「`/static/scoring.html` 页面的金价数据没有进行同步更新」⇒ 实测根因**不在页面**，在**数据链**：① `gold_price_daily` **没有任何调度器**刷新（只在跑回测/研判时按需回填）⇒ 停在 **2026-11-11**；② `scoring_daily_wide.gold_ny_close` 从日历取 ⇒ 一停就 NULL；③ 页面「NY金美元/盎司收盘」列 ⇒ 整列「—」（75 行里 **30 行 NULL**） |
| 新增调度器 | ✅ `price_calendar_loop`（每日 **08:40 BJT**）：增量取最近 30 个交易日 → **只认真实行情**（`mock` 一律拒写）→ 写库 → **自动重建受影响的宽表行**（补 `gold_ny_close`）。bootstrap 只在确实落后时抓；`PRICE_CALENDAR_AUTO_REFRESH=0` 可关 |
| ⚠️ 两个纪律 | ① **mock 一律拒写** —— 取数失败时 `TrendService` 会**静默降级为 mock** ⇒ 假价格进日历 ⇒ 宽表/回测/区间预测全都基于**编造的价格**给出看似正常的结论 ⇒ 宁可留空；② **只重建「已存在」的行** —— `rebuild()` 对没有 snapshot 的日期会**新建**一行（那是凭空造一天没打分的记录） |
| 数据已补齐 | ✅ 写库前**已备份生产库**（`gold_etf-2026-11-24.sql.gz`，2.3 MB / 25 表）⇒ `gold_price_daily` 的 `ny` **2588 → 2597 行**、最新到 **2026-11-24**；`scoring_daily_wide` 的 `gold_ny_close` **NULL 30 行 → 19 行**（剩下 19 个**全是周末** + 1 个源的真实缺口 11-21 ⇒ 那些「—」是**诚实的**） |
| 门禁 | ✅ `_verify_scoring_robust.mjs` 新增【D】**3 条**（有该列 / 最近几行有真实数值 / 数值量级合理）⇒ **14/0**；新增 `tests/test_services/test_scheduler_price_calendar.py` **12 条**（触发时间 / 环境变量开关 / ★mock 拒写 / ★只重建已存在的行） |
| ⚠️ 反向验证踩坑 | ✅ 两条断言**先写了错的**：① mock 场景返回**空列表**（被 `if not bars` 先挡）⇒ 改成返回**假价格**才是真危险；② 假会话工厂**抛异常**，而调度器 `except Exception` 会吞 ⇒ 断言分辨不出「尝试写」和「没写」⇒ 改成**记录调用**。修正后两条反向验证都真正变红 |
| `__version__` | ✅ 已 bump 到 `0.128.4`（4 处同步） |

#### 推送状态：✅ **已推送**（2026-11-24 · **SSH**，tag `v0.128.4`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.128.4` 的 `^{}`） | `3a49319` | `3a49319` | ✅ |
| `refs/tags/v0.128.4` / `^{}` | 见远端回读 | 同 | ✅ |

> ⚠ 该次推送把 **pytest 全量的 1 条失败**一起带上了（`test_ui_cluster_render` ——
> 门禁口径过期，非代码回归）⇒ 已在下一版（V0.128.5）连同门禁修复一并修正。

### 上一轮：V0.128.3（2026-11-20 发版 · 形态拟合唱加顶 nav 入口）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户提的两件事：① 「形态拟合」**此前只有首页磁贴一个入口** ⇒ 补齐；② 外推长度 **30 个月**（V0.128.2 已定并写进文档 ✔，无需再改） |
| 导航 | ✅ `/crisis-fit` 加入顶 nav「**决策**」场景的第 **6** 个子页（与「金价区间」并列；⚠ 两者**方向性相反**，各有各的口径说明） |
| 派生机制 | ✅ **命令面板自动收录**（清单从 `topnav.js` 导出的 `SCENES` **惰性派生**）⇒ 实测搜「形态」直达 `/crisis-fit`。⚠ **移动端抽屉不含子页**（它只拷贝顶栏 8 个场景链接）⇒ 子页入口靠各页顶栏下方的 **subnav** ⇒ 实测 `/crisis-fit` 页 subnav 有「📉形态拟合」且**高亮** |
| 门禁 | ✅ `_verify_nav_8.mjs` **+2 条**（决策 subnav 含「形态拟合」/ 指向 `/crisis-fit`）⇒ **33/0**；`_verify_cmd_palette.mjs` 条数断言同步 **+1**（19 → 20 / help.js 页 20 → 21）⇒ **40/0**。⚠ 「改了口径必须同轮同步断言」—— 加子页必然改命令条数 |
| `__version__` | ✅ 已 bump 到 `0.128.3`（改了 `static/topnav.js` + 3 个 i18n 字典 ⇒ 必须 bump `sw.js`） |

#### 推送状态：✅ **已推送**（2026-11-20 · **SSH**，tag `v0.128.3`）

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.128.3` 的 `^{}`） | `1a57195` | `1a57195` | ✅ |
| `refs/tags/v0.128.3` / `^{}` | 见远端回读 | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **129** | **129** | ✅ 差 0 |

> 📌 **推送方式已换成 SSH**（2026-11-20）：remote = `git@github.com:surui1981/gold-etf-analyzer.git`，
> 密钥 `~/.ssh/id_ed25519_github` ⇒ **`git push` 直接跑，不需要任何 token**
> （不进对话、不进 `~/.bash_history`、不落盘、不会过期）。
> ⚠ 顺带查明：**VS Code 的登录态命令行取不到**（它在 VS Code 自己的 secret storage 里；
> 内置 git 扩展的 askpass 依赖 `VSCODE_GIT_IPC_HANDLE`，那个句柄只在它派生 git 的那一瞬间存在）。
> ⇒ **不再需要向用户索要 PAT**。
>
> 📌 **判据永远是远端回读**（`git ls-remote`），不是 `git push | tail` 的退出码（恒 0）。

### 上一轮：V0.128.2（2026-11-19 发版 · 拟合集 = 显式指定的两轮）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户拍板「**我要 2000 年互联网和 2008 年房地产危机的黄金价格走势的拟合**，**2000 年以前的黄金价格变动更没有参考性**」⇒ 拟合集改成**显式指定**，不再自动挑 |
| 拟合集 | ✅ **2 轮**：① `1999-10` = 2000 互联网泡沫（**金价泡沫前夜的局部高点** 310.72 —— ⚠ 不是泡沫顶点 2000-03，因为金价在泡沫破裂时**没有破裂特征**：2000-03 → 2001-04 横盘 12 个月）；② `2008-03` = 2008 房地产危机（金价高点 968.43，雷曼前 6 个月）。⚠ 两轮都锚在**金价高点** ⇒ **同口径、形状可比**（都是先跌 13-15% 再涨） |
| 生成脚本 | ✅ `build_crisis_cycles.py` 加 `--fit-anchors` + **校验锚点必须是合法局部高点**（手滑写错月份直接报错）；产物加 `fit_anchors` / `fit_selection="explicit"` |
| 参照集分层 | ✅ 7 轮全部**不参与**等权平均：5 轮 2000 年前（**虚线** + 「**参考性最低**」—— 固定汇率体系下金价被行政管制）+ 2 轮现代市场未入选（实线 + 「对照用」） |
| ⚠️ 超出模板告警 | ✅ 拟合集只剩 2 轮 ⇒ 模板只覆盖到 **t=30**（1999-10 长 31 月；2008-03 只到 t=17）⇒ 当前终点在 **t=40** ⇒ **最后 10 个月是平台外推** ⇒ 接口新增 `endpoint_beyond_template` ⇒ 页面**常驻告警**「这个终点不是形态参照出来的，只是把模板最后的形状拉平再乘漂移」 |
| 门禁 | ✅ **+7 条**：浏览器 +4（拟合集显式 / 列出每轮锚点 / 超出模板告警 / 参照图 era 虚线）⇒ **50 passed / 0 failed**；API +3；服务 +1（2 轮可用但要报轮数）。⚠ 后端契约断言放在 **API 用例**里（浏览器门禁 mock 了接口 ⇒ 后端混进别的周期它看不见） |
| 反向验证 | ✅ ① 去掉「终点超出模板」告警 ⇒ 浏览器门禁 1 条变红；② 参照图不区分 era ⇒ 1 条变红；③ 后端让参照集混进拟合集 ⇒ **API 用例 2 条变红**（「t=0 支撑 9 轮，拟合集只有 2 轮」） |
| `__version__` | ✅ 已 bump 到 `0.128.2`（4 处同步） |

#### 推送状态：✅ **已推送**（2026-11-19 · classic PAT，tags `v0.128.1` + `v0.128.2`）

**结论先行：V0.128.1 与 V0.128.2 两批改动已全部推上远端**，以**远端回读**确认
（不是看 `git push` 的退出码 —— `git push | tail` 的退出码恒为 0 ⇒ 失败会被伪装成成功）。

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.128.2` 的 `^{}`） | `7da62dd` | `7da62dd` | ✅ |
| `refs/tags/v0.128.0` / `^{}` | `6fb1cfb` / `7c50855` | 同 | ✅ |
| `refs/tags/v0.128.1` / `^{}` | `5b759ae` / `ed365ca` | 同 | ✅ |
| `refs/tags/v0.128.2` / `^{}` | `676b7676` / `7da62dd` | 同 | ✅ |
| tag 数（去掉 `^{}` 行） | **128** | **128** | ✅ 差 0 |

> 📌 **推送方式**（**token 不进 argv、不落盘、不进 `remote.origin.url`**）：
> `export GH_TOKEN=…` + `git -c credential.helper='!gh auth git-credential' push origin main v0.128.1 v0.128.2`；
> 推完 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history` 并复核 5 处 token 痕迹。
> ⚠ **只有 classic `ghp_` 能推**（fine-grained 的 `permissions.admin` 是**用户的仓库角色**，
> 不是 token 自己的权限）—— 实测 fine-grained 会返回
> `Permission to surui1981/gold-etf-analyzer.git denied to surui1981.` / HTTP **403**。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— 推完必须回读 `refs/heads/main`
> （== 本地 HEAD）、每个 tag 的对象与 `^{}` 行、远端 tag 数（== 本地）。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 上表里的 `7da62dd` 是**发版那一刻**的读数（＝ tag `v0.128.2` 的 `^{}`，可以写死）；
> **当前**的远端 main 用 `git ls-remote origin refs/heads/main` 与 `git rev-parse HEAD` 对比。
>
> ⚠ **那枚 classic PAT 已经出现在会话记录里** ⇒ 用完**必须轮换**（本地 5 处复查均 **0 命中**，
> 但会话 `.jsonl` 里的副本清不掉 ⇒ 只能靠轮换）。

### 上一轮：V0.128.1（2026-11-19 发版 · 拟合窗口收窄 + 更早周期作参照）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 用户拍板「**只需要 2000 年到现在几次金价破裂的周期拟合，其他周期放到别的图表显示**」⇒ 模板（等权平均）**只取 2000-01 之后**的周期（**3 轮**：2006-05 / 2008-03 / 2011-09）；更早的 **6 轮**（1969-05 / 1974-12 / 1980-01 / 1983-02 / 1990-02 / 1999-10）移到**单独一张参照图**，只展示、不进拟合 |
| 产物结构 | ✅ `crisis_cycles.json` 拆成 `cycles`（拟合集）+ `reference_cycles`（参照集）+ `fit_window` / `reference_window`；生成脚本加 `--fit-start`（默认 2000-01） |
| 🔧 阈值调整 | ⚠ **「金价破裂」阈值 15% → 10%** —— 2000 年以后没有真正的熊市（2006 −13%、2008 −21%、2011 −31%），15% 会把现代周期只剩 **2 轮**（不够拟合）⇒ 10% 才能凑出 3 轮 |
| ⚠️ 后果显式化 | ✅ 3 轮里有 2 轮很快收复（11 / 18 个月）⇒ **t ≥ 18 之后只剩 1 轮支撑** ⇒ 长程外推几乎等于「那一轮怎么走」⇒ 接口新增 `support_at_horizon` ⇒ 页面在支撑 ≤1 时**常驻告警** |
| 前端 | ✅ 新增第三张图「更早的周期 · 只作参照，不参与拟合」（6 条归一路径 + 图注写明窗口与「不进等权平均」）；模板图注写明拟合窗口起点；结论卡加支撑告警 |
| 门禁 | ✅ `_verify_crisis_fit.mjs` **+4 条**（42 → **46 passed / 0 failed**）+ API 用例 **+2**（9 条）。⚠ 拟合集隔离那条断言放在 **API 用例**里 —— 浏览器门禁 mock 了接口 ⇒ 后端混进参照集它看不见（实测踩过：反向验证时门禁照样 46/0 全绿） |
| `__version__` | ✅ 已 bump 到 `0.128.1`（4 处同步） |

### 上一轮：V0.128.0（2026-11-18 发版 · 经济危机金价拟合曲线）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **经济危机金价拟合曲线**（历史形态参照 · **不是预测**）—— 用户提供核心算法（来源：PM-Evaluator / gold-window-app 的 `buildCycleFitAverage()`）并要求在本应用部署：历史危机周期按「距金价阶段高点月数」对齐、高点归一=100、逐月**等权平均**成模板 → 按当前周期位置缩放（拟合线**精确穿过当前点**）→ 外推未来 N 个月 |
| ⚠ 硬约束 | ✅ 用户给的算法原文自带免责声明「**历史形态参照 + 情景假设**，不是统计回归、不是预测」⇒ 当**硬约束**执行：页面不出现「预测 / 目标价 / 预计金价」，接口也不输出方向性字段（有断言钉住：`signal` / `direction` / `bullish` / `target_price` 等一律不许出现） |
| 与 V0.127.0 的张力 | ✅ **两个功能方向性相反** —— 扇形图刻意「不预测涨跌」（中心恒等于最新收盘价），形态拟合**有方向** ⇒ **不画在同一个面板**；独立成页 + 页首写清区别，避免被读成「区间预测 + 目标价」 |
| 后端 | ✅ `src/app/services/crisis_cycle_fit.py`（**零依赖纯 Python**，`src/` 禁 numpy/pandas）+ `schemas/forecast.py`（`CrisisFitOut`）+ `GET /api/v1/forecast/crisis-fit?target=ny&horizon=30&drift=0.003`；**零 DDL、零生产库写入**（只读 `gold_price_daily`） |
| 前端 | ✅ `static/crisis-fit.html` + `static/crisis-fit.js`：结论卡（终点 + **drift=0 对照** + **锚点敏感度** + **各轮终点区间** + provenance）+ 拟合图（拟合线 / 模板×缩放 / 各轮终点散点）+ 模板图（等权模板 + 每轮原始路径）+ 失效条件 + 方法口径；3 语字典各 +72 键 |
| 🏠 首页磁贴 | ✅ 用户拍板：首页「金价区间」磁贴**整体改成「形态拟合」**（标题 / 描述 / 3 个子项 / 实时行 / href 全换）。⚠ **扇形图没有消失** —— 独立页 `/price-forecast`、趋势页摘要卡、顶栏「决策 → 金价区间」、命令面板都还在；只是**首页不再有它的磁贴** |
| 路由 | ✅ `/crisis-fit` → 307 `/static/crisis-fit.html`（`main.py` + `check_routes.py` + `ROOT_ALIASES` **三处同步**） |
| 📏 诚实边界 | ✅ **常驻页面**（不是折叠里的脚注）：① 等权均值**受 2008 后 QE 大牛市影响偏乐观**；② `drift`（+0.3%/月）是**研究示意假设** ⇒ 永远并列 drift=0 的终点；③ **锚点敏感性**（锚点 ±1 月的终点区间，超过 10% 标 amber）；④ **模板 clamp 边界**（超过 `template_max_t` 是平台外推，没有历史信息）；⑤ **模板支撑轮数**（每个 t 由几轮周期平均而来） |
| 证据门 | ✅ **E1–E8**（每条都做过**反向验证**：撤销 ⇒ 必须变红）：E1 无前视 / E2 锚点可复算 / E3 当前周期不进模板 / E4 曲线穿过当前点 / E5 锚点敏感度 / E6 drift=0 对照 / E7 无产物⇒待数据且不画曲线 / E8 两功能不混 |
| 🐛 截图抓出的 2 个真 bug | ① **拟合线的 x 轴错位** —— 轴是「距锚点月数 t」，但拟合线被按「距当前点」索引 ⇒ 整条曲线**左移 t0 个月**（2026-11 的值画在 2026-01 上）⇒ 改成按 t 索引 + 轴长用 `t0+horizon`；② **终点散点全挤在左边** —— category 轴上给数字 x 会被 Chart.js 自己解释 ⇒ 改成给**标签字符串**。两条都补了门禁断言（x 轴起点 = t0；散点**像素**位置 = 最后一个类目）并做过反向验证（撤销 ⇒ 变红） |
| ⚠️ 断言自证踩坑 | 散点位置的断言**先**比的是原始 x 值 ⇒ 数字恰好等于索引 ⇒ 断言**自证通过**（假绿）⇒ 改成比 **Chart.js 解析后的像素**；参考点也踩了坑：`getPixelForTick(索引)` 在 category 轴上返回 **0**（左边缘）⇒ 必须用 `getPixelForValue(索引)`（实测 981 = 右边缘） |
| 门禁 | ✅ 新建 `scripts/_verify_crisis_fit.mjs`（**42 条**）+ 服务单测 **30 条** + API 单测 **7 条**（合计 **37 条新用例**） |
| 反向验证 | ✅ ① **后端去掉 drift=0 对照 ⇒ API 用例变红**；② **前端不渲染 drift=0 ⇒ 浏览器门禁 3 条变红**；③ **无产物时伪造曲线 + 重启服务 ⇒ 浏览器门禁 3 条变红 + API 用例 2 条变红**；④ 撤销后全绿 |
| ⚠️ 反向验证踩的坑 | ① **浏览器门禁 mock 了接口 ⇒ 后端改动它看不见** ⇒ 后端断言放在 API 用例里（那里直接 import 真代码）；② **浏览器门禁打的是活着的服务** ⇒ **改后端必须先重启**再跑门禁，否则验的是旧进程里的代码 ⇒ 撤销改动门禁照样全绿（实测踩过一轮，已写进门禁头注） |
| 数据 | ✅ **已用免费源解决并入库** —— **世界银行 Pink Sheet**（Commodity Price Data）月度 `Gold` 列（$/troy oz，London fix 月均），覆盖 **1960-01 → 2024-12**（含 1974/1980 ⇒ 东财 COMEX 日线只到 1990 取不到）；`scripts/build_crisis_cycles.py` 自动选周期（局部高点 + prominence≥10% + 同 episode 归并 + 回撤≥15% + 早于当前周期起点，**无人工挑选**）⇒ **8 轮**：1969-05 / **1974-12** / **1980-01** / 1983-02 / 1990-02 / 1999-10 / 2008-03 / **2011-09**；产物 `src/app/assets/forecast/crisis_cycles.json`（24 KB）**入库**；⚠ 口径差异（伦敦现货 vs 仓库 COMEX 期货）写进 `provenance` |
| 降级 | ✅ 历史周期产物缺失 ⇒ 接口 `available=false` + `reason` ⇒ 页面显示「待数据」并说明**为什么不画曲线**（画一条编出来的线比没有更糟）；校验器会剔除不合规周期（跳月 / 高点月非最高 / 与当前周期重叠）并告警，**绝不静默修补**。⚠ 门禁里这条**必须显式 mock 降级响应**（产物入库后「靠文件缺失测降级」会假红 —— 实测踩过） |
| `__version__` | ✅ 已 bump 到 `0.128.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 静态资源 | ⚠ **改了 `static/crisis-fit.html` + `static/crisis-fit.js` + `static/home.html` + 3 个 `static/i18n/*.js`** ⇒ 按 V0.100.1 规则**必须 bump `sw.js` VERSION**（已 bump 到 `v0.128.0`）；新页进 `SHELL_ASSETS`（**60** 条）+ activate 的 stale 清理名单 |
| 文档 | ✅ 新增 [docs/crisis-cycle-fit.md](crisis-cycle-fit.md)（**口径真源**：算法逐条 + 产物格式契约 + 失效条件 + 证据门）+ 新增**第 13 份里程碑 M13** + `docs/releases/index.md` 登记 + roadmap **D4** + `CHANGELOG.md` V0.128.0 段 |

#### 推送状态：✅ **已推送**（2026-11-18 · classic PAT，tag `v0.128.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪并**已推上远端**，以**远端回读**确认
（不是看 `git push` 的退出码 —— `git push | tail` 的退出码恒为 0 ⇒ 失败会被伪装成成功）。

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag 的 `^{}`） | `7c50855` | `7c50855` | ✅ |
| `refs/tags/v0.128.0` | `6fb1cfb` | tag 对象 `6fb1cfb` | ✅ |
| `refs/tags/v0.128.0^{}` | `7c50855` | `7c50855`（= 发版 commit） | ✅ |
| tag 数（去掉 `^{}` 行） | **126** | **126** | ✅ 差 0 |

> 📌 **推送方式**（**token 不进 argv、不落盘、不进 `remote.origin.url`**）：
> `export GH_TOKEN=…` + `git -c credential.helper='!gh auth git-credential' push origin main v0.128.0`；
> 推完 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history` 并复核 5 处 token 痕迹。
> ⚠ **只有 classic `ghp_` 能推**（fine-grained 的 `permissions.admin` 是**用户的仓库角色**，
> 不是 token 自己的权限）—— 本轮先用 gh keyring 里那枚 fine-grained PAT 试过，
> 实测 `git push` 返回 `Permission to surui1981/gold-etf-analyzer.git denied to surui1981.` / HTTP **403**。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— 推完必须回读 `refs/heads/main`
> （== 本地 HEAD）、tag 的对象与 `^{}` 行、远端 tag 数（== 本地）。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 上表里的 `7c50855` 是**发版那一刻**的读数（＝ tag `v0.128.0` 的 `^{}`，可以写死）；
> **当前**的远端 main 用 `git ls-remote origin refs/heads/main` 与 `git rev-parse HEAD` 对比。
>
> ⚠ **那枚 classic PAT 已经出现在会话记录里** ⇒ 用完**必须轮换**（本地 5 处复查均 **0 命中**，
> 但会话 `.jsonl` 里的副本清不掉 ⇒ 只能靠轮换）。

### 上一轮：V0.127.2（2026-11-16 发版 · a11y 数据表落点 hotfix）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **a11y 数据表兜底的落点修复** —— 用户报「金价区间页有个数据表，打开的时候浮在页面上方」⇒ 实测确认是图表的 **a11y 数据表兜底**（`<details><summary>数据表（辅助技术可读）</summary>`），展开后整张表**盖住**扇形图、形状图、校准表和所有说明文字 |
| 🐛 根因 | `chart-a11y.js::insertTableFallback()` 把 `<details>` 插在 `canvas` 后面 ⇒ 落进**图表容器内部**。而图表容器几乎都是**固定高度**的盒子（`.pf-chart-wrap{height:380px}` / `.chart-wrap{height:300px}` / 内联 `height:320px`），容器高度是给 canvas 留的 ⇒ 兜底表只能**溢出**：收起时 summary 压住下方第一行文字，展开时整张表浮在页面上方 |
| 🔧 改法 | **实测溢出容器 ⇒ 把兜底表挪到容器之后**（同一父级里）⇒ 回到正常文档流，展开时把下方内容**推下去**而不是盖住它。⚠ 挪动后 `<details>` 不再是 canvas 的兄弟节点 ⇒ 幂等判据从「`nextElementSibling` 是 fallback」换成 **id 标记**（`data-pm-a11y-for` / `data-pm-a11y-table`）+ 清掉同源旧表；⚠ Chart.js 初次 resize 可能异步 ⇒ **下一帧再核一次** |
| 同源另两处 | ✅ **一共命中 3 处**：`/scoring` 命中分析图（容器是内联 `height:320px`）+ **趋势页摘要卡的迷你扇形图**（`.pf-chart-wrap.pf-chart-sm`，`trend.html` 里 `height:220px`）⇒ 修在**共享组件** `chart-a11y.js` ⇒ 一处修好三处；三处都实测复现、都被修掉 |
| 门禁 | ✅ **共 6 条新断言**：`_verify_price_forecast.mjs` 新增【3.5】**2 条**（收起时**不溢出容器** + 展开后**不遮挡**任何说明/图表/表格）+【7】**1 条**（趋势页摘要卡的迷你图同样在固定高度容器里 ⇒ 同样复现）⇒ **59 → 62 passed / 0 failed**；`_verify_scoring_robust.mjs` 新增【C】**3 条**（同款判据 + 独立限流桶）⇒ **8 → 11 passed / 0 failed** |
| ⚠️ 判据踩坑 | 判据用**几何重叠**而不是「下一个兄弟」—— 反向验证时兜底表被塞回容器里，它在 DOM 上**没有**下一个兄弟（它是容器的最后一个子节点）⇒ 兄弟判据**假绿**（实测踩过一轮，改成重叠判据后才真正变红） |
| 反向验证 | ✅ **5 条断言做过反向验证**（把 `placeFallback()` 短路掉 ⇒ 恢复老行为）：price-forecast 门禁 **3 条变红**（59→62 中的 3 条；溢出量 `hostBottom 1029.9 → dBottom 1053.9`；遮挡命中 `pfFanNote` / `pfShapeChart` / 校准表 / `panel-title` 等 14 处；摘要卡那条同样变红）；scoring 门禁 **2 条变红**（溢出 `hostBottom 1300.4 → dBottom 1324.4`；遮挡命中 `hit-mini-grid` 等 4 处）⇒ 恢复后全绿 |
| `__version__` | ✅ 已 bump 到 `0.127.2`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 Alembic 迁移、零 DDL、零生产库写入**（只动 `static/chart-a11y.js` + 2 个门禁脚本 + 文档 + 版本号） |
| 静态资源 | ⚠ **改了 `static/chart-a11y.js`** ⇒ 按 V0.100.1 规则**必须 bump `sw.js` VERSION**（已 bump 到 `v0.127.2`）；`chart-a11y.js` 不在 `SHELL_ASSETS` 里（走 RUNTIME_CACHE 的 cache-first）⇒ VERSION 一变，旧缓存随 activate 清掉 ⇒ 无需改 SHELL_ASSETS（仍是 **57** 条） |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.127.2**` |
| 文档 | ✅ CHANGELOG 新增 V0.127.2 段 · M12 §十一 加 V0.127.2 行 + **教训 11**（「固定高度的容器会吃掉溢出内容」）+ 发版区间更新为 V0.127.0 – V0.127.2 |

#### 推送状态：📦 **随 V0.128.0 同批发布**（同一个 tag `v0.128.0`）

⚠ **没有独立的 `v0.127.2` tag** —— 本版的 a11y 落点修复是形态拟合新页的**前置**
（新页的兜底表同样会落进固定高度的图表容器），两批改动一并入库，
避免出现「有版本段、无 tag」的缺口。推送状态见下方 V0.128.0 的推送状态表。

> 📌 **推送方式**（**token 不进 argv、不落盘、不进 `remote.origin.url`**）：
> `export GH_TOKEN=…` + `git -c credential.helper='!gh auth git-credential' push origin main v0.127.2`；
> 推完 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history` 并复核 5 处 token 痕迹。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。推完必须回读 `refs/heads/main`（== 本地 HEAD）、tag 的对象与 `^{}` 行、远端 tag 数（== 本地）。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。

### 上一轮：V0.127.1（2026-11-12 发版 · 口径订正 hotfix）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **形状口径订正 hotfix** —— 起因是 V0.127.0 发版收尾核对文档与产物时，发现**同一件事的两份记录对不上**：里程碑 §3.2 的形状表与随包发布的 `assets/forecast/shape.json` 不一致，而且**该表自己内部就不自洽**（「类比 ÷ 正态」那一行乘不出上面两行）⇒ 查下去发现**页面文案也写错了** ⇒ 本版一并修掉，并把「写死的数字」换成「现算」 |
| 🐛 修掉的 5 处 | ① **页面短端倍数写死且写错** —— 原文案「比正态锥更宽约 1.2–1.4 倍」，产物实测 **1.32–1.43 倍** ⇒ 改为 `price-forecast.js::shortEndRatioRange()` **从产物现算**（`shape` ÷ `cone`，k=1..5）；句式同时从「更宽」改成「相对正态锥为 {range} 倍（>1 表示更宽）」⇒ 比值若 < 1（更窄），句子不会变成假话；② **里程碑 §3.2 形状表**按产物实测重写（类比 31.9/52.4/65.8/76.6/90.1/100% ｜ 锥 22.4/38.7/50.0/70.7/86.6/100% ｜ 比值 1.43/1.35/1.32/1.08/1.04/1.00），并补一节「形状**没有**宽度那么稳健」；③ **页面「已知失效条件」补第 4 条**；④ **页面第 4 条里的跨窗口倍数也是写死的**（「训练段 0.99 倍 / 近 600 段 1.27 倍」，实测是 **0.98 / 1.27**）⇒ 新增 `load_shape_stability()`（**带标的护栏**）+ `/forecast/calibration` 暴露 `shape_stability` ⇒ 页面**现算**（`shape_stability` ÷ `cone`），**写死的地方一个不落**；⑤ **文档的跨窗口表整列错位** —— §四 把 k=1/3/5 三个值**填在 k=1/2/3 的列头下面**（读者会读成「近 600 段 k=2 = 1.21」，实际 1.25）⇒ 三个窗口**全部按 k=1..5 逐格重填**；另一处标题写「k=1..3」而列的是 k=1/3/5 ⇒ 一并改 |
| ⚠️ 「跨窗口同向」是**假的** | 三窗口短端比值（k=1/3/5）：产物主窗口 277 段 **1.43/1.35/1.32** ｜ 近 600 段（577 天）**1.27/1.21/1.20** ｜ **训练段（1992 天）0.98/0.99/1.02** ⇒ 「短期更胖」是**近年行情的现象**，不是恒定结构。⚠ **但宽度与覆盖率结论不受影响** —— 形状在 k=20 归一为 1.0，宽度仍由 EWMA 定，形状只作相对宽度的微调（最多少 1.4 倍） |
| ✅ **pytest 基线回绿** | V0.127.0 记的是「2277 passed / 3 failed」，那 3 条是**过期断言**（V0.121.4 把 `cb_gold` 静态值 1019 → **885.1**（修「全球合计 + 各国行」重复计数）、V0.122.0 把 `cot_gold_net` 翻成**负相关**（拥挤度口径），两次改口径都没同步测试）⇒ ① 两条宏观用例改成**引用 `STATIC_REF` 常量 + 验「常量 = 四个季度之和」**；② 资金流那条改成**逐因子按 `positive` 标志核对方向** ⇒ 红基线消失，「新失败即真回归」这条信号重新可用。**本轮实测：全量 `2285 passed / 0 failed`（35 分钟）**；本轮新增用例的定向跑 **114 passed / 0 failed** |
| 反向验证 | ✅ **3 条新断言全部做过反向验证**：① 把 `cb_gold` 静态值改回 1019 ⇒ `test_macro_evaluate_cb_gold_falls_back_when_no_injection` **变红**；② 破坏 `macro_thresholds.py` 的符号分支（`if True:`）⇒ **3 条变红**；③ 把页面倍数改回写死的「1.2–1.4」⇒ 浏览器门禁 **2 条变红**（恢复后 50/0 全绿） |
| `__version__` | ✅ 已 bump 到 `0.127.1`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 Alembic 迁移、零 DDL、零生产库写入**（只动 `src/app/services/price_forecast.py` + `schemas/` + `endpoints/` + `static/` + `docs/` + `tests/` + 版本号） |
| 静态资源 | ⚠ **改了 `static/price-forecast.html` + `static/price-forecast.js` + 3 个 `static/i18n/*.js`** ⇒ 按 V0.100.1 规则**必须 bump `sw.js` VERSION**（已 bump 到 `v0.127.1`）；无新增文件 ⇒ `SHELL_ASSETS` 仍是 **57** 条 |
| 门禁 | ✅ `ruff check src tests scripts` **0** / `ruff format --check` **352 files already formatted** / `check_pwa_assets`（SW `v0.127.1` == 应用版本，57 条 SHELL_ASSETS）/ `check_i18n_keys`（**0 missing / 650 in-scope**）/ `check_version_sync` / `check_static_js` / `check_docs_claims` / `check_links` / `check_routes` |
| 浏览器门禁 | ✅ `_verify_price_forecast.mjs` **59 passed / 0 failed**（V0.127.0 的 48 条 → 50 条 → **59 条**：主窗口倍数现算 2 条 + **跨窗口倍数现算 6 条** + **三语本地化 3 条**）· `_verify_nav_8` **30/0** · `_verify_cmd_palette` **39/0** |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.127.1**` |
| 文档 | ✅ M12 §3.2 按产物重写 + 新增「形状没有宽度那么稳健」一节 + 教训 8/9/**10**（派生表要核列头）+ §十一 加 V0.127.1 行 · [docs/price-forecast.md](price-forecast.md) §一/§四（**三窗口表按 k=1..5 逐格重填**）/§六/§七 同步 · [docs/overview.md](overview.md) §2.3 · `CHANGELOG.md` 新增 V0.127.1 段（并订正 V0.127.0 段的「1.25–1.43」） |

#### 推送状态：✅ **已推送**（2026-11-12 · classic PAT）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，**已用一枚 classic PAT 推上远端**，
并**以远端回读确认**（不是看 `git push` 的退出码）。

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag `v0.127.1` 的 `^{}`） | `7ade81f` | `7ade81f` | ✅（tag 指向**发版** commit；其后又补了几条收尾 commit（实测数字回填 + 推送状态回填）⇒ 远端 main 与本地 HEAD 始终相等） |
| `refs/tags/v0.127.0` | `0a8e33c` | tag 对象 `0a8e33c` | ✅ |
| `refs/tags/v0.127.0^{}` | `5fb671b` | `5fb671b`（= V0.127.0 的发版 commit） | ✅ |
| `refs/tags/v0.127.1` | `da0eaf9` | tag 对象 `da0eaf9` | ✅ |
| `refs/tags/v0.127.1^{}` | `7ade81f` | `7ade81f`（= V0.127.1 的发版 commit） | ✅ |
| tag 数（去掉 `^{}` 行） | **125** | **125** | ✅ 差 0 |
| annotated / lightweight | — | **119 / 6**（= 125 ✅ 自洽） | ✅ |

> 📌 **推送方式**（**token 不进 argv、不落盘、不进 `remote.origin.url`**）：
> `export GH_TOKEN=…` + `git -c credential.helper='!gh auth git-credential' push origin main v0.127.0 v0.127.1`；
> 推完 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history` 并复核 5 处 token 痕迹。
> ⚠ **只有 classic `ghp_` 能推**（fine-grained 的 `permissions.admin` 是**用户的仓库角色**，
> 不是 token 自己的权限）—— 本轮先用 gh keyring 里那枚 fine-grained PAT 试过，
> 实测 `git push` 返回 `Permission to surui1981/gold-etf-analyzer.git denied to surui1981.` / HTTP **403**。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。推完必须回读 `refs/heads/main`（== 本地 HEAD）、
> 两个 tag 的对象与 `^{}` 行、远端 tag 数（== 本地）。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 上表里的 `7ade81f` 是**发版那一刻**的读数（＝ tag `v0.127.1` 的 `^{}`，可以写死）；
> **当前**的远端 main 用 `git ls-remote origin refs/heads/main` 与 `git rev-parse HEAD` 对比。
>
> ⚠ **那枚 classic PAT 已经出现在会话记录里** ⇒ 用完**必须轮换**（本地清不掉：
> `~/.bash_history` / `~/.gitconfig` / 仓库内 / memory 目录 / `auto-mode-classifier-error.txt`
> 五处复查均 **0 命中**，但会话 `.jsonl` 里的副本清不掉）。

### 上一轮：V0.127.0（2026-11-12 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **金价区间预测（未来 20 个交易日）+ 趋势导航线** —— 用户诉求：「现在，我们增加一个金价区间预测功能，主要通过得到的当前数据不断修正未来 20 个交易日金价大致在什么区间，例如在 4100 美元到 4200 美元这样。并形成趋势导航线」；中途追加：「当前主页方块导航栏有 7 个，20 日金价预测走势可以变成第八个」。本版交付：**独立页 `/price-forecast`** + **趋势页摘要卡** + **首页第 8 张内容类磁贴**（三处共用 `static/price-forecast.js`） |
| 用户拍板 | ✅ 四件事：① 区间中心**默认无漂移**（倾斜方案先测证据）；② 宽度**历史类比为主 + 波动率模型交叉校验**；③ 落点**趋势页摘要卡 + 独立新页**；④ 标的**先做 COMEX 纽约金**，接口按 `target` 参数化 |
| ⚠️ **用数据否决了偏好的一半** | ✅ 用户拍板「宽度以历史类比为主」⇒ 实测**不成立**：类比带 P10–P90 名义 80%，训练段 75.0% / **样本外只有 45.8%**；在训练段校准到 78.5% 后样本外掉到 **55.4%** ⇒ **校准不泛化**（regime 切换）。⇒ 最终算法 = **EWMA 定宽 × 类比定形**：宽度取 EWMA 日对数收益 σ（λ=0.94，训练段 76.7% / 样本外 **77.9%** ⇒ 跨窗口几乎不变），形状取类比法的逐日分位路径（实测短端比正态锥**胖 1.32–1.43 倍**；⚠ 「跨窗口同向」**不成立** —— 训练段 ≈1.0 ⇒ 详见 V0.127.1） |
| 实测覆盖率**写进 UI** | ✅ 四档 walk-forward 实测（训练段 / 样本外 / 近段）：50% → 52.1 / **48.4** / 47.5 ｜ **80%（默认）→ 76.8 / 79.2 / 77.5** ｜ 90% → 86.3 / **90.8** / 89.2 ｜ 98% → 95.6 / **98.8** / 100.0。⚠ **实测低于名义是常态** ⇒ 页面显示**实测**值（证据门 E4） |
| 期望管理 | ⚠ 用户举的「4100–4200」只有 **±1.3%** 宽 ⇒ 大约相当于 **13% 覆盖口径**；诚实的 **50% 档就已经是 3798–4194**，**80% 档是 3632–4385** ⇒ UI **默认给 80%**（并标出实测 79.2%），同时提供 50/80/90/98 切换 |
| 生产侧 | ✅ **金价日历深度回填**（前置）：`gold_price_daily` 的 `ny` **97 行 → 2588 行**（2016-11-14 起）⇒ **零 DDL**、幂等可重跑、`source="import"`、写入前已备份；口径产物**入库** `src/app/assets/forecast/{shape,calibration}.json`（`data/` 被 gitignore ⇒ 产物必须放 `src/app/assets/`） |
| 证据门 | ✅ **E1–E6 六条**（无前视 / 相似日不越界 / 宽度跨窗口稳定 / UI 显示实测覆盖率 / 中心无漂移 / 降级可见），**每条都做过反向验证**（撤销 ⇒ 必须变红） |
| 🐛 修掉的两个真缺陷 | ① **形状产物不按标的隔离** —— `load_shape()` 不看 `target` ⇒ 拿 `ny` 的形状画 `etf`/`gram` 的扇形 =「把别的标的的证据说成这个标的的证据」⇒ 加 `target` 护栏，不符即退回 √k 锥并明示；② **Canvas "already in use"** —— 切语言时 `mountConclusion()` 重跑、旧 Chart 实例没人销毁 ⇒ 扇形图 / 校准表 / 形状图**全部停止更新**（浏览器门禁抓到的）⇒ 改成从 canvas 反查实例再销毁（与「调用方记不记得实例」无关） |
| `__version__` | ✅ 已 bump 到 `0.127.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 Alembic 迁移、零 DDL**；生产 MySQL 仍只做只读校验 |
| 静态资源 | ⚠ **改了 `static/price-forecast.html` + `static/price-forecast.js`（新建）+ `static/home.html` + `static/trend.html` + `static/topnav.js` + 3 个 `static/i18n/*.js`** ⇒ 按 V0.100.1 规则**必须 bump `sw.js` VERSION**（已 bump 到 `v0.127.0`），并把 3 个新资源加进 `SHELL_ASSETS` + activate 的 stale 清理列表（⚠ `topnav.js` 虽在 SHELL_ASSETS，`caches.match()` 仍可能先命中 RUNTIME_CACHE 的旧副本 ⇒ 也要显式删） |
| 测试 | ✅ `pytest` **2277 passed / 3 failed** —— 3 条（`test_macro_service.py` × 2 + `test_money_flow_thresholds.py` × 1）**在 HEAD 上同样失败** ⇒ **预存失败，非本轮回归**（用 `git worktree add --detach` 对拍确认）；定向 `tests/test_services/test_price_forecast.py` + `tests/test_api/test_forecast_api.py` **164 passed / 0 failed** |
| 门禁 | ✅ `ruff check src tests scripts` **0** / `ruff format --check src tests` **0**（320 files already formatted）/ `check_pwa_assets`（SW `v0.127.0` == 应用版本，**57** 条 SHELL_ASSETS）/ `check_i18n_keys`（**0 missing / 645 in-scope**）/ `check_static_js`（23 页 + 40 脚本）/ `check_freshness_consistency` / `check_links`（**33** 份文档 / **465** 条内部链接 + 4 个锚点）/ `check_routes`（**21** 条路由）/ `check_deps`（`src/` 14 个三方 import）/ `check_docs_claims`（**211** 处引用）/ `check_version_sync`（**9 passed / 0 failed**） |
| 浏览器门禁 | ✅ **新建** `scripts/_verify_price_forecast.mjs`（**48 条断言** / 10 组：独立页 / 实测覆盖率 / 扇形图 / 覆盖率切换 / 形状对照 / 校准表 / 趋势页摘要卡 / 首页磁贴 / 三语 / 无 4xx-5xx）⇒ **48 passed / 0 failed**；`_verify_nav_8` **30/0**（首页 8 → **9** 张卡）· `_verify_cmd_palette` **39/0**（**19** 页）· `check_cluster_render`（8 场景 + 14 子页 = **22** 个导航目标） |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.127.0**`；线上实测 `GET /api/v1/forecast/price?target=ny&horizon=20&coverage=0.8` → `base_date 2026-11-11 / base_close 3991.0 / σ 1.6433%（年化 26.09%）/ 80% 区间 **3632.27 – 4385.16** / method ewma_shape / **drift_mode none** / shape_source analog` |
| 文档 | ✅ 新增**第 13 份里程碑文档 M12 · 金价区间预测与趋势导航线（V0.127）** + 新增**口径真源** [docs/price-forecast.md](price-forecast.md) + [docs/roadmap.md](roadmap.md) 新增 **D3**（方向倾斜的前置：回填消息面历史 + point-in-time 重放每日综合指数） |
| ❌ **本版不做** | **方向倾斜（Phase B）** —— 区间中心**恒等于最新收盘价**（`drift_mode="none"`）。前置实测不满足：`daily_snapshots` 只有 **67 行**、消息面 `news_scores` 只有 **37 行** ⇒ h=20 非重叠采样后只剩 **3 个样本** ⇒ **不可测** ⇒ 不做（详见 M12 §七） |

#### 推送状态：⏳ **待推送**（本会话无 classic PAT）

> 📌 **本节的推送状态已被上面 V0.127.1 一节接管** —— `v0.127.0` 与 `v0.127.1`
> 两个 tag **一起推**（本节下表是 V0.127.0 收尾那一刻的快照）。
> **当前**的远端/本地对照见上面 V0.127.1 一节的推送状态表。

**结论先行：代码、门禁、文档、提交、tag 全部就绪；**推送这一步还差一枚 classic PAT**。

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `75db870`（= 上一轮 V0.126.0 的发版 commit） | `55a644b`（本地 HEAD，**快照** —— 下一条 commit 一落地就变） | ⏳ 本轮 4 条 commit 未推 |
| `refs/tags/v0.127.0` | （未推） | tag 对象 `0a8e33c` | ⏳ |
| `refs/tags/v0.127.0^{}` | （未推） | `5fb671b`（= 发版 commit） | ⏳ |
| tag 数（去掉 `^{}` 行） | **123** | **124** | ⏳ 差 1（本轮新 tag 未推） |
| annotated / lightweight | — | **118 / 6**（= 124 ✅ 自洽） | ⏳ |

> 📌 **main 与 tag 的 `^{}` 本来就不该相等** —— tag 打在**发版 commit**（`5fb671b`）上，
> 其后还有 3 条**收尾 commit**（推送状态回填 / api-reference 补 3 个入口 / README·docs 数字回填）
> ⇒ 推完后远端 main == 本地 HEAD，**但** 远端 tag 的 `^{}` 仍停在 `5fb671b`（这才是对的：
> tag 标记的是**那一版的代码**，不是后来的文档修订）。

> 📌 **tag 数 124 = 123 个版本号 tag + 1 个 `v0.97.2-hotfix`**（后者不是版本号形态的 tag，
> 但确实是真实存在的发布锚点，**而且它也是 annotated**）。
>
> 📌 **缺口计数复核**（§二「已知且故意保留的缺口」那三行，本轮按同一口径重算）：
> 有 tag 但 CHANGELOG 无段 = **63**；有 CHANGELOG 段但无 tag = **2**（V0.101.0 / V0.102.0，
> 这两个是**从未 bump 过版本号**的功能批次标签）；有 `__version__` bump 但 CHANGELOG 无段 = **32**
> ⇒ 与上一版**逐项相同**（本版三样都齐全 ⇒ 不改变任何一项缺口）。

> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。推完必须回读 `refs/heads/main`（== 本地 HEAD）、
> tag 对象与 `^{}` 行（都相等）、远端 tag 数（== 本地）。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.127.0` 是 **tag 对象**的 SHA，
> `refs/tags/v0.127.0^{}` 才是它指向的 **commit** SHA。统计数量必须把 `^{}` 行去掉再数。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 只有 tag 的 `^{}` 行（指向发版 commit）可以写死。
>
> 📌 推送方式（**token 不进 argv、不落盘、不进 `remote.origin.url`**）：
> `export GH_TOKEN=…` + `git -c credential.helper='!gh auth git-credential' push origin main v0.127.0`；
> 推完 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history` 并复核 5 处 token 痕迹。
> ⚠️ gh keyring 里那枚 **fine-grained PAT 没有写权限**（`permissions.admin` 是**用户的仓库角色**，
> 不是 token 自己的权限）⇒ 只有 classic `ghp_` 能推。

### 上一轮：V0.126.0（2026-11-11 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **生产库从 SQLite 正式切到 MySQL 8.0.46** —— 用户诉求：「当前主机已经安装了 MYSQL，我们准备数据迁移到 MYSQL 数据库」。本版交付：结构 + 历史数据**全迁**（**25 张表 / 88 284 行**，逐表「行数 + SHA-256 内容校验和」一致），停机窗口实测 **30 秒**（预算 5–30 分钟）。同时把**方言差异收进一层抽象**（`repositories/upsert.py` + `repositories/sql_expr.py`），并让**备份链路双方言统一** |
| 用户拍板 | ✅ 三件事：① **目标形态 = 生产库正式切到 MySQL**（不是「留个影子库」）；② **历史数据 = 结构 + 全迁**；③ **停机窗口 = 可停 5–30 分钟**（实测只用掉 **30 秒**） |
| 目标 schema 照谁建 | ✅ 照**生产 SQLite 的 `sqlite_master`**，**不是** ORM —— 实测 ORM 与生产库有 **42 处差异**（ORM 里 `news_source` 是 `String(32)`、生产库里还是 `TEXT`）⇒ 用 ORM `create_all` 生成目标结构 = 顺手改掉 42 处没人审过的东西。只有 **3 处**例外（`COLUMN_TYPE_OVERRIDES`：`news_source`/`site_name` 改 VARCHAR 因为 MySQL 的 UNIQUE/INDEX 不能建在 TEXT 上；`country_iso` 放宽到 `VARCHAR(16)` 因为库里装着 8 字符的伪 ISO `WGC_AGGR`） |
| MySQL 上不跑 Alembic | ✅ 那些迁移是「从零建库」脚本，在已有表的库上会中途失败、留下**半迁移 schema** 且版本号已推进 ⇒ 两道防线：`migrations/env.py` 对 MySQL **硬性拒绝** + `main.py::_migrate_db` 的 MySQL 分支只做**只读校验**（表齐不齐、`alembic_version` 对不对），对不上就**启动失败并说清楚**。MySQL 的 `alembic_version` 由迁移脚本**从 SQLite 一起搬过去**（`t2u3v4w5x6y`） |
| 9 个方言坑 | ✅ ① **会话时区**（MySQL 的 `CURRENT_TIMESTAMP` 用会话时区 ⇒ 连接层钉 `SET time_zone='+00:00'`；⚠ **不能**改 server 级 `default-time-zone` —— 这台机器上还跑着别的库）；② **`rowcount` 语义**（MySQL 报「改动行数」⇒ 开 `CLIENT_FOUND_ROWS`；⚠ SQLAlchemy 的 asyncmy 实现了 `_found_rows_client_flag()` 但**基类从不调用它** ⇒ 必须自己设）；③ **行别名 `new.<col>` 只暴露 INSERT 列清单里出现过的列**（⇒ 少一列就是 error 1054）；④ **`VALUES(col)` vs `AS new`**（SQLAlchemy 按 `server_version_info` 自己换形态，**离线 `dialect()` 不设这个开关** ⇒ 离线测试必须手工 `_initialize_mysql()`）；⑤ **`strftime` 在 MySQL 8.0 上不存在**（⇒ `date_format`；且同一份表达式必须逐字同时进 `select()` 与 `group_by()`）；⑥ **`sqlite_insert` 在 MySQL 上是硬语法错**；⑦ **UNIQUE/INDEX 不能建在 TEXT 上**（1170）；⑧ **VARCHAR 长度真的会被校验**（1406）；⑨ **TEXT 列不能有字面量默认值**（1101 ⇒ 改 `DEFAULT ('')`） |
| 🐛 顺带修掉的真缺陷 | ① **模型注册漏了 3 张表** —— `models/__init__.py` 缺 `news_feed` / `daily_money_flow_factor` / `user_news_favorite` ⇒ `Base.metadata` 只有 20 张表 ⇒ 启动期 schema 校验会**误报「MySQL 缺表」**；② **整条新闻流在 MySQL 上写不进去** —— payload 不带 `fetched_at`（靠列默认值补）而 `update_columns` 里有它 ⇒ MySQL 报 `Unknown column 'new.fetched_at'`（**只在跑那行 SQL 时才炸**，启动不炸）；③ **`cb_gold` 因子写不进去** —— `country_iso VARCHAR(3)` 装 8 字符的 `WGC_AGGR` ⇒ 严格模式报 1406；④ **两条备份工具各写各的目录**（`data/backup/` vs `data/backups/`）⇒ 同一个库两份互不相干的备份 ⇒ 目录名统一为 `backups`；⑤ **COMEX 库存卡的「1 年」变化率恒为「—」**（**与 MySQL 无关**，是被新数据触发的时间炸弹）—— 回看窗口卡在 `latest - 365d`，而源是**交易日频**（周末缺行）⇒ 恰好等于那天的观测常常不存在 ⇒ 基线被挡在窗口之外 ⇒ 1y 恒为 `None`。2026-11-09 新观测写入后窗口前移 3 天 ⇒ 窗口内最早一条（2025-11-10）比基线目标（2025-11-09）晚一天 ⇒ 1y 显示「—」。⚠ **反向验证**：同一段计算在**迁移前的 SQLite 备份数据**上跑出**同样的 None** ⇒ 与 MySQL 无关。修法：回看窗口多取 **10 天余量** ⇒ 实测 1y 变成 `base=2025-11-07 / -39.05%`。⚠ 老单测用**每天一行**的序列（没有缺口）⇒ 这条边界永远测不到 ⇒ 补了 1 条**带缺口**的回归测试（撤销修复 ⇒ **实测变红**） |
| 备份链路 | ✅ 统一成一条口径：`scripts/daily_backup.sh`（systemd timer，每日 03:00）+ `watchdog.py` 都读 `.env.prod` 的 `DATABASE_URL` 前缀自动分流 —— SQLite ⇒ `.backup()` + `integrity_check`；MySQL ⇒ `mysqldump --single-transaction`（**不停写**的一致性快照）。⚠ 凭据走 **0600 临时 defaults 文件** ⇒ 密码不进 argv、不进环境变量、不进日志 |
| 三库分工 | ✅ **生产 = MySQL**（`.env.prod`，迁移工具维护，**零 Alembic**）/ **开发测试 = SQLite**（`.env`，Alembic 迁移照旧）/ **一次性凭据 = `.env.mysql`**（0600，已在 `.gitignore` 里） |
| 切换后复核 | ✅ 当日再跑一次 `--verify`：**21 张表逐表 SHA-256 仍与切换瞬间的 SQLite 快照一致**；**4 张表不同** —— 全部因**线上调度器在 MySQL 上持续写入**（`gold_inventory_daily` +1 · `news_feed_items` +21 · `telemetry_events` +220 · `news_feed_daily` 行数不变但内容被重算）⇒ **迁移保真**与**应用真的在 MySQL 上写**同时得到验证 |
| 时区实测 | ✅ 切换后新写入的行 `fetched_at = 2026-11-11 07:12:54` = **UTC**（日志本地时间 15:12:54 = UTC+8）⇒ **没偏 8 小时**；`news_feed_items` 3 584 → **3 600**（+16 新行，与调度器 `upserted=16` 一致）⇒ **upsert 在 MySQL 上真的成功** |
| `__version__` | ✅ 已 bump 到 `0.126.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 Alembic 迁移**（MySQL 分支压根不跑）；SQLite 侧的结构照旧由 Alembic 迁移管 |
| 静态资源 | ✅ **未改 `static/*.html|js|css`**（只 bump 了 `sw.js` 的 `VERSION` 常量）⇒ 无 SW 缓存击穿风险 |
| 测试 | ✅ `tests/test_repositories/` **334 passed**（其中 `test_upsert_dialect.py` **5 passed** —— **纯离线**，只断言编译出来的 SQL、不连库 ⇒ CI（只有 SQLite）也能跑）；`tests/test_services/test_gold_inventory.py` **15 passed**（含 1 条新回归测试）⇒ 合计 **349 passed** |
| 门禁 | ✅ `ruff check src tests scripts` **0** / `ruff format --check src tests` **0** / `check_pwa_assets`（SW `v0.126.0` == 应用版本，54 条 SHELL_ASSETS）/ `check_deps`（`src/` 14 个三方 import 全在 dependencies）/ `check_i18n_keys`（**0 missing / 582 in-scope**）/ `check_static_js`（22 页 + 39 脚本）/ `check_freshness_consistency` / `check_links`（**31** 份文档 / **446** 条内部链接 + 4 个锚点）/ `check_routes`（**20 条路由**全部返回期望 status）/ `check_version_sync`（4 处版本号 + CHANGELOG 降序 + 里程碑登记 + 基线） |
| 浏览器门禁 | ✅ DB 换了后端 ⇒ 重跑 DB 相关页面：`_verify_nav_8` **27/0** · `_verify_home_report` **49/0** · `_verify_home_verdict` **55/0** · `_verify_home_metals` **39/0**（连跑 4 次）· `_verify_scoring_robust` **8/0** · `_verify_report_archive` **43/0** · `_verify_central_bank_aggregate` **18/0** · `_verify_top20` / `_verify_date_nav` 无失败项 |
| 反向验证 | ✅ 撤销 `_mysql_update_expressions`（改回 `{col: stmt.inserted[col]}`）⇒ 编译结果里重新出现 `new.fetched_at` ⇒ **测试变红**（实测过 ⇒ 再改回）；另加一条 `test_mysql_dialect_uses_row_alias_form` 专门钉住「生产用的行别名形态」，防止其余断言因 SQLAlchemy 换形而**假绿** |
| 回滚 | ✅ 备份文件 `data/backups/gold_etf-cutover-20261111-151153.db` **原样保留** + 回滚脚本 `scripts/rollback_to_sqlite.sh`（**已入版本库** —— `/tmp` 会被重启清掉，回滚路径不能只活在临时目录里）（停服务 → `.env.prod` 切回 SQLite → 用备份覆盖 `data/gold_etf.db` → 起服务）。⚠ 回滚**不 bump 版本**（代码层两个方言都支持，回滚只是改一行配置） |
| 备份链路 | ✅ **切库当天就抓到两个真缺陷并修掉**（详见 M11 §5.2.1）：① **开机补跑时 mysqld 还没起来**（timer 带 `Persistent=true` ⇒ 跨过 03:00 就在开机那一刻补跑；2026-11-12 04:24 实测 `Can't connect to MySQL server … (111)` ⇒ **当天备份没生成**）⇒ 脚本加 `wait_for_mysql()`（30 × 2s）+ unit 加 `After=/Wants=mysql.service`；② **失败时留下 20 字节的假备份**（`> "$out"` 先建文件）⇒ 改成**原子写**（`.tmp-*` → `gzip -t` + `CREATE TABLE` 计数校验 → 才 `mv` 就位），失败**一个文件都不留**。<br>✅ 另做**可恢复性验证**：把 dump 灌进临时库 `gold_etf_restore_check` ⇒ **25/25 张表行数逐张相等**（差异 0）⇒ 备份不只是存在，是**能还原**；`watchdog.py` 的 MySQL 分支也单独跑通（25 张表）<br>✅ **修完之后，生产自己把这条链路跑通了一次**（2026-11-12 开机补跑：timer 04:23:55 触发 ⇒ unit 等到 mysqld 就绪 ⇒ **04:46:02 起跑** ⇒ `status=0` ⇒ 产出 **1 894 945 bytes / 25 张表**的真备份，20 字节的假文件不再出现）。复验脚本已**入版本库**：`scripts/verify_backup_restore.sh`（`sudo -S bash scripts/verify_backup_restore.sh`）⇒ 复验 **25/25 张表在「dump 时刻」口径上逐张相等**。⚠ 复验时又踩了一次**时区坑**：`created_at` 存的是 **UTC** 而 dump 的 mtime 是**本机 CST** ⇒ 拿 mtime 当截点会差 8 小时 ⇒ **误报 4 张表对不上** ⇒ 统一 `date -u` |
| 文档 | ✅ 新增**第 12 份里程碑文档 M11 · 生产库切到 MySQL（V0.126）**（`docs/releases/milestones/m11-mysql-production-migration-v0.126.md`，含 9 个方言坑的逐条剖析）+ 登记进 [docs/releases/index.md](releases/index.md)；[docs/roadmap.md](roadmap.md) 记录本次迁移 |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.126.0**`；启动日志 `MySQL schema 校验通过：25 张表，alembic_version=t2u3v4w5x6y（迁移工具已写入）` |

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.126.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻** = tag 的 `^{}`） | `25dbfc7` | `25dbfc7` | ✅ |
| `refs/tags/v0.126.0` | tag 对象 `6190f76` | `6190f76` | ✅ |
| `refs/tags/v0.126.0^{}` | `25dbfc7` | `25dbfc7` | ✅（tag 指向**发版** commit；其后又补了几条收尾 commit（推送状态文档 + 备份复验脚本）⇒ 远端 main 与本地 HEAD 始终相等） |
| tag 数（去掉 `^{}` 行） | **123** | **123** | ✅（上一轮 **122** ⇒ 本轮 +1） |

> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。本轮 `git push origin main v0.126.0` 的**真实退出码为 0**
> （不接管道，直接取 `$?`），且回读 `refs/heads/main` 与本地 HEAD 相等、
> tag 对象与 `^{}` 行都相等、远端 tag 数与本地相等。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.126.0` 是 **tag 对象**的 SHA，
> `refs/tags/v0.126.0^{}` 才是它指向的 **commit** SHA。统计数量必须把 `^{}` 行去掉再数。
>
> ⚠️ **main 的当前 SHA 不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 上表里的 `25dbfc7` 是**发版那一刻**的读数（＝ tag 的 `^{}`，可以写死）；
> **当前**的远端 main 用 `git ls-remote origin refs/heads/main` 与 `git rev-parse HEAD` 对比。

| 项 | 状态 |
|---|---|
| 凭据 | ✅ **classic PAT**（`ghp_` 前缀）—— 只走 `GH_TOKEN` **环境变量** + `gh auth git-credential`（**不进 argv、不进 `remote.origin.url`、不落盘**）。⚠ 推之前先用**不写文件**的探针验了权限：`PUT /repos/…/contents/_probe_write_test.txt`（body 故意非法）⇒ 实得 **422 `content is not valid Base64`**（而不是 403）⇒ 说明**有** Contents:write ⇒ 探针**没有建文件** |
| 通道 | ✅ DoH 拿 IP（`20.205.243.166`）+ `http.curloptResolve` 绕开系统 DNS（系统 DNS 解析不了 `github.com`）；后台重试脚本 `/tmp/push_v126.sh`（状态变化才记一行 + 每 10 分钟心跳）全程盯着 |
| ⚠️ 之前被什么骗了 | ⚠️ gh keyring 里那枚 **fine-grained PAT** 回读 `/repos/…` 时给 `permissions.admin=true` ⇒ 看着像有写权限，**其实没有** —— 那个字段是**用户的仓库角色**，不是 token 自己的权限；用写探针才测出真相（403） |
| token 卫生 | ✅ 推完：`shred -u` 掉临时 token 文件 + `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history`；5 处严格形态（`ghp_[A-Za-z0-9]{20,}`）复核全 0：`~/.bash_history` / `~/.gitconfig` / 仓库（含未跟踪）/ `/tmp` / memory 目录 |
| ⚠️ **必须轮换** | ⚠️ **这枚 PAT 已经出现在会话记录里**（用户直接贴的）⇒ **视为已泄漏，必须轮换**。⚠️ 会话的 `.jsonl` **清不掉**（那是唯一残留副本）⇒ 只能靠轮换 |

### 上一轮：V0.125.0（2026-11-10 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **首页「今日市场研究报告」入口** —— 用户诉求：「在首页提供一个今日市场研究报告的连接，**只显示最新的那份上传报告**」。本版交付：新端点 `GET /api/v1/reports/latest`（**只返回最新上传的那一份**，不是列表）+ 首页新增 `.home-report` 条带（标题 / 日期 chip / 分类·大小·上传于 / 摘要 / 「查看报告 →」/「全部报告 →」）+ 3 语 i18n（`home.report_*` **7 键**） |
| 口径决策 | ✅ **「最新」= 最新上传**（`created_at` 倒序 + `id` 兜底），**不是**报告自身日期最新 —— 补录旧报告是常态，按 `report_date` 排会把刚拿到的那份挤下去。排序口径**只在仓储层写一份**，列表与 latest 共用 ⇒ 首页那份**永远**是存档列表第一行（有一条测试钉住这个不变式） |
| 空库契约 | ✅ `200 {"item": null}`（**不是 404**）—— 首页要能区分「还没上传过」（正常）与「接口挂了」（降级）；前端用 `hasOwnProperty(payload,'item')` 判定，**绝不把故障说成空库** |
| 安全关键点 | ✅ 报告本体走 `/api/v1/reports/{id}/content`（响应带 **CSP sandbox** ⇒ opaque origin）⇒ 只能 `<a target="_blank" rel="noopener noreferrer">` **新标签页**打开，**不能 iframe、不能 fetch 完塞 innerHTML** |
| 🐛 顺带修掉的真缺陷 | ① **i18n 门禁的扫描盲区** —— `scripts/check_i18n_keys.py` 此前只扫 `i18n: "k"` / `I18n.t('k')` / `tr('k')` / `T('k')` **4 种**形式，**漏掉小写 `t('k')`** —— 而 home.js / ask.js / auth.js / favorites.js / report-archive.js **5 个文件**都定义了小写包装器 `t(key, fallback)` ⇒ 这 5 个文件的 key **完全不在门禁视野内**（漏 zh-TW/en-US 不报错，运行时悄悄显示中文）。补上后实测：in-scope **501 → 582（+81）**，其中**唯一真缺失**是 `ai.streaming`（ask.js:829，三语都缺 ⇒ en-US/zh-TW 一直在显示中文兜底串）—— **已补齐 3 语**；② **`created_at` 是 UTC 而前端当本地时间解析** —— SQLite 的 `CURRENT_TIMESTAMP` 是 UTC（实测与 `date -u` 逐秒相同），SQLAlchemy 读回是 naive datetime ⇒ Pydantic 输出 `"2026-11-08T22:15:34"`（**不带 Z**）⇒ `new Date(...)` 按本地时间解析 ⇒ **显示值比真实时刻早 8 小时** ⇒ 首页改用显式的 UTC 解析器（实测：报告 id=20 真实上传时刻 = BJT 11-09 06:15，不补 `'Z'` 会显示成 11-08 22:15） |
| 已知遗留（未做） | ⚠ `static/report-archive.js::fmtBjt` **仍是本地时间解析** ⇒ 存档页「上传于」**比真实时刻早 8 小时**（改它要连带重验 `_verify_report_archive.mjs` 的既有断言 ⇒ 单独立一轮） |
| 🔧 顺带修好的**既有坏门禁** | ✅ `scripts/_verify_nav_8.mjs` **间歇性挂死** —— 根因（**抓 CDP 原始事件实测**）：`/static/*.html` 响应头无 `Cache-Control` ⇒ Chrome 启发式缓存 ⇒ **主文档命中磁盘缓存时 Chrome 不发 `Page.lifecycleEvent`** ⇒ puppeteer 的 `waitUntil`（`domcontentloaded`/`load`/`networkidle0`/`networkidle2` **全都**）永不 settle ⇒ `page.goto` 无限期挂死（挂起时页面其实早已加载完）。⚠ **与本版改动无关**（换回 HEAD 静态文件 + 重启服务后照样挂）；⚠ 初版把根因写成「SW 拦截」是**错的** —— LAN 入口非安全上下文 ⇒ `navigator.serviceWorker` 为 `undefined` ⇒ SW 根本不参与。⇒ 修法：`setCacheEnabled(false)`（**本项目既有惯例**，`_verify_money_flow.mjs` 等 5 个门禁早有）+ `domcontentloaded` + 每断言点 `waitForSelector` ⇒ **连跑 4 次 27 passed / 0 failed** |
| 🔧 附带修好的**第二个**不稳定源 | ✅ **限流假红** —— 服务端按 IP 做 60s 滑动窗口限速（`RATE_LIMIT_PER_MIN=600`），而**首页一次加载打 ~20 个 `/api/v1/favorites/exists/{external_id}`** ⇒ 5 个首页门禁连着跑就把真实 IP 的额度耗光 ⇒ **429** ⇒ 跟被测功能无关的断言（i18n 文案 / chip）跟着挂（实测 4 次连跑里挂了 3 次）。⇒ 本轮 5 个门禁各配一个**独立限流桶**（`X-Forwarded-For` 假 IP；服务端**只对限流**信任它，认证默认不看：`trust_proxy_headers=False`）。⚠ **首页那 20 个请求本身是真问题**（用户刷新几次就可能撞 429）⇒ 批量 favorites 查询端点属应用层改动，**另立一轮** |
| `__version__` | ✅ 已 bump 到 `0.125.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移、零生产库写入** |
| 静态资源 | ⚠ **改了 `static/home.html` + `static/home.js` + 3 个 `static/i18n/*.js`** ⇒ 按 V0.100.1 规则**必须 bump `sw.js` VERSION**（本轮已 bump 到 `v0.125.0`）；⚠ 新条带刻意**不进** `.home-scenes` 网格 —— 那 8 张是 260px 纯链接磁贴，且 **4 个门禁脚本硬编码「场景卡 = 8 张」** ⇒ 独立 `<section>` 零断言改动 |
| 测试 | ✅ `tests/test_api/test_reports.py` **43 passed**（**6 条新增**：路由顺序不被 `/{report_id}` 吞掉 / 空库返回 `item=null` / 返回刚上传那份 / **上传时间 ≠ 报告日期** / **首页那份 == 存档列表第一行** / 多用户隔离） |
| 门禁 | ✅ `check_version_sync`（4 处版本号 + CHANGELOG 降序 + 里程碑登记 + 基线）/ `check_i18n_keys`（**0 missing / 582 in-scope**）/ `check_pwa_assets`（SW `v0.125.0` == 应用版本，54 条 SHELL_ASSETS）/ `check_static_js`（22 页 + 39 脚本）/ `check_docs_claims`（149 处端点引用全部可在 `app.openapi()` 找到） |
| 稳定性复测 | ✅ **5 个首页门禁 × 连续 4 次 = 20/20 全绿**（`_verify_nav_8` 27/0 ×4、`_verify_home_report` **49**/0 ×4、`_verify_home_metals` 39/0 ×4、`_verify_home_verdict` 55/0 ×4、`_verify_report_archive` 43/0 ×4）。⚠ **修之前的对照组**：同一串命令下 `_verify_home_report` 4 次挂 1 次、`_verify_home_verdict` 4 次挂 2 次 ⇒ **一次绿不算数，连跑不翻才算** |
| 文档 | ✅ 新增**第 11 份里程碑文档 M10 · 首页研报入口（V0.125）**（`docs/releases/milestones/m10-home-latest-report-v0.125.md`）+ 登记进 [docs/releases/index.md](releases/index.md)；[docs/api-reference.md](api-reference.md) §5 **补上此前整段缺失的 9 个报告端点** |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.125.0**`；线上实测 `GET /api/v1/reports/latest` → `{"item": {"id": 21, "report_date": "2026-11-10", "view_url": "/api/v1/reports/{id}/content"（实际 id=21）…}}`，且 `GET /api/v1/reports?limit=3` 的**第一行同样是 id=21** ⇒ 不变式在线上成立（⚠ `id` 逐日递增：每日 BJT 06:15 自动上传一份 ⇒ 不变式由测试 + 门禁钉住，不依赖具体 id） |

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.125.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main`（**发版那一刻**） | `a99f214` | `a99f214` | ✅ |
| tag 数（去掉 `^{}` 行） | **122** | **122** | ✅ |
| `refs/tags/v0.125.0` | tag 对象 `4136cd6d` | `4136cd6d` | ✅ |
| `refs/tags/v0.125.0^{}` | `a99f214` | `a99f214` | ✅（tag 指向**发版** commit；其后这条「推送状态」commit 会再推一次 ⇒ 远端 main 与本地 HEAD 始终相等） |

> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。本轮 `git push origin main v0.125.0` 的**真实退出码为 0**
> （不接管道，直接取 `$?`），且回读 `refs/heads/main` 与本地 HEAD 相等、
> tag 对象与 `^{}` 行都相等、远端 tag 数与本地相等。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.125.0` 是 **tag 对象**的 SHA，
> `refs/tags/v0.125.0^{}` 才是它指向的 **commit** SHA。统计数量必须把 `^{}` 行去掉再数。
>
> ⚠️ **main 的 SHA 故意不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 上表里的 `a99f214` 是**发版那一刻**的读数（＝ tag 的 `^{}`，可以写死）；
> **当前**的远端 main 用 `git ls-remote origin refs/heads/main` 与 `git rev-parse HEAD` 对比。

**这次推送前踩到的一个前置**（实测过）：

| 前置 | 实测 | 结论 |
|---|---|---|
| **网络** | `curl -s -m 15 https://github.com/` → **HTTP 200**（0.85s） | ✅ 通道正常（不必用 DoH + `http.curloptResolve` 绕路） |
| **凭据** | gh keyring 里**只有一枚 fine-grained PAT** ⇒ `git push --dry-run` **403**（`Permission to surui1981/gold-etf-analyzer.git denied to surui1981`） | ⚠️ **只有 classic PAT（`ghp_` 前缀）能 push**（本轮用的是用户在 chat 提供的一枚 classic PAT） |
| **credential helper** | `git config --get credential.helper` 为空 ⇒ git 不知道去哪拿凭据 | ⚠️ **必须先配** `credential.https://github.com.helper = '!gh auth git-credential'`（`gh auth git-credential` 会**优先读 `GH_TOKEN`**）。⚠️ 本轮发现 **global 与 local 各有一条** ⇒ helper 被调两次 ⇒ 已 `git config --local --unset-all` 去掉重复，只留 global 那条 |

> 🔐 **凭据卫生**：推送走 **`GH_TOKEN` 环境变量 + `gh auth git-credential`**
> ⇒ token **不进 argv、不落盘、不进 `remote.origin.url`**；
> 推完立刻 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history`，
> 并复查 5 处 token 痕迹（严格形态 `ghp_[A-Za-z0-9]{20,}`）：
> `~/.bash_history` **0** / `~/.gitconfig` **0** / 仓库（含未跟踪）**0** / `/tmp` **0** / memory 目录 **0**
> ⇒ **全部干净**；`git config --get remote.origin.url` 仍是**不带 token** 的
> `https://github.com/surui1981/gold-etf-analyzer.git`。
>
> ⚠️ **这枚 classic PAT 在 chat 里明文出现过** ⇒ **已算泄露**。
> 本地已清理的都是**可清理的**；会话记录（`.claude/projects/…/*.jsonl`）里的副本**清不掉**
> ⇒ **只能靠轮换**。（本轮的 push **一次过、未触发 auto-mode 分类器**
> ⇒ 没有产生新的含 token 转储副本；会话目录里现存的 `auto-mode-classifier-error.txt`
> 是 2026-11-09 的旧转储，**不含本轮 token**。）

### 上一轮：V0.124.0（2026-11-09 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **宏观面 35% 的第一次真正测量**（roadmap C6 收口）—— 此前生产库 `daily_macro_factors` 只有 **201 天**、4 个低频因子不足 33 行 ⇒ h=60 非重叠采样只剩 ~3 个样本 ⇒ **连测量资格都没有**。本版交付三样东西：① **历史深度**：新建纯 Python 重建模块 `src/app/services/macro_history.py`（point-in-time 单一真源，生产回填与证据脚本**共用**）⇒ 生产库补到 **20 086 行**（11 因子 × 5 年 × **日历日**，2021-11-10 → 2026-11-09，每因子 1826 行）；② **第一次真正的三问复测**（生产真实打分口径 + 20 年重建 + h=60/20 + GLD/518880）：**16 个读数全部未过线**（`macro_all` / `macro_daily` / `macro_lowfreq` / `zscore_all` 候选）⇒ 宏观面 35% 是「**描述当下**」的读数，**不是前瞻指标** ⇒ **权重与因子方向一律不动**（roadmap C6 明令）；③ **可复算**：新增 `scripts/verify_macro_face.py` + 共用管线 `scripts/_evidence_core.py`（V0.123.0 的 `verify_flow_face.py` 改为从它导入，**13 条旧测试全绿**）+ **23 条离线测试** |
| 🐛 顺带修掉的 2 个生产缺陷 | ① **`sqlite3.OperationalError: too many SQL variables`** —— 深回填一次要写 2 万行 × 6 绑定变量 = **12 万变量**，远超 SQLite 的 `SQLITE_LIMIT_VARIABLE_NUMBER`（本机实测 **32766**）⇒ 单语句**整批回滚、零行落库**（不是「写了一半」）⇒ 改为按 `UPSERT_CHUNK_SIZE = 1000` 行分块写；② **窗口第一天整行缺失** —— Yahoo 是**唯一按窗口取数**的源（H.15 / FRED / Eurostat 都是全量历史）⇒ 窗口第一天的「当时能拿到的最新读数」必须来自窗口**之前**的一次观测 ⇒ 新增 `YAHOO_LOOKBACK_DAYS = 30` |
| X1 / X2 交叉验证 | ✅ **X1 绿**：脚本重建 ≡ 生产表**逐行相等**（**20 086 行相同 / 不同 0 / 只在一侧 0**）⇒ 证明脚本量的是**生产口径**；✅ **X2 有效**：撤销 point-in-time（把可得日退回观测日）⇒ 重叠区间内 **17 540 行不一致**（相同仅 2 546）⇒ 前视守卫能判红。⚠ X1 判据在比对**两窗口的交集**（脚本测 20 年 / 生产表 5 年 ⇒ 脚本独有的行不是不一致） |
| roadmap C6 | ✅ **关闭**：C6「宏观面缺短周期择时力」原为 ⚪（前置是补历史深度）⇒ 现已实测 ⇒ 16 个读数**通过 0 项** ⇒ 结论「宏观面描述当下、不预测」⇒ **权重不动、因子方向不动**；唯一机械过线的单因子（`macro_daily`·GLD·h=20，`pc_fwd +0.1975`、`p=0.002`）**比值 1.20 < 1.3 仍不过线** ⇒ 不构成 roadmap 触发条件 |
| 线上分数影响 | ✅ **已实测、不藏**：宏观面 **45.8 → 45.5（−0.3）**；综合指数 **42.2 → 42.2（0.0）**（⚠ 同一份行情快照下的前后对照；**综合指数本身还会随金价动** —— 发版时线上读数已是 38.9，而**宏观面仍是 45.5**）；逐因子 `us10y −3.0` / `us30y −2.1` / `real10y +0.8` / `dxy −0.6`（**触底被 0 截断**）/ 其余 7 个不变 |
| `__version__` | ✅ 已 bump 到 `0.124.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移**；但**有生产库写入**（`daily_macro_factors` +19 660 行，**写前已备份** ⇒ 备份在 `data/backups/`） |
| 静态资源 | ⚠ **只改了 `static/sw.js` 的 `const VERSION`**（未改任何 `static/*.html|js|css` 内容）⇒ 按 V0.100.1 仍换代，但**无需清 SW 缓存内容** |
| 测试 | ✅ `tests/test_scripts/test_verify_macro_face.py`（**23**）+ `tests/test_scripts/test_verify_flow_face.py`（**13**，V0.123.0 安全网）+ `tests/test_services/test_macro_history.py` + `tests/test_services/test_macro_backfill.py`（+2 回看余量）+ `tests/test_repositories/test_macro_factor_history.py`（+2 分块）⇒ 全绿 |
| 反向验证 | ✅ **5 个变异点全部变红**：① 关掉分块 ⇒ 重现 `too many SQL variables` ② 去掉 Yahoo 回看 ⇒ 窗口第一天缺 1 行（X1 转红）③ 撤销 point-in-time ⇒ X2 判红（17 540 行不同）④ 静态带按符号取反 ⑤ 滚动带方向翻转。**X1 判据自身也反向验过**：把 `DATABASE_URL` 指回回填前的备份库 ⇒ X1 报 1278 处不同、退出码 1 |
| 文档 | ✅ 新增**第 10 份里程碑文档 M9 · 宏观面证据复算（V0.124）**（`docs/releases/milestones/m9-macro-face-evidence-v0.124.md`）+ 登记进 [docs/releases/index.md](releases/index.md)；[docs/roadmap.md](roadmap.md) §〇 指针 + §三·C6 段落改成**实测结论** + §六「已完成」登记本条 |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.124.0**`；线上宏观面 11 个因子**全部 `tier=live`**（无一条退回静态兜底） |

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.124.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `8a4d908` | `8a4d908` | ✅ |
| tag 数（去掉 `^{}` 行） | **121** | **121** | ✅ |
| `refs/tags/v0.124.0` | tag 对象 `75d2062` | `75d2062` | ✅ |
| `refs/tags/v0.124.0^{}` | `8a4d908` | `8a4d908` | ✅（tag 指向**发版** commit；其后这条「推送状态」commit 会再推一次 ⇒ 远端 main 与本地 HEAD 始终相等） |

> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。本轮 `git push origin main v0.124.0` 的**真实退出码为 0**，
> 且回读 `refs/heads/main` 与本地 HEAD 相等、tag 对象与 `^{}` 行都相等。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.124.0` 是 **tag 对象**的 SHA，
> `refs/tags/v0.124.0^{}` 才是它指向的 **commit** SHA。统计数量必须把 `^{}` 行去掉再数。
>
> ⚠️ **main 的 SHA 故意不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。

**这次推送前踩到的一个前置**（实测过）：

| 前置 | 实测 | 结论 |
|---|---|---|
| **网络** | `curl -sI https://github.com` → **HTTP/2 200**；DNS → `20.205.243.166`；`git ls-remote` 通 | ✅ 通道正常（不必用 DoH + `http.curloptResolve` 绕路） |
| **凭据** | gh keyring 里**只有一枚 fine-grained PAT** ⇒ `git push` **403**（`Permission to surui1981/gold-etf-analyzer.git denied`）；`GET /repos/…` 的 `permissions` 显示 `push: true` —— **那是用户角色，不是 token 权限** | ⚠️ **只有 classic PAT（`ghp_` 前缀）能 push**（本轮用的是用户在 chat 提供的一枚 classic PAT） |

> 🔐 **凭据卫生**：推送走 **`GH_TOKEN` 环境变量 + `gh auth git-credential`**
> ⇒ token **不进 argv、不落盘、不进 `remote.origin.url`**；
> 推完立刻 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history`，
> 并复查 5 处 token 痕迹（严格形态 `ghp_[A-Za-z0-9]{20,}`）：
> `~/.bash_history` **0** / `~/.gitconfig` **0** / 仓库（含未跟踪）**0** / `/tmp` **0** / memory 目录 **0**
> ⇒ **全部干净**；`git config --get remote.origin.url` 仍是**不带 token** 的
> `https://github.com/surui1981/gold-etf-analyzer.git`。
>
> ⚠️ **这枚 classic PAT 在 chat 里明文出现过** ⇒ **已算泄露**。
> 本地已清理的都是**可清理的**；会话记录（`.claude/projects/…/*.jsonl`）里的副本**清不掉**
> ⇒ **只能靠轮换**。（本轮未触发 auto-mode 分类器 ⇒ 没有新的
> `auto-mode-classifier-error.txt` 转储副本。）

### 上一轮：V0.123.0（2026-11-09 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **资金流面证据复算（零生产代码改动）** —— 把 V0.122.0 的结论拿到**生产真实打分口径**（0~100 截断分 + 滚动分位带）上重测。① **单因子证据逐位复现**：GLD 年内五分位 Q1 − Q5 = **+5.835pp**、三段 **+10.463 / +4.864 / +1.747pp** 全部为正 ⇒ **`cot_gold_net` 的负号（拥挤度口径）保留，不回滚**；② ⚠ **订正 V0.122.0 的一处推论**：「改号后资金流面 composite 前瞻主导」**不成立** —— 现状/改号前 × GLD/518880 四组**三问全不过**（功效 / 比值 > 1.3 / 三段同向）⇒ 资金流面 composite 是「当下资金状态」的读数，**不是前瞻指标**（当初错在：用了 z 分数而非 0~100 打分，且面内权重最大的 `gold_etf_flow`（22%）依赖的上交所份额序列当时是坏的）；③ 新增**可复算证据脚本** `scripts/verify_flow_face.py`（含 `--cache` 离线模式）+ **13 条离线测试** `tests/test_scripts/test_verify_flow_face.py` 守住它的分析口径（脚本依赖外网 ⇒ 不在 CI 门禁集，口径靠测试守） |
| 🐛 顺带修掉的 4 个口径缺陷 | ① **静态兜底带按符号取反**（负号因子在样本不足段方向整个反过来 —— 服务里 `hardcode[key] = (rule["best"], rule["worst"])` **不带符号**，符号只决定**滚动分位**里 P10/P90 谁当 best）② 滚动带为空时索引类型不是 datetime ⇒ `reindex(method="ffill")` 抛 `TypeError` ③ 「观测点」= 按索引去重（索引本来就唯一 ⇒ 等于没去重）⇒ 改成**值变化点** ④ 因子与价格日历不同 ⇒ 前瞻窗口取**并集行数**（GLD 的「60 交易日」其实是 60 个 A 股交易日）⇒ 改成按**标的自己的日历**取窗 |
| roadmap C5/C6/C7 | ✅ 三条待办给出**可复算结论**：**C5**（面内离散度）❌ **不进规则表**（两个标的都不过三问）· **C6**（宏观面缺短周期择时力）⚪ **先补历史深度**（生产库 `daily_macro_factors` 仅 **200 天**、11 个因子里 4 个不足 15 行 ⇒ h=60 非重叠采样只剩 ~3 个样本 ⇒ **连测量资格都没有**）· **C7**（共识度独立维度）❌ **不新增维度**（5 个候选读数无一同时过三问；唯一机械过线的是在册因子的水平代理 ⇒ 进表即**重复计权**） |
| `__version__` | ✅ 已 bump 到 `0.123.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移、零生产库写入**（只动 `scripts/` + `tests/` + `docs/` + `static/sw.js` 的 VERSION 常量） |
| 静态资源 | ⚠ **只改了 `static/sw.js` 的 `const VERSION`**（未改任何 `static/*.html|js|css` 内容）⇒ 按 V0.100.1 仍换代，但**无需清 SW 缓存内容** |
| 测试 | ✅ `pytest tests/test_scripts/test_verify_flow_face.py` → **13 passed**；`python scripts/verify_flow_face.py --cache data/verify/flow_face_cache.pkl` → **结果：2 passed**（退出码 0） |
| 门禁缺口 | ✅ 顺带补上两处**会让 CI 变红**的缺口：① 新测试直接 `import numpy / pandas` ⇒ `check_deps.py` 判红（该门禁只扫 `src/` 与 `tests/`）⇒ `dev` extra 补声明（两者运行时本就由 akshare 传递带入 ⇒ **不增加安装体积**）+ `uv lock` 同步；② `tests/test_services/test_scoring_wide.py` 的 `ruff format` 失败是 **V0.121.3 hotfix 引入的预存红**（本版之前 main 就是红的）⇒ 纯格式化修掉，**零行为变化**。本版起 `ruff check` / `ruff format --check` 全绿 |
| 反向验证 | ✅ **6 个变异点**全部变红（静态带翻转 / 滚动带方向 / 五分位方向 / 五分位边界 pos·n / 不做日历对齐 / 观测点=全部行）⇒ 恢复后 13 passed |
| 文档 | ✅ 新增**第 9 份里程碑文档 M8 · 资金流面证据复算（V0.123）**；M7 里加**订正框**（订正推论、不订正符号）；[docs/composite-trend-index.md](../docs/composite-trend-index.md) 加「资金流面 composite 的定位」小节；[docs/roadmap.md](../docs/roadmap.md) §〇 指针 + C5/C6/C7 三条处置 |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.123.0**`（本版**零生产代码改动**，重启只为让版本号与代码一致） |

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.123.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `bff3371` | `bff3371` | ✅ |
| tag 数（去掉 `^{}` 行） | **120** | **120** | ✅ |
| `refs/tags/v0.123.0` | tag 对象 `c7ae5b4` | `c7ae5b4` | ✅ |
| `refs/tags/v0.123.0^{}` | `bff3371` | `bff3371` | ✅（tag 指向**发版** commit；其后这条「推送状态」commit 会再推一次 ⇒ 远端 main 与本地 HEAD 始终相等） |

> ⚠️ **main 的 SHA 故意不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 首推时远端读到 `bff3371`（= 当时的 HEAD）；其后这条「推送状态」commit 再推一次 ⇒ **远端 main 与本地 HEAD 始终相等**。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.123.0` 是 **tag 对象**的 SHA，
> `refs/tags/v0.123.0^{}` 才是它指向的 **commit** SHA。统计数量必须把 `^{}` 行去掉再数。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。本轮两次 `git push` 的**真实退出码均为 0**，且回读 `refs/heads/main` 与本地 HEAD 相等。

**这次推送前踩到的两个前置**（都实测过）：

| 前置 | 实测 | 结论 |
|---|---|---|
| **网络** | DNS 解析 `github.com` → `20.205.243.166` 成功；`curl -sI https://github.com` → **HTTP/2 200**；SSH 22 与 `ssh.github.com:443` 均通 | ✅ 通道正常（不必再用 DoH + `http.curloptResolve` 绕路） |
| **凭据** | gh keyring 里**只有一枚 fine-grained PAT** ⇒ `git push` **403**（`Permission to … denied`）、`PATCH git/refs/heads/main`（同 SHA 的 no-op）也 **403** `Resource not accessible by personal access token`；而 `GET /repos/…` 的 `permissions` 字段显示 `push: true` —— **那是用户角色，不是 token 权限** | ⚠️ **只有 classic PAT（`ghp_` 前缀）能 push**（本轮用的是用户在 chat 提供的一枚 classic PAT） |

> 🔐 **凭据卫生**：推送走 **`GH_TOKEN` 环境变量 + `gh auth git-credential`**
> ⇒ token **不进 argv、不落盘、不进 `remote.origin.url`**；
> 推完立刻 `sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history`，
> 并复查 5 处 token 痕迹（严格形态 `ghp_[A-Za-z0-9]{20,}`）：
> `~/.bash_history` **0** / `~/.gitconfig` **0** / 仓库（含未跟踪）**0** / `/tmp` **0** / memory 目录 **0**
> ⇒ **全部干净**；`git config --get remote.origin.url` 仍是**不带 token** 的
> `https://github.com/surui1981/gold-etf-analyzer.git`。
>
> ⚠️ **这枚 classic PAT 在 chat 里明文出现过** ⇒ **已算泄露**。
> 本地已清理的都是**可清理的**；会话记录（`.claude/projects/…/*.jsonl`）与几份
> `auto-mode-classifier-error.txt` 错误转储里的副本**清不掉** ⇒ **只能靠轮换**。
> （用户已计划**周五轮换**。）

### 上一轮：V0.122.0（2026-11-08 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **资金流面 `cot_gold_net` 符号治本（拥挤度口径）** —— 起因是用户框架「衡量金价 / 对比当前评估参数有什么数值改进措施 / 考虑一个核心标的 / **资金的共识才是投资的价值**」⇒ 落到可执行一步（用户拍板「先修已确认的符号缺陷」+「核心标的 = COMEX/GLD 美元金价」）。实测判定「净多占 OI 越高越利多黄金」**方向反了**（GLD 年内五分位：Q1 前瞻 60 交易日 **+6.45%** vs Q5 **+0.62%** ⇒ 差 **5.84pp**；三个子区间同向）⇒ 符号 `+` → `−`，静态带 `best`/`worst` 对调（best = P10 = 6.49% / worst = P90 = 34.10%），**权重 18% 不动** |
| ⚠ 两条独立代码路 | 静态带（`best`/`worst`）与**滚动分位**（`services/macro_thresholds.py` 读 `positive` 决定 P90/P10 谁当 best）是**两条路** ⇒ 必须同改，否则滚动分位一接管就把符号翻回去 |
| 测量方法 | ✅ 入库：**年内去均值**（年份固定效应）+ **非重叠采样** + **控制当期金价水平** + **前瞻/回看对称性检验**；证据可用 `python scripts/verify_cot_sign.py` 复算（需联网，不在 CI 门禁集） |
| 证据边界 | ✅ 同时写进源码模块文档（不是只写注释）：**单因子本身不通过对称性检验**（h=60：前瞻 +0.027 vs 回看 +0.168）· 效果**逐年衰减**（2023-26 段相关≈0，518880 该段**反向** −2.08pp）· 短窗 h=20/30 改善不出现 ⇒ 拥挤度口径**近期偏弱** |
| `__version__` | ✅ 已 bump 到 `0.122.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移**（只改符号与阈值带方向）⇒ 回滚代价低 |
| 静态资源 | ⚠ **改了 `static/help.js` + `static/weights.html`** ⇒ 按 V0.100.1 **必须** bump `sw.js` 的 `VERSION` 到 `v0.122.0`（已做） |
| 测试 | ✅ `tests/test_services/test_money_flow_service.py` + `tests/test_services/test_macro_thresholds.py` → **58 passed**；新增 2 条守卫测试（静态带方向 vs `positive` 不变式 · 滚动分位路径方向一致）+ 改写 1 条原本**隐含绑着符号**的旧测试 |
| 反向验证 | ✅ 撤 `best`/`worst` 对调 ⇒ **3 条红**；破坏 `macro_thresholds.py` 负号分支 ⇒ **4 条红**（含新增的滚动路径测试）⇒ 恢复后全绿 |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `info.version = **0.122.0**` |
| 线上实测 | ✅ `192.168.0.204:8888/api/v1/market/gold/ny-trend?days=60` → 资金流面 47.4/100；`cot_gold_net` = **25.9574 %**（data_date 2026-11-03，tier=live）→ **score 77.1 / bullish / 权重 18% / 贡献 13.88**。**符号翻转在线上可观测**：用生产库复算滚动窗口（728 天 / 104 个周频样本）得 **p10 = 22.8774、p90 = 36.3515** ⇒ 负号口径 `(v−p90)/(p10−p90)×100 = **77.14**`（与线上 77.1 一致）；**旧的正号口径会给出 22.86** ⇒ 改号确实在生效，不是巧合 |
| 综合指数 | ✅ `index` = **36.4**、level `down`、direction `bearish`；summary「= 技术面 16.8×33% + 宏观参考 45.7×47% + 资金流面 47.4×20%（消息面未打分，综合指数待定；已剔除并按剩余面权重归一化）」⇒ 资金流面在「消息面缺席」时被提到 20% 权重（名义 15%） |
| git tag | ✅ `v0.122.0`（annotated，指向 `904654c`）**已创建并已推送**；远端 tag 数 **119 = 本地 119** ✅ |

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.122.0`）

**结论先行：代码、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | `904654c` | `904654c` | ✅ |
| tag 数（去掉 `^{}` 行） | **119** | **119** | ✅ |
| `refs/tags/v0.122.0^{}` | `904654c` | `904654c` | ✅（tag 指向**发版** commit，纯文档 commit 排在 tag 之后，与 `v0.121.3` / `v0.121.4` 先例一致） |

> ⚠️ **main 的 SHA 故意不写死在这条判据里**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 首次推送时远端读到 `904654c`（= 当时的 HEAD）；其后这条「推送状态」commit 会再推一次 ⇒ **远端 main 与本地 HEAD 始终相等**。
>
> ⚠️ **annotated tag 在 `ls-remote` 里占两行** —— `refs/tags/v0.122.0` 是 **tag 对象**的 SHA
> （本次 `bbafedd`），`refs/tags/v0.122.0^{}` 才是它指向的 **commit** SHA（`904654c`）。
> 统计数量必须把 `^{}` 行去掉再数：本地原始行数 **232** = 119 个 tag + 113 个 annotated 的第二行 ✅。

> 🔐 **凭据卫生**：推送走 **`GH_TOKEN` 环境变量 + `gh auth git-credential`**
> ⇒ token **不进 argv、不落盘、不进 `remote.origin.url`**；
> 推完立刻 `sed -i '/ghp_/d' ~/.bash_history`（并 `shred` 掉备份副本），
> 并复查 5 处 token 痕迹：`~/.bash_history` / `~/.gitconfig` / 仓库（含未跟踪）/ `/tmp` / memory 目录
> ⇒ **全部干净**（仓库与 memory 里只有裸前缀 `ghp_` 的形态说明，**没有完整 token**）。
>
> ⚠️ **这枚 classic PAT 在 chat 里明文出现过**（用户自己粘贴的）⇒ **建议用完即轮换**。
> 轮换是**唯一**能一次性作废所有副本的办法 —— 包括本次会话自身的记录文件（`.claude/projects/…/*.jsonl`）
> 与几份 `auto-mode-classifier-error.txt` 错误转储（里面也可能含该命令原文）。
> 本地已清理的都是**可清理的**；会话记录属于历史，**只能靠轮换**。
>
> 📌 **判据不是「`git push` 没报错」**，而是**远端回读** —— `git push | tail` 的退出码恒为 0
> ⇒ 失败会被伪装成成功。本轮 `git push` 的真实退出码 **0**，且回读 `refs/heads/main` 与本地 HEAD 相等。

### 上一轮：V0.121.4（2026-11-07 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **央行购金口径治本** —— 起因是用户诉求「世界黄金协会央行三季度购金 321 吨，写到主页」；核对时发现首页那个数（以及 `/central-bank` 的 KPI、宏观因子 `cb_gold`）**是重复计数算出来的**。根因：`central_bank_purchases` 表里同时住着**两类语义不同的行** —— **WGC 全球合计行**（含未披露国家的估算）与**各国明细行**（仅已披露国家）；旧代码算「季度合计」用的是**全表按季度求和** ⇒ **合计 + 明细** ⇒ 重复计数（2026Q2 实测：**336.7 = 合计 288.9 + 各国 47.8**）。且**从未有人质疑过它**，因为它看起来完全合理。修法：全球合计行用**独立伪 ISO `WGC_AGGR`** 标记，仓储 / 服务层一律「**有合计行就只取合计行，没有才退回各国之和**」，两者**永不相加**；`country_count` 与 `top_buyers()` **排除**合计行；前端堆叠图剔除合计行（明细表仍可见） |
| 取数链 | ✅ **报告版本逐版回退**（WGC 每年只发 q1/q2/q3，Q4 无独立报告页 ⇒ URL 404）：`q3 → q2 → q1 → 去年 q3 …`；**图表按结构签名识别**（合计图 = series 名 `Q1..Q4` 且类目轴是年份；国别图 = series 含 `Net purchases`/`Net sales` 且类目轴不是年份）⇒ 因为同一版报告里标题都含 "central bank" 的图有好几张，**只靠标题取图不会报错、只会静默换口径**。⚠ **Q3 2026 的 Chart 11 标题写着 "reported central bank purchases" 但它是按区域** ⇒ 结构签名把它正确排除；📌 **不伪造 Q3 国别明细**（Q3 报告只有区域图 ⇒ 最新国别仍是 Q2 2026 的 H1，23 国） |
| 🐛 **同批第二个缺陷** | ✅ **手工补丁覆盖了 WGC 自己的国别值** —— upsert 是「同键后写覆盖」，手工补丁排在最后 ⇒ 盖掉 WGC 数据。实测 UZB 2026 H1：WGC = **41.4 吨**，手工估读 = **4 吨**（差 10 倍）。修法：写入顺序改为「**全球合计 → 手工补丁 → 国别明细**」⇒ WGC 有数时以 WGC 为准 |
| 数值更正 | ✅ **2026Q3 = 321.2 吨**（WGC GDT Q3 2026 合计行）｜滚动 12 月 **842.6 → 885.1**（旧窗口 2025Q3–2026Q2，同窗口真值 **790.2**；新窗口 2025Q4–2026Q3 = 209.9 + 57.7 + 296.3 + 321.2）｜国家数 **25 → 24**（旧口径把「全球合计」当成一个国家）｜宏观因子 `cb_gold` 取 `t12m_total` ⇒ 随本次修正；`STATIC_REF` 兜底常量 **1019.0 → 885.1**（它此前也在撒谎） |
| `__version__` | ✅ 已 bump 到 `0.121.4`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移**（只是多写一种 `country_iso` 的行）⇒ 回滚代价低 |
| 静态资源 | ⚠ **改了 `static/home.js` + `static/central_bank.html` + 3 语字典** ⇒ 按 V0.100.1 **必须** bump `sw.js` 的 `VERSION` 到 `v0.121.4`（已做） |
| 生产库写入 | ✅ **写前已备份**：`data/backups/gold_etf.v0121.4.20261107_155450.db`；ETL 导入 **149 行**（合计行 51 + 国别 H1 46 + 月报估读 52；其中 **2 行 UZB 被 WGC 覆盖** ⇒ 手工补丁不再压过 WGC，正是本次修复的效果） |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `0.121.4` |
| 线上实测 | ✅ `192.168.0.204:8888`（服务已加载 V0.121.4）：`/central-bank/purchases` → `current_quarter = 2026Q3`、`current_quarter_total = **321.2**`（旧 336.7）、`t12m_total = **885.1**`（旧 842.6，同窗口真值 790.2）、`country_count = **24**`（旧 25）、`top_buyers[0] = POL 82.2`（合计行不在排名里）；首页卡 3「央行购金变化」主值 **+321.2**，副标题「数据截止 2026Q3 · 来源：世界黄金协会 GDT 全球合计」 |
| 测试 | ✅ `pytest tests/test_services/test_central_bank.py tests/test_repositories/test_central_bank_data.py tests/test_services/test_irfcl_fetcher.py` → **102 passed**；`check_pwa_assets` / `check_i18n_keys` / `check_static_js` 全绿 |
| 门禁 | ✅ 新增 `scripts/_verify_central_bank_aggregate.mjs`（**18 条**）；扩 `scripts/_verify_home_metals.mjs`（+6 条）⇒ 合计 **39 passed** / **18 passed** |
| git tag | ✅ `v0.121.4`（annotated，指向 `e431f80`）**已创建并已推送**；远端 tag 数 **118 = 本地 118** ✅ |

> **反向验证**（撤销 ⇒ 变红 ⇒ 恢复 ⇒ 变绿），共 **6 处**：
> 撤 `summary()` 的合计优先 ⇒ `test_summary_prefers_aggregate_over_country_sum` 变红；
> 撤 `t12m_total()` 的合计优先 ⇒ `test_t12m_total_prefers_aggregate` 变红；
> 撤 `top_buyers()` 的跳过 ⇒ `test_top_buyers_excludes_aggregate_row` 变红；
> 放宽国别图结构签名 ⇒ `test_regional_chart_is_not_country_level` 变红；
> 撤堆叠图剔除合计行 ⇒ `_verify_central_bank_aggregate.mjs` 退出码 1；
> 撤首页卡读 `WGC_AGGR` ⇒ `_verify_home_metals.mjs` 退出码 1。
> ⚠ **后两条必须重启服务**才测得到（浏览器门禁打的是**运行中的服务**）——
> 第一次做反向验证时因为**没重启**而「假绿」，这本身又是一次
> 「**门禁读到还没准备好的东西**」的复现。

#### 推送状态：✅ **已推送**（`refs/heads/main` + tag `v0.121.4`）

**结论先行：代码、数据库、服务、门禁、文档、提交、tag 全部就绪，且已全部推到 GitHub。**

| 项 | 远端 | 本地 | 一致 |
|---|---|---|---|
| `refs/heads/main` | == 本地 HEAD | == 本地 HEAD | ✅ |
| tag 数 | **118** | **118** | ✅ |
| `refs/tags/v0.121.4^{}` | `e431f80` | `e431f80` | ✅（tag 指向**发版** commit，纯文档 commit 排在 tag 之后，与 `v0.121.3` 先例一致） |

> ⚠ **main 的 SHA 故意不写死**：写进去的那条 commit 自己就会推动 HEAD ⇒ 判据当场失效。
> 首次推送时远端读到 `0bac4f0`（= 当时的 HEAD）；其后这条「推送状态订正」commit 会再推一次 ⇒ **远端 main 与本地 HEAD 始终相等**。

⚠ 判据**不是「`git push` 没报错」**，而是**远端回读** ——
本轮回读时 DNS 又断了一次（`Could not resolve host: github.com`），
靠 **DoH 拿 IP + `git -c http.curloptResolve=github.com:443:<IP>`** 才读到 tag 列表。

**卡住的那一环：凭据（不是网络）。** 实测证据链：

1. `git push origin main` → `remote: Permission to surui1981/gold-etf-analyzer.git denied` / HTTP **403**
2. `GET /repos/surui1981/gold-etf-analyzer` 的 `permissions` 字段
   → `{"admin": true, "push": true, ...}` —— **这是假的** ⚠
   那是**用户角色**，不是 token 权限
3. `PATCH /repos/.../git/refs/heads/main`（no-op，同一个 SHA，body 必须是合法 JSON）
   → HTTP **403** `Resource not accessible by personal access token` ⇒ 写路径确实没权限
   ⚠ 用 `-f force=false` 会先吃 **422**（`force` 不是 boolean）—— 那个 422 是「请求体没过」，
   **不是**「权限过了」，别把它当好消息
4. 同时 `git push` 的网络层是好的：DNS 正常、`https://github.com` → **200**、SSH 22/443 都通

⇒ 根因：**gh keyring 里只有一枚 fine-grained PAT（`github_pat_` 前缀），它没有写权限**；
**只有 classic PAT（`ghp_` 前缀）能 push**（classic 才带 `x-oauth-scopes: repo` 头）。

**本轮的实际推送方式**（用户在 chat 提供一枚 classic PAT，走**环境变量**，
token 不进 git 的 argv、不落盘、不进 `remote.origin.url`）：

```bash
export GH_TOKEN='<classic PAT>'
git -c credential.helper='!gh auth git-credential' push origin main
git -c credential.helper='!gh auth git-credential' push origin v0.121.4
unset GH_TOKEN
# 成功判据 = 远端回读（不是「命令没报错」）：
git ls-remote origin refs/heads/main refs/tags/v0.121.4
#   ⇒ refs/heads/main 应 == `git rev-parse HEAD` 的值
#     （⚠ 用 HEAD 而不是发版 commit：其后还排着纯文档 commit，写死 SHA 会把「推送成功」误判成失败）
#   ⇒ refs/tags/v0.121.4 的 ^{} 行应 == e431f80（tag 指向发版 commit，文档 commit 在其后）
```

📌 **推完已清 token 痕迹**（4 处自查全 0）：`~/.bash_history`（`ghp_` / `GH_TOKEN`）、
`~/.gitconfig`、仓库内（严格形态 `ghp_[A-Za-z0-9]{20,}`）、`/tmp`；
`git config --get remote.origin.url` 仍是**不带 token** 的
`https://github.com/surui1981/gold-etf-analyzer.git`。

⚠ 那枚 classic PAT 在 chat 里明文出现过 ⇒ **已算泄露 ⇒ 请立即轮换**。

### 上一轮：V0.121.3（2026-11-07 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **P0-2 收尾 hotfix** —— V0.121.2 发版后的**线上复测**发现「命中分析上涨天数」**没修干净**：`ScoringSummaryBucket` 这一个 schema 被**三个端点**共用（`/scoring/summary` / `/scoring/hit-stats` / `/scoring/hit-stats-all`），但桶聚合被**抄了三份**，V0.121.1 只改了 `summary()` 那一份 ⇒ 另外两份**漏填** `up_days` / `down_days` / `known_days` ⇒ Pydantic 用 schema 默认值 `0` 兜上 ⇒ **API 返回 0**。⚠ **0 与 null 语义不同**：前端只对 `known_days == null` 兜底「—」，`0` 会被**如实渲染**成「上涨 0 · 下跌 0」—— 正是 P0-2 要消灭的那种假结论。修法：抽出 `_bucket_direction_stats(rows) -> (up, down, known)`，**三处统一走它**（口径只剩一份，改一处即改三处）。**零 schema 变更、零迁移** |
| 数据回填 | ✅ 宽表按**补齐后**的价格日历重算（`scripts/backfill_scoring_wide.py --from 2026-09-07 --to 2026-11-07`，62 行、幂等）：`price_direction` 非空 **28 → 45** / `hit_t1` 非空 **13 → 22** / `hit_t5` 非空 **11 → 21** / `gold_ny_close` 非空 **28 → 45** / 总行数 62（未增删）。**前后用备份库逐项对拍**（不是凭印象）。⚠ 回填前已备份：`data/backups/gold_etf.v0121.3.20261107_100741.db` |
| 剩余空值 | ✅ **都是诚实的**：`price_direction` 剩余 17 行**全是周六/周日**（无交易日 ⇒ 方向未知）；`hit_t1` 剩余空值只剩三类 —— **非交易日 / 无消息方向（不该判定）/ 未来未到** |
| `__version__` | ✅ 已 bump 到 `0.121.3`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 静态资源 | ⚠ **本版只改了 `static/sw.js` 的 `VERSION`**（未改任何 `static/*.html|js|css` 内容）⇒ 按 V0.100.1 仍换代，但**无需清 SW 缓存内容** |
| 服务 | ✅ **已用 systemd 重启**（`sudo systemctl restart gold-etf-analyzer.service`）⇒ `/openapi.json` → `0.121.3`，**这是 V0.121.x 三批里第一次「代码 = 服务」** |
| 线上实测 | ✅ `192.168.0.204:8888`（服务已加载 V0.121.3）：`/scoring/hit-stats-all` t0·2026-10 **涨 0 · 跌 0 · 已知 0 → 涨 4 · 跌 6 · 已知 10**；`/scoring/hit-stats` t1·2026-09 **涨 0 · 跌 0 · 已知 0 → 涨 5 · 跌 6 · 已知 11**；`/scoring/summary` 2026-10 涨 9 · 跌 13 · 已知 22（**三处口径已一致**） |
| 测试 | ✅ `pytest tests/test_services/test_scoring_wide.py` → **26 passed**；`ruff check src tests scripts` → All checks passed |
| git tag | ✅ `v0.121.3`（annotated）**已推送** —— 远端 `refs/tags/v0.121.3^{}` = `1e41af5` = 本地 `git rev-parse v0.121.3^{commit}`（远端 tag 对象 `ac170e8`）；远端 tag 数（去掉 `^{}` 行）**117** = 本地 117 |

> **反向验证**（撤销 ⇒ 变红 ⇒ 恢复 ⇒ 变绿）：
> 撤 `hit_stats()` 桶的三字段 ⇒ **2 条测试变红、另 1 条仍绿**（证明断言不是恒真）；
> 撤 `hit_stats_all_horizons()` 桶的三字段 ⇒ **另 2 条测试变红**；
> 恢复 ⇒ **26 passed**。

### 上一轮：V0.121.2（2026-11-07 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **诚实性与数据链批次**（「把显示假的逐条修回来」三批计划的**第 3 批 / 收尾批**）。① **价格日历永远追不到今天**（B1）—— 根因有**两层**：`ensure_price_calendar()` 在 `force=False` 时「区间内已有数据就整段跳过」（all-or-nothing ⇒ 只补过一次就永远不再补）**且**调用点套着 `if not cov.usable:`（覆盖 deemed 可用时压根不调用回填）⇒ 修法是新增 `_calendar_gap_days()` **按交易日**算缺口、只补缺口那一段，调用点改成「每次都尝试追平」；⚠ 窗口大小按 **bar 数**（`df.tail(days)`）而不是日历天算，容忍度按**交易日**算（窗口起点常落在周末 ⇒ 用日历天判断会每次触发一次无用抓取）。② **`group_combine` 下 5 个权重滑块是装饰**（P0-7）—— 真正参与合成的是 `trend.py` 的**模块级常量** `GROUP_WEIGHTS`，页面让用户调的是**另外 5 个维度权重** ⇒ 用户拖滑块 → 显示「100% 绿」→ 保存成功 → **对结果零影响**；按用户拍板「置灰 + 说明 + 补组权重入口」处理：新增 `GroupWeightConfig`（带「和为 1」校验器）+ `WeightService.group_weights()` + `combine_by_group()` 接受真实生效值 + 5 个滑块**真 `disabled`** + 3 个组权重滑块（默认 0.50/0.30/0.20）。③ **三页的「数据时效保护」是假的**（P0-6）—— 计划里写「4 处」，**实测是 3 处**（`portfolio.html` / `trades.html` 调 `window.FreshnessBar.load()` 却**没引 `freshness.js`** ⇒ 恒 `undefined` ⇒ 守卫静默跳过；`settings.html` 引了脚本但**没有容器** ⇒ 每 60 秒空轮询一次外网）⇒ 删掉那 3 处误导性调用 + 新增通用门禁 `scripts/check_freshness_consistency.py`（「引了 `freshness.js` ⇒ 必须有容器」+「调了 `window.FreshnessBar` ⇒ 必须引脚本」）。④ **AI token 一栏永远不显示**（P0-5）—— **两层原因叠加**：客户端 `case 'message_stop'` **从不读** `payload.usage`（且 `|| null` 会把合法的 0 也吞掉 ⇒ 改 `?? null`）；服务端拿不到的输入 token 写 **0**（= 谎称「用了 0 个」）⇒ 改写 **NULL**。⚠ 实测比计划更深一层：miniMax 代理**照发** `message_start`，但 `usage.input_tokens` 要么**缺失**、要么**报 0** —— 请求必带 system prompt + tools + 历史 ⇒ 真实输入 token **不可能为 0** ⇒ 代理的 0 其实是「没数」⇒ 判据定成「**字段缺失 或 值为 0 ⇒ 未知**」（解析层 `claude.py` 保留原值，策略放在落库层，一处说了算）。详见 [releases/milestones/m6-truthful-signals-v0.121.md](releases/milestones/m6-truthful-signals-v0.121.md) |
| 🐛 **顺带修好的更大缺陷** | ⚠️ `static/ask.js` 的 `var userMsg` 在 `sendMessage()` 的作用域里，而 `handleEvent()` 在 `sendMessageStream()` 里 —— **两个不同的函数作用域** ⇒ `user_saved` 事件一进来就 `ReferenceError: userMsg is not defined` ⇒ **整条 SSE 流当场死掉** ⇒ 每次提问都**静默降级**到同步端点 ⇒ **/ask 的「流式」自 V0.98 C5 起从未真正生效过**（页面看起来能用，所以没人发现）。这是本轮 P0-5 能被端到端门禁抓到的直接原因 |
| `__version__` | ✅ 已 bump 到 `0.121.2`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ **零 schema 变更、零 alembic 迁移** ⇒ 回滚代价低 |
| 生产库写入 | ⚠️ **本批未写生产库**（B1 的回填只发生在**跑回测时**按需触发，线上实测触发的是「新增行」，不改动既有行；P0-7 的组权重实测改过又**已还原**为 0.50/0.30/0.20） |
| git tag | ✅ `v0.121.2`（annotated，指向 `f823909`）**已推送**；`v0.121.1`（annotated，指向 `a3153db`）**已推送** —— 远端 tag 计数 **114 → 116**，与本地一致（`ls-remote` 去掉 `^{}` 行后实测） |
| 线上实测 | ⚠️ **本批当时 8888 未重启**（重启命令被环境策略拦下 —— 不能 `kill` 非本会话创建的进程）⇒ 实测改用**临时的 loopback 实例**（8891 / 8892，跑的是**新代码**，自带 `timeout` 自毁）完成：**B1** `ny` 80→97 行 / 最新 2026-10-14→**2026-11-06**、`etf` 73→80 行 / 最新 2026-10-28→**2026-11-06**、回测覆盖报告 `price_calendar_days` 15→**22** / `returns_available_days` 12→**18**；**P0-7** 组权重 (0.5/0.3/0.2)→(0.1/0.1/0.8) ⇒ 技术面 **16.4 → 4.7**，还原 ⇒ **回到 16.4**（证明组权重真的参与计算）；**P0-5** 真 SSE 抓包 `message_stop.usage = {"input_tokens": null, "output_tokens": 1874}`、落库 `(input_tokens=NULL, output_tokens=1874)`（修复前是 `0`）。✅ **后续已在 V0.121.3 轮次用 systemd 重启 ⇒ 本批修复现已生效** |
| 浏览器门禁 | ✅ 新增 `scripts/_verify_ask_tokens.mjs`（**6 条断言**，假 SSE 驱动 ⇒ 不调真模型、不花 token；`LIVE=1` 可打真实模型跑整条链）；新增 `scripts/_verify_weights_group.mjs`（组权重滑块态 + 组权重真的影响结果）；新增 `scripts/check_freshness_consistency.py`（P0-6 这类缺陷以后会自己变红） |
| 测试 | ✅ 目标测试文件全绿（详见 milestone 文档的实测表）；`ruff check src tests scripts` → All checks passed |
| ⚠️ **留给用户的 3 步** | ① ~~**重启 8888**~~ ⇒ ✅ **已完成**（V0.121.3 轮次用 systemd 重启，服务已加载 `0.121.3`）；② `LIVE=1 node scripts/_verify_ask_tokens.mjs`（打真实模型，消耗 token ⇒ 默认不跑）；③ 归档本轮实测留下的 **4 条**测试对话（「一句话说明今天金价的主要驱动」）—— 走 `DELETE /api/v1/ai/conversations/{id}` 是软删除，具体 4 个 id 见 [M6 里程碑文档](releases/milestones/m6-truthful-signals-v0.121.md) §V0.121.2 |

> **反向验证**（每条修复都做过「撤销 ⇒ 变红 ⇒ 恢复 ⇒ 变绿」）：
> B1 撤掉调用点的追平逻辑 ⇒ **新测试变红** ⇒ 恢复；
> P0-7 撤掉「组权重真正参与计算」⇒ **3 个测试变红**；去掉滑块的 `disabled` ⇒ **浏览器门禁红** ⇒ 恢复；
> P0-6 恢复那 3 处误导性调用 ⇒ **新门禁红** ⇒ 恢复；
> P0-5 客户端去掉 usage 读取 ⇒ **浏览器门禁 3 条红**；服务端去掉 `if saw_input_usage else None` ⇒ **2 个测试红** ⇒ 恢复。

### 上一轮：V0.121.1（2026-11-06 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **可信度 P0 批次**（「把显示假的逐条修回来」三批计划的**第 2 批**）。① **`?days=` 参数此前完全失效** —— `served_cache` 的 key 是 `(target, interval, on_date)`，**没有 `days`** ⇒ `?days=30/60/120` 返回完全相同的结果（趋势页 52W 按钮画的是 12 周）⇒ key 加 `days` 维度，`invalidate` 仍按 `(target, interval)` 匹配以覆盖所有 days 变体。② **命中分析「上涨天数」恒为 0** —— 治本（新增 `price_direction VARCHAR(8)` 列 + 迁移 `t2u3v4w5x6y` + 停掉消息面方向对 `direction` 列的覆写 + 聚合新增 `known_days`）；唯一可信的源是 `gold_price_daily.change_pct` 的符号，**不用快照 close 兜底**（实测两源方向只有 44% 一致且快照 close 滞后一天 ⇒ 系统性错位比留空更坏）。③ **64% 历史行带伪造消息面 50 分** —— 治源头（`daily_snapshots.news_index` 改可空、`services/snapshot.py` 不再兜底 50、宽表 ETL 不再继承快照的 `news_index`、消费侧 `news_w > 0` 且为 NULL 时**跳过该日**）+ 幂等回填 `scripts/backfill_news_truth.py`（**清掉 26 个伪造命中**、29 行被消息面方向污染的 `direction`，8 行用户真打的 50 分全部保留）。④ **`/headlines` 渲染 i18n key 字面量** —— 字典里的 key 是复数（`time.minutes_ago` 等）而代码写的是单数（`time.min_ago` 等）⇒ 三语字典里都没有 ⇒ `I18n.t()` 返回 key 字面量；顺带修掉「`(I18n.t(key)) || "分钟前"` 永远不触发」的兜底写法；门禁严格清单纳入 `"time."` 并**默认输出清单外缺失数 + 位置**。详见 [releases/milestones/m6-truthful-signals-v0.121.md](releases/milestones/m6-truthful-signals-v0.121.md) |
| `__version__` | ✅ 已 bump 到 `0.121.1`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| 迁移 | ✅ `t2u3v4w5x6y`（`scoring_daily_wide` 增 `price_direction` + `daily_snapshots.news_index` 改可空）—— 先在副本库上验过 upgrade / downgrade / 往返，再上生产 |
| 生产库回填 | ✅ 快照 **49 行**修正（32 → NULL / 17 → 当日聚合值）+ 宽表 ETL 重跑 **61/61 天**；幂等自查二次规划 **0 行** |
| git tag | ✅ `v0.121.1`（annotated，指向 `a3153db`）—— **已于 2026-11-07 与 V0.121.2 一起推送**（当时 DNS 解析不了境外域名 ⇒ 首次推送失败；DNS 恢复后补推）。远端 `^{}` 行 = `a3153db` ⇒ 指向一致 |
| 线上实测 | ✅ `192.168.0.204:8888`：`/openapi.json` → `0.121.1`；`ny-trend?days=30/60/120` → **30 / 60 / 120** 个点（修复前三次返回完全相同）；`scoring/summary` 61 桶 `up 11 / down 17 / known 28`；`scoring` 里 `news_slot_count=0` 的 32 行 `news_index` / `hit_t1` 非 NULL 均为 **0**；`/headlines` 上次刷新显示 **「8 小时前」**（修复前显示 `time.hour_ago`） |
| 浏览器门禁 | ✅ 新增 `scripts/_verify_v0121_truth.mjs`（**13 条断言**，可判红）—— 反向验证：删掉「方向已知」列 ⇒ 红；3 个 i18n key 改回单数 ⇒ 红（`#valLastRefresh` 复现出 `time.hour_ago`）⇒ 恢复 ⇒ **13 passed / 0 failed** |
| 测试 | ✅ `pytest` 6 个目标文件 → **157 passed / 0 failed**；`ruff check src tests scripts` → All checks passed |

> **反向验证**（每条修复都做过「撤销 ⇒ 变红 ⇒ 恢复 ⇒ 变绿」）：
> P0-1 monkeypatch 把 `_key` 换回 3 元组 ⇒ **3/3 变红** ⇒ 恢复；
> P0-2 让 `price_direction` 回退到 `direction` ⇒ **3 个测试变红** ⇒ 恢复；
> P0-2 恢复消息面方向覆写 ⇒ **1 个测试变红**（`direction` 又出现 bullish/bearish/neutral）⇒ 恢复；
> P0-3 把 `snapshot.py` 改回 `else 50.0` ⇒ **1 个测试变红**（「未打分的消息面被写成了 50.0」）⇒ 恢复；
> P0-4 把 3 个 i18n key 改回错的 ⇒ **门禁 9 missing / 499 in-scope** ⇒ 恢复 ⇒ **0 missing**。

### 上一轮：V0.121.0（2026-11-06 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **门禁自愈批次**（「把显示假的逐条修回来」三批计划的**第 1 批**）。① `scripts/check_v084.mjs` 从 **0/27 全红**修成 **27/27** —— 根因是断言查的 `#freshnessInline` 已被 V0.85.0 换成 `#healthSummary`；修法是断言**当前真实结构** + 加一条**反向断言**（旧 mount 点不得复活）。② `scripts/_verify_sw_update.mjs` 从 **0 条断言**（永远绿）修成 **8 条** —— 补「SW 已接管 / 版本一致 / **缓存里没有陈旧副本**（逐字节比对）/ activate 后旧缓存已清 / 首页要闻卡骨架屏已消失」。踩中两个坑：Service Worker 只在**安全上下文**可用（LAN IP 下 `navigator.serviceWorker` 是 `undefined`，脚本直接崩 ⇒ 加显式守卫 + 退出码 1）；puppeteer 默认每次都是**全新临时 profile** ⇒ SW 每次重新 install ⇒「缓存正文 == 网络正文」**永远成立** ⇒ 陈旧检测**结构性失效** ⇒ 改用**持久化 `userDataDir`**。③ `scripts/_verify_mobile.mjs` 的关闭后可见性断言从「等固定 350ms」改成**轮询到 `visibility === "hidden"`**。④ **G3/G4 的 roadmap 记录是过期的** —— 聚焦断言早已由 V0.116.3 修好、跨 event loop 早已由 `tests/conftest.py::_reset_sse_app_status` 修好 ⇒ 只做**记录订正**，不假装又修一遍。⑤ 新建**第 7 份里程碑文档 M6 · 可信度修复（V0.121）**。**零业务逻辑改动**（只动 `scripts/` 下 3 个门禁） |
| `__version__` | ✅ 已 bump 到 `0.121.0`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.121.0`（annotated；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

> **反向验证**（每条修复都做过「撤销 ⇒ 变红 ⇒ 恢复 ⇒ 变绿」）：
> G1 把 `static/trend.html` 的 `id="healthSummary"` 改名 ⇒ **3/27 变红**（正好是 trend × 3 语）
> ⇒ 恢复；
> G2 往 `static/home.js` 追加一行 ⇒ **7 passed / 1 failed**，
> 报 `陈旧条目：shell:/static/home.js` ⇒ 恢复。
> 详见 [releases/milestones/m6-truthful-signals-v0.121.md](releases/milestones/m6-truthful-signals-v0.121.md)。

### 上一轮：V0.120.5（2026-11-05 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **文档收敛** —— 用户要求「把这些小版本合并成几个关键的里程碑版本，去掉测试和说明性的重复文档」。① **60 份逐版 release notes → 6 份里程碑文档**（`docs/releases/milestones/m0`–`m5`，按能力主题切分；逐版原文留在 git 历史，tag 与原文件名同名）；② **6 份互相重叠、基线落后 16–43 个版本的规划文档 → 1 份 `docs/roadmap.md`**，且**逐条实测复核**每一条在 V0.120.4 上的真实状态（已修的挪进「已完成」，不再当待办 —— 复核发现 6 条 P0 仍然存在：`days` 参数完全失效 / 上涨日数恒 0 / 64% 历史行带伪造消息面 50 分 / `time.hour_ago` 字面量外泄 / 权重滑块是装饰 / AI token 统计失真）；③ **5 份分析报告（基线 V0.74–V0.77）→ 1 份 `docs/reports/历史评估汇总-202609.md`**（补「当时的建议 → 实际落地版本」对照表）；④ **门禁契约跟着改**：`check_version_sync.py` 从「`docs/releases/v<版本>.md` 存在」改成「当前版本号出现在某份里程碑文档里」且该里程碑须在 `releases/index.md` 登记；⑤ 锚点测试夹具从「真实文档」改成 `tmp_path` 现场造。**规模**：文档 87 → 24 份、链接 413 → 355 条、声明 352 → 224 处 |
| `__version__` | ✅ 已 bump 到 `0.120.5`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.120.5`（annotated；tag 对象 `baa3727` → commit `1885041`；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

### 本轮：V0.120.4（2026-11-04 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **首页 hero 右侧新增「综合评估」结论块** —— 用户报「首页没有显示综合评估指数和说明」：首页此前**一个评分都没有**（hero 只有金价/时效/AI 三个 chip，8 张场景卡是纯导航磁贴，贵金属三卡显示的是**价格涨跌幅**不是评分），而 hero **右半边（约 600px）一直空着**。⇒ hero 改两栏，右栏放结论块：大数字（综合趋势评估指数 0-100）+ 等级徽章 + 一句话说明（含加权公式）+ **4 面分数条**（技术/宏观/消息/资金流 + 生效权重 + 方向箭头）+ **各面因子明细**（默认折叠，每面按 \|contribution\| 取前 3）+ 脚注「口径：纽约金 COMEX · 快照 HH:MM」。⚡ **零新增网络请求**：`home.js` 早就在拉 `/api/v1/market/gold/trend`（只用了 `points[].close`），**`response.index` 整块已经在手只是没用**。🎯 口径钉死 `target=ny`（与趋势页「实时评估摘要」同源；趋势页 synthesis-card 用 `etf`，两个数字不打架）。🐛 顺带修 i18n 静默失效：`home.js` 的 `t()` 读 `window.PM_I18N.t`，但 `i18n.js` 导出的是 **`window.I18n`** ⇒ 首页 JS 拼的文案**一直回退中文**（en-US 下 `纽约金 XAU` 不翻译）⇒ 改读 `window.I18n.t` + 三卡抽函数 + `i18n:change` 重绘。🧪 新门禁 `_verify_home_verdict.mjs`（55 条断言）+ **4 组反向验证**（首轮反向验证抓出门禁自身的漏洞：公式权重没被断言到 ⇒ 已补）。详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `__version__` | ✅ 已 bump 到 `0.120.4`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.120.4`（annotated；tag 对象 `bc71b643` → commit `8317136e`；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

### 本轮：V0.120.3（2026-11-03 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **修 `/ask` 回复不可读** —— 用户报「对话给出的格式 不方便阅读」，原文含 `]<]minimax[>[<invoke` 与 `{"name":"get_market_data",…}`：**这不是排版丑，是上游把原生 tool-call 协议当正文吐了出来**。4 层根因：①**请求侧缺 assistant(tool_use) 回合**（Anthropic 协议要求配对；原实现只 append 了 `user(tool_result)` ⇒ 上游收到畸形会话；**直连 A/B：缺 ⇒ HTTP 400，补 ⇒ HTTP 200 + 完整 Markdown**；同步 + SSE 两处都补，多个 tool_result 必须在**同一条** user 消息里）；②**库里已有 10 条污染行** ⇒ 读时清洗（新 `src/app/utils/protocol_strip.py`；历史 + 新行同时生效、**不写生产库不用迁移**；⚠️ 只清洗 assistant —— tool 消息正文本身就是 JSON，清洗会毁掉工具数据）；③**工具层真缺陷**（`get_user_portfolio` 调错类：`equity_curve`/`performance` 在 `PortfolioAnalyticsService` 上不在 `PositionService` 上 ⇒ 线上 100% 报错；`get_scoring_summary` 强制要 from/to ⇒ 模型漏参就报错 ⇒ 改缺省「近 30 天」+ 报告实际区间；system prompt 加规则 9「今天是几号」）；④**正文为空无兜底** ⇒ 加安全网（整轮无正文 ⇒ 补一次不带工具的调用强制作答，纯文本传递零协议风险）。**历史回放同样修**（`_to_claude_messages` 按回合重建 tool_use/tool_result，1:1 用原生块、多 tool 退化成纯文本）。**教训**：「桩藏住被替换的调用方」第 3 次踩 ⇒ 通用解法：用 `ast` 把「代码调的方法」与「**真实类**的方法集」对账，不依赖桩。详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `__version__` | ✅ 已 bump 到 `0.120.3`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.120.3`（annotated；tag 对象 `fea0084c` → commit `8626e8e4`；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

### 本轮：V0.120.2（2026-11-02 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **修 `/ask` 页「加载对话失败：Internal Server Error」** —— `ai_messages.tool_input` 列存的是 **JSON 字符串**（`json.dumps(...)`），而 `AIMessageOut.tool_input` 对外声明是 **dict**；`from_attributes=True` 把原始字符串直接喂给 dict 校验 ⇒ `ValidationError` ⇒ **整个对话 500**（对话详情一次性返回全部消息，**一条坏消息 = 整个对话打不开**）。修法：在 schema 边界加 `mode="before"` 解码器（**落库侧是对的，错的是接口边界没解码** —— 与 `SnapshotOut.macro_detail` 完全同类，照抄它）；损坏 JSON ⇒ 置 `None` + log warning，**不兜底为 `{}`**。受影响两条路径：`GET /conversations/{id}` + 同步 `POST /messages`（前端 SSE 降级时的回退路径）；SSE 流式路径不受影响。**此前 2007 条测试全绿的原因**：mock 的 tool_use 入参是**空 dict `{}`** ⇒ `if tool_input else None` 判成 falsy ⇒ 落库 NULL ⇒ 校验不炸 —— **空入参把真缺陷藏住了**。详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `__version__` | ✅ 已 bump 到 `0.120.2`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.120.2`（annotated；tag 对象 `3f8420b1` → commit `23c7bda3`；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

### 本轮：V0.120.1（2026-10-31 发版）

| 项 | 状态 |
|---|---|
| 内容 | ✅ **拆掉资金流观测网格测试的时间炸弹** —— `_collect_etf` / `_collect_us_liquidity` / `_collect_cn_margin` 接受可选 `today` 并透传给 `week_end_days` / `fetch_us_net_liquidity_monthly`；**生产路径全部不传 ⇒ `None` → 系统日期，行为与修复前逐字相同**。测试加 `FIXED_TODAY = date(2026,10,28)` 并显式传参。起因：V0.120.0 的两个用例把「今天是 10-28」只写进注释，时钟到 10-31（周六）起锚点从 10-23 跳到 10-30 ⇒ **永久变红**（CI 在 10-29 是绿的），另有 2 条月频用例将在 11-01 变红。详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `__version__` | ✅ 已 bump 到 `0.120.1`（4 处同步：`__init__.py` / `pyproject.toml` / `uv.lock` / `sw.js`） |
| git tag | ✅ `v0.120.1`（annotated；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

### 本轮：V0.120.0（2026-10-29 发版；跑批实测在 2026-10-28）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 新增**第 4 个评分面「资金流面」**（6 因子 = 周 3 / 月 3：CFTC 黄金投机净多占 OI 18% / CFTC 净多 4 周变化 14% / 黄金 ETF 4 周累计净申赎 22%（**上交所官方份额**，非重建）/ 美元净流动性 4 周变化 14% / A 股融资余额月环比 16%（**负号口径**）/ M1−M2 剪刀差 16%（**负号口径**））；综合指数权重 30/40/30 → **25/35/25/15**；滚动分位**按观测节奏取窗**（周频 728 日 / 月频 1826 日）；历史回填 **482 行**（发版当天快照；每日调度续增），6 个因子全部走滚动分位；`MoneyFlowIndexOut.score` 可空（本轮无**真实观测** ⇒ 整面剔除而非记 0 分）；`LEGACY_COMBINE_3_DEFAULTS` 迁移守卫（3 键默认直落新默认 / 3 键自定义按比例缩放）；**前端口径收口** 6 处（前端原写「消息面按中性 50 参与评估（占 30% 权重）」，与后端 V0.100 起「`news_score=None` ⇒ 整面剔除」矛盾 ⇒ 改为「不参与综合指数（配置权重已剔除，其余面按有效面归一化）」，并新增 `index.face_weights_nominal` 让前端不再自己重算配置权重）；**i18n 门禁盲区**修掉（`T('key')` 本地包装器形式此前扫不到 ⇒ `syn.*` / `nsw.*` / `scoring.*` / `decision.*` 四个命名空间零覆盖 ⇒ 严格扫描 309 → **492** key）；**浏览器门禁时序竞态**修掉（结论卡 / 决策拆解各自另发 fetch，冷缓存下门禁读到空卡片 ⇒ 假红 12 条 ⇒ 改为显式等渲染完成 + 判据换成页面自己那份 payload）；**观测节奏缺陷**修掉（**3 个**因子声明的 cadence 与实际落表频率不符 ⇒ 同一周/同一月被反复写进滚动分位窗口、阈值被压平 ⇒ 周频锚 **ISO 周末** / 月频只取**已过完的月**，实时采集 + 历史回填 + 静态标定三处共用同一锚点函数，换网格时用 `--reset` 可复现重建；其中 `us_liq_net` 是「4 周变化」因子，按周采样会**重叠 3/4** ⇒ 有效样本只剩 1/4，`min_samples` 达标是假象）；**快照两列铺路**（`daily_snapshots` 加 `flow_index` / `flow_detail`）—— 回测网格今天**不动**（没有历史快照，加了会算出 0 行），但历史**从本版起开始攒**，约 1 年后方可进网格 |
| `__version__` | ✅ 已 bump 到 `0.120.0`（4 处同步） |
| git tag | ✅ `v0.120.0`（annotated；tag 对象 `73310b60` → commit `db6e2e40`；已推送，`ls-remote` 两行分别是 tag 对象与 commit） |

> 起因是**用户诉求**：「制定计划，按照资金流动流向各种市场来判断，作为一个资金流面，什么建议」
> 追加：「我们关注的是近期的资金数据，进行周 和月的关键因子。」
>
> 三处已**逐项拍板**：① 资金流面权重 = **15%**（tech 25 / macro 35 / news 25 / flow 15）；
> ② 中国两个因子取**机会成本负号口径**（值越高越利空黄金）；
> ③ 黄金 ETF 因子用 **4 周累计净申赎**（单周信噪比 ≈ 1 不可用）。
>
> 顺带修了 8 处既有缺陷：
> ① `is_dynamic_active` 靠「阈值 ≠ hardcode」反推动态 ⇒ 滚动分位与静态带**逐位相同**
> 时误报（实测 `cn_money_gap`）⇒ 改为计算器**显式记录**滚动集（`rolling_keys`）；
> ② 建表迁移 `m1n2o3p4q5r6` 漏 `primary_key=True` ⇒ 每条 ORM insert 报
> `NOT NULL constraint failed` ⇒ 补迁移 `n2o3p4q5r6a1` 重建表；
> ③ `trend.py` 丢弃分支把「消息面 pending」与「资金流面不可用」混成一句 ⇒ 拆成两句；
> ④ 前端 6 处仍在说「消息面按中性 50 参与评估（占 30% 权重）」的旧话（与后端 V0.100 起
> 的整面剔除矛盾）⇒ 改成「不参与综合指数（配置权重已剔除）」，并新增
> `face_weights_nominal` 让前端不再自己重算配置权重；
> ⑤ i18n 门禁正则只认 `I18n.t(` / `tr(` 两种形式 ⇒ `T(` 本地包装器扫不到 ⇒
> `syn.*` / `nsw.*` / `scoring.*` / `decision.*` 四个命名空间**从未进过门禁视野**
> ⇒ 补 `T(` 正则后严格扫描 309 → **492** key（反向验证：改 zh-TW 一个键 ⇒ 门禁立刻变红）；
> ⑥ 浏览器门禁 D2 段在**服务器刚重启、`served_cache` 冷**时假红（12 条「渲染 0 个面」）——
> 根因是门禁只等到了趋势页主体就断言，而结论卡 / 决策拆解**各自另发一个 fetch** ⇒
> 改为显式等渲染完成 + 判据换成页面自己那份 payload（反向验证：删掉 `FACES` 里的
> `flow` 面 ⇒ 9 条转红）；
> ⑦ **3 个因子的观测节奏与声明的 cadence 不符**（`gold_etf_flow` 声明周频，
> `cn_margin_flow` / `us_liq_net` 声明月频，观测日却随「最新数据」逐日推进）⇒ 每日 07:00 调度会把
> **同一周/同一月**反复写进滚动分位窗口（同一周值重复约 5 次 / 同月值重复约 21 次），
> 阈值被压平、样本数虚高；且「月内至今」与历史行的「月末 vs 月末」**不是同一个量** ⇒
> 修法是**按观测节奏锚定采样网格**（周频锚 ISO 周的最后一个交易日 / 月频只取已过完的月），
> 实时采集 / 历史回填 / 静态标定三处**共用同一个锚点函数**，并补 `delete_factor` +
> `--reset` 让换网格后能可复现地重建（旧网格的行不会被新网格的 upsert 覆盖 ⇒
> 两张网格会并存）。
> ⚠️ `us_liq_net` 还多一层：它的值本身是「**4 周变化**」⇒ 按周采样时相邻两次观测
> **重叠 3/4** ⇒ 名义 60 个月的位置里塞了 260 行高度重叠的样本，**有效样本只剩 1/4**
> ⇒ `min_samples` 达标是**假象**（样本数骗了自己）。改锚到月末后回到 60 行。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md §4.4](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)；
> ⑧ **非默认语言下结论卡锁死在简体**（浏览器门禁抓出）：结论卡是 `innerHTML` 拼的
> （**无 `data-i18n` 标记** ⇒ `i18n.js` 的 `apply()` 扫不到），
> 而非默认语言的字典是**动态 `<script>` 异步加载**，
> 且 `init()` 解析完语言后**从不广播 `i18n:change`**（只有手动切语言才广播）
> ⇒ 组件抢在字典之前渲染完就**永久停在默认语言**（实测：字典延迟 4s ⇒ 标题永远是简体）。
> 修法：`init()` 在**非默认语言**时广播 `i18n:change` + 暴露 `window.I18n.ready`
> （字典就绪信号）+ `loadLang()` 并发去重 + 字典全局名大小写两种都认
> （`zh-CN.js` 是 `PM_I18N_ZH_CN` 而 `zh-TW.js` 是 `PM_I18N_zh_TW`）；
> `synthesis-card.js` / `news-score-widget.js` **渲染前** `await I18n.ready`；
> 顺带修掉 `weights.html` 的 `update()` 在滑块行没画出来时 `.value` 抛异常 ⇒ **整页脚本中断**。
> 门禁同步加固：G 段等待条件改成「标题非空 **且** `data-lang` 已解析」+ 新增 G2 段做阳性对照。
>
> 另外**实测改掉了一处设计**：黄金 ETF 份额原打算用「成交量 ÷ 换手率」重建，
> 实测发现上交所有官方每日份额接口 ⇒ 重建口径整条废弃（计划里「单周信噪比 ≈ 1 不可用」
> 那个结论建立在错的源上）。

>
> 触发条件是**改了 `static/*.html` + `static/*.js`**（`weights.html` / `trend.html` /
> `silver.html` / `silver.js` / `help.js` / `i18n.js` / `synthesis-card.js` /
> `news-score-widget.js` / 3 个 i18n 字典文件）⇒ 按 V0.100.1 必须 bump `sw.js`
> ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。

### 上一轮：V0.119.0（2026-10-27）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 宏观面 **8 → 11 因子**（+`us_gov_debt` 5% / `cn_gov_debt` 4% / `eu_gov_debt` 3%，旧 8 个按 ×0.88 等比缩放）；符号取「债务↑ = 利多黄金」（debasement 口径）；低频因子新增 `cadence` / `max_lag_days`（日频 4 / 季度 300 / 年度 **1100** 天）避免告警永久亮红灯；`MacroIndexOut.rolling_factors` 让后端自己声明哪些因子可滚动（前端不再硬编码 `f.key !== "cb_gold"`）；`LEGACY_MACRO_8_DEFAULTS` 迁移守卫（8 键默认直落新默认 / 8 键自定义 ×0.88 缩放） |
| `__version__` | ✅ 已 bump 到 `0.119.0`（4 处同步） |
| git tag | ✅ `v0.119.0` |

> 起因是**用户诉求**：「我们需要再宏观因子添加 美国 欧洲 和中国政府这些经济体的政府债务，
> 添加到宏观因子，先制定计划，我们分析它的权重。」
>
> 权重三处已**逐项拍板**：① 符号方向 = 债务↑ 利多黄金（debasement）；
> ② 政府债务组总权重 = **12%**（美 5 / 中 4 / 欧 3），旧 8 个 ×0.88 等比缩放；
> ③ 欧洲口径 = **欧盟 27 国**（`EU27_2020`，不是欧元区 20 国的 89.3）。
>
> 触发条件是**改了 `static/*.html` + `static/*.js`**（`weights.html` / `trend.html` /
> `silver.js` / `help.js` / 3 个 i18n 文件）⇒ 按 V0.100.1 必须 bump `sw.js`
> ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。

### 再再上一轮：V0.118.0（2026-10-25）

| 项 | 状态 |
|---|---|
| 内容 | ✅ 宏观面 5 → 8 因子（+美债 2Y / +10Y-2Y 利差 / +10Y 实际利率）；`dxy`/`vix` 接实时源；**阈值滚动分位首次生效**（回填 252 个交易日历史）；顺带修掉「回测启用宏观内部权重永远 0 行」这个 V0.118.0 之前就存在的缺陷，以及「滚动分位方向对 6 个负相关因子整个反了」这个 V0.79.0 起休眠、随回填暴露的缺陷 |
| `__version__` | ✅ 已 bump 到 `0.118.0`（4 处同步） |
| git tag | ✅ `v0.118.0` |

> 起因是**用户诉求**：「宏观面的选定参数需要进行调整，添加 2Y 的美国国债收益率，
> 再考虑添加一下其他的决定因子或者调整」。
>
> 触发条件是**改了 `static/*.html` + `static/*.js`**
> （`weights.html` / `backtest.html` / `help.js` / 3 个 i18n 文件）
> ⇒ 按 V0.100.1 必须 bump `sw.js` ⇒ 应用代码变了 ⇒ 不能留在 `[Unreleased]`。
> 详见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)。
>
> ⚠️ **版本号从 0.116.4 直接跳到 0.118.0**：`V0.117.0` 是**规划文档**
> （`planning · 未实施`，见 [releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)），
> 一行代码都没有 ⇒ 不是一次发版 ⇒ 版本号不占用。

---

## 四、2026-10-24 这一轮修掉的（都是实测出来的，不是在读代码猜的）

### 4.1 CHANGELOG 的版本归属曾经是乱的

改之前实测到 4 个问题：

| 问题 | 证据（改前的 CHANGELOG 实测） |
|---|---|
| `## [V0.105.0]` 出现两次，第一次是**空壳**（只有 header + `---`，31 字） | 全文 35 段 / 32 个唯一版本号；V0.105.0 段在 line 767 与 771 |
| `## [V0.104.0]` 出现两次，**第一次那段（line 801-845，4809 字）里混装着 5 个别的版本** —— V0.102.0（今日要闻 readhub，line 805）/ V0.103.0（我的收藏，line 815）/ V0.100.1（SW 缓存击穿，line 827）/ V0.100.2（Top 5→20，line 831）/ V0.103.1（subnav 一致性，line 835） | 逐行读原文确认；真正的 V0.104.0 在 line 872 另起一段 |
| V0.100.0 的段被拆成两半：主体（`### Added`/`Changed`/`Fixed`）在 line 846-868，**它的 `### Discipline`（line 900-904）+ `[详情]` 链接（line 906）被甩到了第二个 V0.104.0 段之后**，中间没有任何 `## [V0.100.0]` header —— 读者只会当成 V0.104.0 的内容 | 改前文件共 1154 行，line 910 就是 `## [V0.99.0]` |
| 顺序错乱：V0.100.0 夹在两个 V0.104.0 之间；V0.107.0 排在 V0.107.1 前面 | — |

**后果**：查发版史会**查错版本** —— 「今日要闻」那段真实交付挂在 V0.104.0 名下，
而 V0.104.0 真正的内容（日期分页）在另一处。

**修法**：把 5 段内容**按原文逐字切出来**（行号切片，不是重新誊写），重新拼成严格降序；
补上此前缺失的 V0.103.1 / V0.103.0 / V0.102.0 / V0.101.0 / V0.100.2 / V0.100.1 六段；
V0.101 / V0.102 两段加了显式说明 —— **它们从未 bump 过版本号**，
只是 commit message 里的功能批次标签，代码已随 V0.103.0 上线。

**内容保全已验证**：改前改后做全文行多重集比对，
**只有 2 行消失** —— 就是那两个重复的 header（`## [V0.105.0]` 与 `## [V0.104.0]`
各从 2 份变 1 份）。新增 32 行 = 29 行包装文字（`---` / `###` / `##` / 标题 / 说明 /
`[详情]` 链接）+ **3 行 V0.101.0 的内容 bullet**（Python 3.13 迁移收口；
那 3 个 commit `21f9fc5` / `a20d881` / `84a0f34` 已核验存在且 subject 对得上）。
**被搬运的正文一个字符都没动** —— 没有任何一条 bullet 出现「多了一份」或「少了一份」。

### 4.2 git tag 停在 v0.84.0，落后 40 个版本号

改之前最新 tag 是 `v0.84.0`（2026-10-10），`git describe` 显示 `v0.84.0-204-g638946f`
（`v0.84.0..HEAD` 实测 204 个 commit）。

**本地补打了 46 个 tag**（原有 54 → 现共 100）：

| 来源 | 个数 | 说明 |
|---|---|---|
| `__version__` bump 史里 v0.85.0 ~ v0.116.0 | 40 | 主依据 |
| 从未 bump `__version__` 的版本 | 6 | v0.92.1 / v0.93.0 / v0.94.0 / v0.95.0 / v0.95.1 / v0.97.2-hotfix，按 commit message 逐个定位 |

版本 → commit 的推导依据是 **`__version__` 的 bump 史**：
每个发版点必然 bump 一次版本号，所以 `git log -p` 里 `+__version__ = "X.Y.Z"` 那一行
所属的 commit **就是**发版点。这比在 commit message 里 grep 版本号可靠 ——
后者会撞上「功能批次标签」（V0.101 / V0.102 从未 bump 过版本号，grep 会把它们错认成发版点）。

现在：`git describe --tags` → `v0.118.1-<N>-g<sha>`，tag 总数 106（本地 = 远端）。
（`-5-gd1aff31` 是**在 `d1aff31` 这个 commit 处实测**的快照值 ——
`git describe` 的计数每加一个 commit 就 +1，所以别把它当常量，直接跑命令看当前值。）

> ✅ **tag 已全部推送到 GitHub**（2026-10-24）：远端 100 = 本地 100。
>
> 📌 **实际推了 48 个，不是 46 个** —— 本地比远端多 48 个 tag，
> 但只有 46 个是本轮新建的；另外 **2 个（`v0.83.0` / `v0.83.1`）是原作者
> 2026-10-10 就建好、但一直忘了推的**（远端原先从 v0.83.2 起才有）。
> 也就是说：**本地原有 54 个里，原先只有 52 个在 GitHub 上** ——
> 这个差值比「本轮补打几个」更容易让人以为推漏了，其实是没推过。
> 推之前逐个核过：48 个 tag 指向的 commit **全部是 `origin/main` 的祖先**，
> 不会在 GitHub 上留悬空 tag。
>
> ⚠️ **历史 tag 的两处不一致保持原样，没追溯改写**：
>
> | 现象 | 涉及 tag | 为什么不动 |
> |---|---|---|
> | tag 指向的 commit **不是** `__version__` bump commit | v0.74.0 / v0.75.1 / v0.78.2 / v0.79.0（4 个） | 原作者 tag 的是「发布链路修复」commit（docker 镜像按 uv.lock 还原 / 补声明 bcrypt / 修 setup-uv 的 ref / docs 发版说明），那些 commit 自己没动 `__version__`。改写它们 = 篡改历史 |
> | **lightweight** tag（无 tag 对象、无 message） | v0.51.0 / v0.51.1 / v0.64.0 / v0.65.0 / v0.66.0 / v0.82.0（6 个） | 早期约定与后续不一致。**本轮补打的 46 个全是 annotated**（94 annotated / 6 lightweight） |

### 4.3 新增 `scripts/check_version_sync.py`（9 条断言）

覆盖之前没人管的 4 处版本同步 + CHANGELOG 顺序 + 本文档自身：

| 断言 | 之前有谁管 |
|---|---|
| `pyproject.toml` == `__version__` | ❌ 无 |
| `uv.lock` == `__version__` | ❌ 无（CI 的 `uv sync --frozen` 只在 CI 跑，本地全绿） |
| `sw.js VERSION` == `__version__` | ✅ `check_pwa_assets.py` |
| CHANGELOG 最新版本段 == 应用版本 | ❌ 无 |
| **CHANGELOG 版本段严格降序、无重复** | ❌ 无（**这条正是抓出 4.1 全部问题的判据**） |
| 当前版本有 release notes | ❌ 无 |
| 当前版本在 `index.md` 登记 | ⚠️ `check_links.py` 反向覆盖（note→index） |
| **本文档声明的基线版本 == 应用版本** | ❌ 无（见下） |

**最后一条为什么重要**：本文档是「当前是哪个版本」的单一真源，**发版后必然过期**。
过期而不报红 = 文档开始撒谎 —— 那比没有文档更坏。所以把它纳入门禁：
发版时忘了更新本文档，`check_version_sync.py` 立刻变红。

**解析方式刻意抗干扰**：`__version__` 用 `ast` 解析（注释和文档串里的假值骗不过去）、
`pyproject.toml` / `uv.lock` 用 `tomllib`（`uv.lock` 里几十个包各带一个 `version`，
正则会抓错块）、只有 `sw.js` 才用正则。

**9 条断言全部做过反向验证**（注入故障 → 必须变红）：
`scripts/_reverse_check_version_sync.py`，**11 个用例全绿**。
验证过程中抓出**门禁自己的一个假绿**：登记检查原先用裸子串匹配当前版本的 `vX.Y.Z.md`，
把 index.md 里改成 `vX.Y.Z.md.x` 仍然全绿 —— 已改为匹配 markdown **链接目标**。

### 4.4 死链门禁本身有 2 个盲区 —— 顺手补上（`check_links.py`）

补 4.1 的 CHANGELOG 时顺手发现的。**两处盲区都是「缺陷存在但任何门禁都报不出来」**：

| 盲区 | 实测后果 |
|---|---|
| **根 `CHANGELOG.md` 根本不在死链扫描范围内**（只扫 `README.md` + `docs/**`） | CHANGELOG 正文里 4 条「`[详情]`」链接指向**不存在的** release notes（V0.92.1 / V0.93.0 / V0.94.0 / V0.95.1），一直没人管 |
| **link reference definition（`[label]: target`）压根不被检查** —— 内联链接正则抓不到这种写法 | CHANGELOG 底部 5 条坏定义：4 条指向不存在的 release notes + **1 条指向 `https://example.com/compare/v0.99.0...HEAD`**（模板占位 URL，从来不是真链接） |

**修法**：
- `DOC_FILES` 纳入根 `CHANGELOG.md` ⇒ 上面那 4 条内联死链**当场被抓出来**；
- 新增 `REF_DEF_RE` + `_ref_def_targets()`（**跳过 fenced code block** ——
  代码块里的 `[label]: target` 只是示例文字，markdown 不会把它当定义）⇒ 5 条坏定义被抓出来；
- 坏的那 5 条定义已删；4 条指向不存在 notes 的内联 `[详情]` 也已删
  （那 4 个版本的**记录在 CHANGELOG 段里**，段内容本身没动）。

**新能力也做了反向验证**：`scripts/_reverse_check_links_scope.py`，7 个用例全绿，
其中 2 个是**「不该报红」的防误报用例**（代码块里的定义、外部 URL 的定义）。

> 顺带修了门禁代码里 2 处指向**不存在文件** `_calib_links.py` 的注释引用 ——
> 文档里指向不存在的东西，本身也是一种「看起来能用其实没用」。


---

## 五、怎么自己查

```bash
# 当前版本（4 处一起看）
grep __version__ src/app/__init__.py
grep '^version' pyproject.toml
grep -A1 'name = "gold-etf-analyzer"' uv.lock
grep 'const VERSION' static/sw.js

# 一致性门禁（9 条断言）
python3 scripts/check_version_sync.py

# 门禁的反向验证（注入 11 种故障，逐条确认能变红）
python3 scripts/_reverse_check_version_sync.py

# 死链门禁（含根 CHANGELOG.md 与 link reference definition）
python3 scripts/check_links.py
python3 scripts/_reverse_check_links_scope.py   # 7 个用例，含 2 个防误报

# 按版本 checkout
git checkout v0.116.2        # tag 锚点（checkout 后记得 git checkout main 回来）
git describe --tags           # → v0.116.2-<N>-g<sha>（N 是 tag 之后的 commit 数，每次提交 +1）
```

### 推送（**V0.121.3 已推送；下面是同类场景的备用命令**）

```bash
cd /home/surui/gold-etf-analyzer

# 前置条件（两个都要满足）：
#   ① 网络能解析并连上 github.com：getent hosts github.com && curl -sI https://github.com | head -1
#   ② 一枚 **classic PAT**（gh keyring 里那枚 fine-grained 的没有写权限）

export GH_TOKEN='<classic PAT>'      # token 走环境变量 → 不进 argv、不落 remote URL
git -c credential.helper='!gh auth git-credential' push origin main --tags
unset GH_TOKEN

# ✅ 必做：清掉可能被记进 history 的 token
sed -i -e '/ghp_/d' -e '/GH_TOKEN/d' ~/.bash_history
grep -c 'ghp_' ~/.bash_history ~/.gitconfig   # 两个都应为 0

# 推送后核对远端
git ls-remote --tags origin | grep -v '\^{}' | wc -l   # 期望 121（去掉 ^{} 行）
git ls-remote origin refs/heads/main                   # 期望 = 本地 git rev-parse HEAD
```

> ⚠️ `sed` 之前**不要** `cp ~/.bash_history /tmp/x.bak` —— 那会造出第二份 token 副本；
> 要备份就 `shred -u` 掉。

---

## 六、单一真源约定

| 想改「版本号」 | 改哪里 | 还要做什么 |
|---|---|---|
| 应用版本 | `src/app/__init__.py` 的 `__version__` | `pyproject.toml` + `uv.lock`（`uv lock`）+ `static/sw.js` |
| 发版记录 | `CHANGELOG.md` 加一段 | 段要**严格降序**（门禁会查） |
| **还没发版的变更** | `CHANGELOG.md` 的 `## [Unreleased]` 段 | 放在文件头；**不要**新起版本号（应用代码没变就别 bump） |
| 版本细节 | `docs/releases/milestones/m<N>-*.md` | **V0.120.5 起**：逐版 notes 合并进里程碑文档（逐版原文在 git 历史：`git show vX.Y.Z:docs/releases/vX.Y.Z.md`）；在 `docs/releases/index.md` 登记 |
| **当前版本是哪个** | 本文档 | 基线版本要跟着改（门禁会查） |

**唯一真源是 `src/app/__init__.py`** —— 其余 3 处是它的副本，
`/openapi.json` 的 `info.version` 也从那里读。

**改 `static/*.html|js|css` 必须 bump `sw.js` 的 VERSION**（V0.100.1 沉淀的教训），
否则已安装 PWA 的浏览器会一直用旧缓存。

**改了版本号，就一定要同步改本文档的「基线」** —— 门禁会逼你改。
这是刻意的：**单一真源文档必须会过期，而过期的单一真源比没有更坏。**

---

## 相关文档

- [roadmap.md](roadmap.md) — **当前推进计划**（唯一活跃路线，逐条带实测判据）
- [releases/index.md](releases/index.md) — 能力全景索引
- [releases/milestones/m10-home-latest-report-v0.125.md](releases/milestones/m10-home-latest-report-v0.125.md) — 当前里程碑（V0.125 首页研报入口线）
- [releases/milestones/m9-macro-face-evidence-v0.124.md](releases/milestones/m9-macro-face-evidence-v0.124.md) — 上一里程碑（V0.124 宏观面证据复算线）
- [releases/milestones/m8-flow-face-evidence-v0.123.md](releases/milestones/m8-flow-face-evidence-v0.123.md) — 更早里程碑（V0.123 资金流面证据复算线）
- [releases/milestones/m6-truthful-signals-v0.121.md](releases/milestones/m6-truthful-signals-v0.121.md) — V0.121 可信度修复线
- [CHANGELOG.md](../CHANGELOG.md) — 发版史
