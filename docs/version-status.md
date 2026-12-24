# 应用版本状态（单一真源）

> **基线：V0.131.0** ｜ **最近更新**：2026-12-25 ｜ **状态**：代码一致，**服务待重启**（运行中 = `0.129.1`）**
>
> 这份文档回答一个问题：**「这个应用现在到底是哪个版本？」**
> 答案散落在 6 个地方（4 处代码版本号 + CHANGELOG + git tag + release notes），
> 历史上它们互相矛盾过。本文档把结论收在一处，并把每个结论的**验证方式**写出来 ——
> 你可以自己跑命令复核，不必相信本文。

## 一句话结论

**当前版本 = 0.131.0**，代码里 4 处版本号完全一致（`__init__.py` / `pyproject.toml` / `uv.lock` / `static/sw.js`），
但**运行中的 8888 服务仍报 `0.129.1`**（本版**只改 `docs/`** ⇒ 不重启也无功能影响） ⇒ **服务待重启**。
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
| 运行时真源 | [src/app/__init__.py](../src/app/__init__.py) `__version__` | `0.131.0` | FastAPI `version=` → `/openapi.json` 的 `info.version` |
| 包元数据 | [pyproject.toml](../pyproject.toml) `[project].version` | `0.131.0` | `pip` / `uv` 装包 |
| 锁文件 | [uv.lock](../uv.lock) `package.gold-etf-analyzer` | `0.131.0` | `uv sync --frozen`（CI） |
| PWA 缓存 | [static/sw.js](../static/sw.js) `const VERSION` | `v0.131.0` | Service Worker 缓存名 `gold-shell-*` / `gold-runtime-*` |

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

### 当前推送状态

| 项 | 值 |
|---|---|
| 远端 `refs/heads/main` | **本地 HEAD**（一致才叫「已推送」）—— 用下面第一条命令自己核对 |
| 最近打的 tag | `v0.131.0`（本版） |
| 推送方式 | **SSH**（`git@github.com:surui1981/gold-etf-analyzer.git`）⇒ 无需 token |
| 判据 | **远端回读**（`git ls-remote`），**不是** `git push \| tail` 的退出码（恒 0，失败会伪装成成功） |

```bash
# 核对「代码 = 远端」：两行应完全相同
git ls-remote origin refs/heads/main
git rev-parse HEAD

# 核对 tag 数：远端与本地应一致
git ls-remote --tags origin | grep -vc '\^{}'
git tag | wc -l
```

