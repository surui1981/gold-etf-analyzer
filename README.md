# Gold Price Investment Assistant · 黄金价格投资辅助工具

> 面向**个人黄金投资者**的一站式数据参考平台：汇聚**纽约金 / 上海金 / 黄金ETF** 价格，
> 融合**技术面 · 宏观面 · 消息面 · 资金流面**给出 0-100 量化多空指数，
> 搭配**个人持仓盈亏管理**、**ETF 买卖决策**、**AI 问答**与**每日评估快照历史**
> ——全部数据留在你自己的机器上。

> **目标读者**：用户 + 开发者（首屏）｜ **状态**：活跃 ｜ **最近更新**：2026-12-06

<!-- facts:begin -->
| 项 | 值 | 说明 |
|---|---|---|
| 当前版本 | **V0.130.0** | 发版节点见 [CHANGELOG.md](CHANGELOG.md)；当前状态见 [docs/version-status.md](docs/version-status.md) |
| 静态页 | **23** | 含 1 个 `admin/users.html` 子页 |
| 顶栏场景 | **8** | 首页 / 今日要闻 / 决策 / 持仓 / 情报 / 报告存档 / 配置 / AI 智能分析 |
| 顶栏子页 | **15** | 挂在场景下的二级入口（命令面板 ⌘K / Ctrl+K 可直达） |
| 脚本门禁 | **17** | `scripts/check_*`（`check_*.py` + `check_*.mjs`） |
| CI 跑门禁 | **17** | **全部**都在 CI 里跑（V0.130.0 起；此前 7 道只手动跑） |
| 里程碑 | **16** | `docs/releases/milestones/`，演进脉络 |
| 测试用例 | **2362** | CI 口径（按文件名排除 2 个联网 fetcher 文件） |
| i18n key | **1630/1516/1631** | 简体中文 / 繁體中文 / English 三语字典条目数 |
<!-- facts:end -->

> ⚠️ 上表由 `scripts/check_readme_facts.py` **逐项核对**（版本号 / 用例数 / 门禁数 ……）
> ⇒ 文档里的数字不会再悄悄过期 —— 改了代码却忘改文档，门禁立刻变红。

---

## 快速开始

### 方式一：Docker（推荐）

```bash
docker compose up --build
# 访问 http://127.0.0.1:8888
```

### 方式二：本地 pip

```bash
python -m pip install -e ".[dev]"
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8888
```

### 三个入口

| 入口 | 地址 | 适合 |
|---|---|---|
| **场景化首页** | `http://127.0.0.1:8888/home` | 每天打开看结论（9 张板块卡 + 研判结论块） |
| **趋势追踪（主入口）** | `http://127.0.0.1:8888/` | 深度分析（综合指数 + 四面拆解 + 因子明细 + K 线） |
| **API 文档** | `http://127.0.0.1:8888/docs` | 开发者 |

> 公开部署（HTTPS + Nginx + 域名）见 [docs/deployment.md](docs/deployment.md)。

---

## 页面地图（8 个场景 · 15 个子页）

| 场景 | 子页 | URL | 一句话 |
|------|------|-----|--------|
| **首页** | 首页 | `/home` | 结论块 + 贵金属三卡 + 9 张板块卡 |
| **今日要闻** | 今日要闻 | `/headlines` | 4 源容灾 · 按日聚合 + 5 类筛选 + 收藏 |
| **决策** | 趋势追踪 | `/static/trend.html` | **主入口**：综合研判 + 内嵌打分器 + 四面拆解 + K 线 |
| | 打分汇总 | `/scoring` | 历史打分 + 命中分析（T+0/1/3/5 + **基准对照**） |
| | 参数回测 | `/static/backtest.html` | 权重网格 × 阈值带扫描 |
| | 研判复盘 | `/review` | 历史打分 vs 金价对齐 + 校准曲线 |
| | 金价区间 | `/price-forecast` | 未来 20 交易日**区间**（扇形导航线 + 实测覆盖率）—— ⚠ **不预测涨跌** |
| | **形态拟合** | `/crisis-fit` | 危机周期**历史形态参照**（外推 30 个月）—— ⚠ **不是预测** |
| **持仓** | 持仓与决策 | `/portfolio` | 实时盈亏 + 买卖建议（带理由明细） |
| | 交易历史 | `/trades` | 多账本筛选 + 已实现盈亏 + CSV 导出 |
| **情报** | 消息面评估 | `/news` | 每日 3 次打分（越晚权重越高） |
| | 央行购金 | `/central-bank` | 全球季度净购金（吨）+ Top 榜 |
| | 白银追踪 | `/static/silver.html` | 白银 ETF / NY 银 / SGE 上海银 + 升贴水表 |
| | 我的收藏 | `/favorites` | 要闻收藏 / 永久存储 / 档案管理 |
| **报告存档** | 报告存档 | `/report-archive` | 上传 HTML 报告 + 分类检索 |
| **配置** | 权重配置 | `/weights` | 4 面权重 + 技术面组权重 + 宏观因子手动校准 |
| | 通知中心 | `/static/settings.html` | 告警规则 + SMTP/Server酱 + PWA/Web Push |
| | 数据健康 | `/data-health` | 各源实时性 / 覆盖率 / 降级状态 |
| **AI** | AI 智能分析 | `/ask` | 只读工具问答 + SSE 流式 |