> ⚠ **本文档不写死 SHA** —— 写死就等于下一次提交立刻过期
> （同 memory「写死的页面数字会腐化」：memory `ui-hardcoded-number-rotates`）。
> ⇒ **给命令，不给结论**；结论由上面的命令现算。
>
> 逐版本的**推送记录**已从本文档移除（⇒ 见 [§三 版本索引](#三版本索引简明) 与
> [CHANGELOG.md](../CHANGELOG.md)）；本节只保留**当前**状态与**自查方法**。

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

## 三、版本索引（简明）

> **逐版本的详细记录**见 [CHANGELOG.md](../CHANGELOG.md)（69 段，根目录）；
> **按主题的技术演进**（根因 / 修法 / 验证 / 教训）见 [releases/milestones/](releases/milestones/)（16 份）。
> 本表只回答「哪个版本做了什么」——**一行一版**。

| 版本 | 日期 | 内容 | 里程碑 |
|---|---|---|---|
| V0.131.0 | 2026-12-25 | 文档瘦身：删逐版本重复记录，保留技术演进与路线 | [M15](releases/milestones/m15-engineering-p1-v0.130.md) |
| V0.130.1 | 2026-12-22 | 修迁移链的 4 个 bug + drift 门禁补「默认值」这一维 | [M15](releases/milestones/m15-engineering-p1-v0.130.md) |
| V0.130.0 | 2026-12-18 | 工程化 P1 门禁可信：7 道「只存在不跑」的门禁全部接进 CI | [M15](releases/milestones/m15-engineering-p1-v0.130.md) |
| V0.129.1 | 2026-12-16 | 生产库收敛：MySQL 的 users 表定向 ALTER + 注册端点关闭 | [M14](releases/milestones/m14-engineering-p0-v0.129.md) |
| V0.129.0 | 2026-12-15 | 工程化 P0 止血：users 表收敛 + /auth/me 500 修复 + schema 漂移门禁 | [M14](releases/milestones/m14-engineering-p0-v0.129.md) |
| V0.128.8 | 2026-12-10 | 文档批次：部署 runbook 按实际生产重排 + 工程化现状审计与改进计划 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.7 | 2026-12-06 | 移动端汉堡抽屉改成「场景 → 子页」分组 —— 15 个子页在手机上终于发现得了 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.6 | 2026-12-06 | 文档整合：README 瘦身为用户门面 + 新建按任务的使用指南 + 派生事实门禁 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.5 | 2026-11-26 | 资金流跟踪三项改进：贴边显式化 / 月度滞后收紧 / 命中率基准对照 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.4 | 2026-11-24 | 修「scoring 页面的金价数据没有同步更新」—— 价格日历加每日自动刷新 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.3 | 2026-11-20 | 给「形态拟合」加顶 nav「决策」子页入口 —— 它此前只有首页磁贴一个入口 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.2 | 2026-11-19 | 形态拟合的拟合集 = 显式指定的两轮（2000 互联网泡沫 + 2008 房地产危机） | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.1 | 2026-11-19 | 形态拟合的拟合窗口收窄到 2000 年以后 —— 更早的周期移到单独一张参照图 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.128.0 | 2026-11-18 | 经济危机金价拟合曲线 —— 历史形态参照，不是预测 | [M13](releases/milestones/m13-crisis-cycle-fit-v0.128.md) |
| V0.127.1 | 2026-11-12 | 金价区间预测的形状口径 hotfix —— 页面上「短期比正态锥胖多少倍」改为从产物现算，并补上形状的已知失效条件 | [M12](releases/milestones/m12-price-range-forecast-v0.127.md) |
| V0.127.0 | 2026-11-12 | 金价区间预测（未来 20 个交易日）+ 趋势导航线 —— 区间宽度与形状都用 walk-forward 实测过覆盖率，实测值写进页面 | [M12](releases/milestones/m12-price-range-forecast-v0.127.md) |
| V0.126.0 | 2026-11-11 | 生产库从 SQLite 正式切到 MySQL 8.0.46 —— 结构 + 历史数据全迁，停机 30 秒 | [M11](releases/milestones/m11-mysql-production-migration-v0.126.md) |
| V0.125.0 | 2026-11-10 | 首页加一条「今日市场研究报告」入口 —— 只显示最新上传的那一份，点标题直达报告本体 | [M10](releases/milestones/m10-home-latest-report-v0.125.md) |
| V0.124.0 | 2026-11-09 | 宏观面（35% 权重）第一次被真正测过 —— 结论是「它描述当下，不预判未来」⇒ 权重与因子方向一律不动 | [M9](releases/milestones/m9-macro-face-evidence-v0.124.md) |
| V0.123.0 | 2026-11-09 | 资金流面 composite 没有可证明的前瞻力 —— V0.122.0 由「单因子符号」推出的那一步作废 | [M8](releases/milestones/m8-flow-face-evidence-v0.123.md) |
| V0.122.0 | 2026-11-08 | 资金流面「黄金投机净多占 OI」的符号方向反了 —— 越拥挤越利空，不是越拥挤越利多 | [M7](releases/milestones/m7-factor-sign-calibration-v0.122.md) |
| V0.121.4 | 2026-11-07 | 央行购金季度合计此前是把「WGC 全球合计行」+「各国明细行」一起求和 ⇒ 重复计数 | [M6](releases/milestones/m6-truthful-signals-v0.121.md) |
| V0.121.3 | 2026-11-07 | 宽表桶聚合三处各写一份 · 两处漏填「上涨/下跌/方向已知」⇒ API 返回 0 | [M6](releases/milestones/m6-truthful-signals-v0.121.md) |
| V0.121.2 | 2026-11-07 | 诚实性与数据链批次：价格日历不追最新 · 组权重滑块是装饰 · 三页误导性时效调用 · AI token 永远不显示 | [M6](releases/milestones/m6-truthful-signals-v0.121.md) |
| V0.121.1 | 2026-11-06 | 可信度 P0 批次：days 参数此前完全失效 · 上涨天数恒为 0 · 64% 历史行带伪造消息面 50 分 | [M6](releases/milestones/m6-truthful-signals-v0.121.md) |
| V0.121.0 | 2026-11-06 | 门禁自愈批次：3 个浏览器门禁从「坏了 / 假绿」修成「能判红」 | [M6](releases/milestones/m6-truthful-signals-v0.121.md) |
| V0.120.5 | 2026-11-05 | 文档收敛：60 份逐版 release notes → 6 份里程碑文档；6 份重叠规划文档 → 1 份 roadmap.md；5 份分析报告 → 1 … | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.120.4 | 2026-11-04 | 首页 hero 右侧新增「综合评估」结论块（综合趋势评估指数 + 4 面分数条 + 各面因子明细） | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.120.3 | 2026-11-03 | 修 /ask 回复不可读 —— 上游原生 tool-call 协议被当正文吐出 + 工具层真缺陷 + 正文为空无兜底 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.120.2 | 2026-11-02 | 修 /ask 页「加载对话失败：Internal Server Error」—— tool_input 落库是 JSON 字符串，接口边界没解码 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.120.1 | 2026-10-31 | 拆掉资金流观测网格测试的时间炸弹 —— 「今天」改为可注入，不再随系统时钟漂移 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.120.0 | 2026-10-29 | 新增第 4 个评分面「资金流面」—— 按资金流向各种市场判断（周 3 因子 / 月 3 因子） | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.119.0 | 2026-10-27 | 宏观面 8 → 11 因子（+美国/中国/欧洲 政府债务/GDP）+ 低频因子 cadence/max_lag_days | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.118.1 | 2026-10-26 | 宏观因子「末次落库」兜底层 + 手动校准页降级可见 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.118.0 | 2026-10-25 | 宏观面 5 因子 → 8 因子（+2Y / +10Y-2Y 利差 / +10Y 实际利率）+ dxy/vix 接实时源 + 滚动分位回填 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.116.4 | 2026-10-25 | 命令面板「输入决策」落到趋势追踪 —— 场景落地页被第一个子页顶掉了 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.116.3 | 2026-10-25 | 命令面板自动聚焦被 V0.113.0 的无障碍修复顺手打没了 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.116.2 | 2026-10-25 | 3 处静默失效的前端缺陷 | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.116.1 | 2026-10-24 | CI 修绿（ruff lint / ruff format / pytest 三步预存红） | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.116.0 | 2026-10-22 | AI 对话文本格式重做（清洗器 / 移动端裁切 / 排版） | [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| V0.115.0 | 2026-10-22 | 首页贵金属走势区（金价 / 黄金库存 / 央行购金） | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.114.2 | 2026-10-22 | 修点上传没有文件对话框 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.114.1 | 2026-10-22 | 修全站 favicon 404 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.114.0 | 2026-10-22 | 新闻多源容灾 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.113.0 | 2026-10-22 | 移动端可用性 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.112.0 | 2026-10-21 | 命令面板修好 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.111.1 | 2026-10-21 | 导航收敛 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.111.0 | 2026-10-21 | 报告存档 | [M4](releases/milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| V0.110.0 | 2026-10-21 | 宏观因子手动校准 + docs 整理 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.109.2 | 2026-10-20 | 白银页面数据时效透明化（SGE akshare 数据滞后 2 天暴露） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.109.1 | 2026-10-20 | 分类架构改为「内容优先、站名兜底」 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.109.0 | 2026-10-20 | 分类词边界修复 + 发布词精度 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.108.0 | 2026-10-20 | 今日要闻站点黑白名单 + 财经二次加强 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.107.1 | 2026-10-20 | 今日要闻分类聚焦（财经 32→60+ / 科技 33→50+ / 创投 23→35+ / 商业 22→30+）+ fetcher 弃入「其他」+ pag… | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.107.0 | 2026-10-19 | 今日要闻 按天聚合 + 刷新 UX 改进 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.106.2 | 2026-10-19 | 16 静态文件去掉 8888 硬编码（API_BASE 全改同源相对 URL） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.106.1 | 2026-10-19 | home 场景卡同步 topnav 8 scene（hotfix · 不发 docs） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.106.0 | 2026-10-19 | 今日要闻顶 nav 提级 + scheduler 6h→4h 加密 | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.105.0 | 2026-10-19 | headlines 分类筛选（5 类 + 多 switch） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.104.0 | 2026-10-19 | headlines 按日期分页（单日模式 + 日期导航） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.103.1 | 2026-10-19 | 情报 5 子页 subnav 显示不一致（hotfix） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.103.0 | 2026-10-19 | 我的收藏（今日要闻「收藏 / 永久存储 / 档案管理」） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.102.0 | 2026-10-19 | 今日要闻（readhub 财经新闻流） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.101.0 | 2026-10-18 | Python 3.13 迁移收口（C1 / C2 / C3a） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.100.2 | 2026-10-19 | home.html 今日要闻 Top 5 → Top 20（hotfix） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.100.1 | 2026-10-19 | home.html 今日要闻不显示新闻标题（SW 缓存击穿 hotfix） | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.100.0 | 2026-10-18 | 消息面未打分 → 综合指数 pending | [M3](releases/milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| V0.99.0 | 2026-10-18 | 白银数据修复 + SGE 上海银跟踪 + 页面重构 | [M2](releases/milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| V0.97.2 | 2026-10-17 | /ask 页面布局修复（视口感知 + welcome 卡片） | [M2](releases/milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |

### 当前在途

| 项 | 状态 |
|---|---|
| **V0.117.0** | ⚠ **规划中，0% 实施** —— 方向文档见 [M5](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)（标 `planning · 未实施`）。⚠ **它不占版本号**（无 `__version__` bump / 无 CHANGELOG 段 / 无 tag）⇒ 三者都缺席 = 状态自洽 |
| **V0.131.0** | 📋 **下一版（已规划）** —— X1 · 把服务端的**同步阻塞 I/O**（`urllib` / akshare）改成异步 httpx。详见 [engineering-plan.md](engineering-plan.md) §8.2.1 |
| **V0.132.0+** | 📋 P2 常规工程化（mypy / pytest-cov / dependabot / pre-commit / nightly / release workflow / health 探 DB） |

## 四、发版流程本身的演进（2026-10-24 那一轮）

> 这一轮把「**发版流程**」本身修好了（不是业务功能）。
> 详细记录见 [M5 里程碑](releases/milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md)（V0.116.1 段），
> 这里只留**结论与产物**。

| 问题 | 实测证据 | 修法（产物） |
|---|---|---|
| **CHANGELOG 的版本归属是乱的** | `## [V0.105.0]` 出现两次（第一次是空壳）；`## [V0.104.0]` 出现两次（第一次那段 4809 字里**混装着 5 个别的版本**）；V0.100.0 段被拆两半、`### Discipline` 被甩到别处；顺序错乱 | 按原文**逐字切片**重排为严格降序 + 补 6 段缺失。内容保全已验证：改前改后全文行多重集比对**只少 2 行**（那两个重复 header） |
| **git tag 停在 v0.84.0，落后 40 个版本号** | `git describe` = `v0.84.0-204-g638946f` | 补齐全部缺失 tag + **逐个与远端 `ls-remote` 对账** |
| **4 处版本号没人管**（`pyproject.toml` / `uv.lock` / CHANGELOG 顺序 / 本文档基线） | 改了 `pyproject.toml` 忘跑 `uv lock` ⇒ **本地全绿、CI 才炸** | 新增 `scripts/check_version_sync.py`（**9 条断言**）。⚠ 解析刻意抗干扰：`__version__` 用 `ast`、`toml` 用 `tomllib`、只有 `sw.js` 用正则。⚠ **「本文档基线 == 应用版本」这一条最关键**：发版后忘了更新本文档 ⇒ 立刻报红（过期而不报红 = 文档开始撒谎） |
| **死链门禁有 2 个盲区** | ① 根 `CHANGELOG.md` **根本不在扫描范围** ⇒ 正文 4 条 `[详情]` 指向不存在的 release notes，一直没人管 ② **link reference definition**（`[label]: target`）压根不被检查 ⇒ 底部 5 条坏定义（含 1 条指向 `https://example.com/...` 的模板占位 URL） | `DOC_FILES` 纳入根 CHANGELOG + 新增 `REF_DEF_RE`（**跳过 fenced code block** —— 代码块里的定义只是示例文字）· 坏定义与 4 条坏链接已删 |

⚠ **这四条断言/盲区都是「缺陷存在但任何门禁都报不出来」** ——
门禁自身的盲区通常比业务缺陷更难发现，因为**没人会去怀疑一个一直在绿的东西**。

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