> ⚠ **两个容易混的页面**：`/price-forecast`（区间，**不预测涨跌**）与 `/crisis-fit`
> （形态拟合，**有方向但只是历史参照**）—— 两者方向性相反，别当成同一个东西的两个版本。

---

## 这个项目能干什么

- 📊 **三大市场一屏对比** — 纽约金（COMEX）/ 上海金（Au99.99）/ 黄金 ETF（518880）
- 🎯 **综合趋势评估指数** — 技术 25% × 宏观 35% × 消息面 25% × 资金流 15%，0-100 量化多空，5 档等级
- 📐 **金价区间**（未来 20 个交易日）+ 📉 **形态拟合**（危机周期历史形态，外推 30 个月）
- 🔬 **5 维技术 + 11 因子宏观 + 6 因子资金流**，权重可调
- 📰 **消息面每日 3 次打分** + 🏦 **央行购金监控** + 💼 **个人持仓闭环**
- 🤖 **AI 智能分析**（5 个只读工具 + SSE 流式）+ 🧪 **打分汇总与参数回测**
- 📲 **推送 + PWA + Web Push**（4 类规则 × 4 渠道）+ 🌐 **三语切换** + 🔒 **数据本地化**

> 完整能力清单见 [docs/overview.md](docs/overview.md)。

> **这个项目的一条纪律：诚实优先于好看。**
> 缺数据写「—」而不是 0、拿不到就说「降级中」而不是给个假中性值、
> 没算出来的 `null` 与「算出来是 50」**不同形** —— 见
> [docs/composite-trend-index.md](docs/composite-trend-index.md) §五「口径纪律」的 7 条。

---

## 文档（按目标读者）

| 我想… | 打开 |
|---|---|
| **知道怎么用**（做某个任务的具体步骤） | [docs/user-guide.md](docs/user-guide.md) ⭐ |
| 第一次跑起来 / 配 `.env` | [docs/getting-started.md](docs/getting-started.md) |
| 了解项目能干什么 | [docs/overview.md](docs/overview.md) |
| 弄懂综合指数怎么算出来的 | [docs/composite-trend-index.md](docs/composite-trend-index.md) |
| 弄懂金价区间怎么算的 | [docs/price-forecast.md](docs/price-forecast.md) |
| 弄懂形态拟合怎么算的 | [docs/crisis-cycle-fit.md](docs/crisis-cycle-fit.md) |
| 改代码 / 加功能 | [docs/development.md](docs/development.md) |
| 部署 / 升级 / 排查线上 | [docs/deployment.md](docs/deployment.md) |
| 模块划分与数据源 | [docs/architecture.md](docs/architecture.md) |
| 查接口字段与返回结构 | [docs/api-reference.md](docs/api-reference.md) |
| 调参数 / 加新参数 | [docs/parameter-evaluation.md](docs/parameter-evaluation.md) |
| 知道下一步要做什么 | [docs/roadmap.md](docs/roadmap.md) ← **唯一活跃路线** |
| 知道「哪个能力是哪个版本加的」 | [docs/releases/index.md](docs/releases/index.md) |
| 知道「当前到底是哪个版本」 | [docs/version-status.md](docs/version-status.md) |
| 看演进脉络（为什么当初这么做） | [docs/releases/milestones/](docs/releases/milestones/) |
| **全部文档的导航** | [docs/README.md](docs/README.md) ⭐ |

---

## 开发与测试

```bash
python -m pytest -q --tb=short -p no:cacheprovider \
  --ignore=tests/test_services/test_irfcl_fetcher.py \
  --ignore=tests/test_services/test_h15_fetcher.py
ruff check src tests && ruff format --check src tests
```

**17 道脚本门禁**（`scripts/check_*`）：静态页/端点声明对账 · 死链与锚点 · 版本 4 处同步 ·
SW 缓存与 PWA 资产 · 三语 key 覆盖 · 依赖声明 · **README 派生事实** · 前端渲染行为 ·
**schema 漂移**（ORM ↔ 真实库逐列对账）· 路由双向验证 · 时效接线一致性 · 4 道**浏览器**门禁
（状态条 / 健康摘要 chip / 决策可解释性）…… **全部 17 道都在 CI 里跑**（V0.130.0 起）。
完整清单见 [docs/development.md](docs/development.md)。

> ⚠ **前端没有构建步骤** —— JS 写错不会被编译期拦截，却会让整页脚本失效。
> 改完 `static/*.html` / `static/*.js` 务必跑 `check_static_js.py`，
> 且**必须 bump `static/sw.js` 的 `VERSION`**（`/static/` 走 cache-first，
> SW 字节未变就不重装 ⇒ 用户会看到「HTML 新 + JS 旧」的错配）。

---

## 技术栈（速览）

后端 Python 3.13+ / FastAPI / Pydantic v2 / SQLAlchemy(async) / Alembic ·
存储 SQLite（默认，WAL）或 MySQL 8（生产）· 数据源 AKShare · WGC · Yahoo · FRED · CFTC ·
上交所 · Eurostat · readhub 链 · 前端纯静态 HTML + Chart.js（**无构建步骤**）·
缓存服务端 served cache + SW 双 cache · 部署 Docker 多阶段 或 systemd 直跑。

> 完整架构、数据源总表与降级策略见 [docs/architecture.md](docs/architecture.md)。

---

## 许可

个人研究项目，无对外许可证。所有数据源版权归原机构
（AKShare / WGC / FRED / CFTC / 上交所 / Eurostat / readhub）所有。
