# 能力 × 版本对照表

> **目标读者**：用户 + 开发者（能力全景）｜ **状态**：活跃 ｜ **最近更新**：2026-12-16
>
> **本表用途**：回答"哪个能力在哪个版本落地"，是 [docs/overview.md](../overview.md) §2 的完整版（原表随 overview.md 聚类重组被分离至此）。
>
> **维护原则**：发版时只改本表 + [CHANGELOG.md](../../CHANGELOG.md) + 对应**里程碑文档**的「版本一览」三处；其它文档（如 overview.md "当前产品能力"）不带版本号，不随之变化。
>
> **V0.120.5 起**：60 份逐版 release notes 已合并为**里程碑文档**（见 [milestones/](milestones/)）——
> 本表的「详情」列现在指向**该能力所属里程碑**；逐版原始全文在 git 历史里（`git show <tag>:docs/releases/<文件>`）。
> **V0.121.0 起**新增第 7 份里程碑文档 **M6 · 可信度修复（V0.121）**；**V0.122.0 起**新增第 8 份 **M7 · 因子符号校准（V0.122）**；**V0.123.0 起**新增第 9 份 **M8 · 资金流面证据复算（V0.123）**；**V0.124.0 起**新增第 10 份 **M9 · 宏观面证据复算（V0.124）**；**V0.125.0 起**新增第 11 份 **M10 · 首页研报入口（V0.125）**；**V0.126.0 起**新增第 12 份 **M11 · 生产库切到 MySQL（V0.126）**；**V0.127.0 起**新增第 13 份 **M12 · 金价区间预测与趋势导航线（V0.127）**；**V0.128.0 起**新增第 14 份 **M13 · 经济危机金价拟合曲线（V0.128）**；**V0.129.0 起**新增第 15 份 **M14 · 工程化 P0 止血（V0.129）**；**V0.130.0 起**新增第 16 份 **M15 · 工程化 P1 门禁可信（V0.130）**。

## §1 能力全景（按能力所属类别组织）

### 1.1 评估体系

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 三面评估（技术 30% / 宏观 40% / 消息面 30%）→ **V0.120.0 起为四面**（技术 25 / 宏观 35 / 消息 25 / **资金流 15**） | V0.20 | [CHANGELOG](../../CHANGELOG.md) |
| 趋势评估指数（5 维结构 / 动量 / 支撑 / 动能 / 回撤） | V0.11 | [CHANGELOG](../../CHANGELOG.md) |
| 宏观参考因子（美元 / 美债 10Y·30Y / VIX / 央行购金） | V0.20 | [CHANGELOG](../../CHANGELOG.md) |
| **宏观参考因子 5 → 8 个**（+美债 2Y / +10Y-2Y 利差 / +10Y 实际利率）+ dxy·vix 接实时源 + 滚动分位历史回填 | **V0.118.0** | [v0.118.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| 宏观因子「末次落库」兜底层（源挂时退回真实读数而非 2026-08-28 常量）+ 手动校准页降级/滞后可见 | **V0.118.1** | [v0.118.1.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **宏观参考因子 8 → 11 个**（+美国/中国/欧洲 政府债务/GDP，组权重 12% = 美 5 / 中 4 / 欧 3）+ 低频因子 `cadence`/`max_lag_days` + 后端 `rolling_factors` 清单 | **V0.119.0** | [v0.119.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **第 4 个评分面「资金流面」**（6 因子 = 周 3 / 月 3：CFTC 净多·净多 4 周变化 / 黄金 ETF 4 周累计净申赎 / 美元净流动性 4 周变化 / A 股融资余额月环比 / M1−M2 剪刀差）+ 综合指数权重 30/40/30 → 25/35/25/15 + 滚动分位按观测节奏取窗 + 历史回填 482 行（每日调度续增） | **V0.120.0** | [v0.120.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **资金流面 `cot_gold_net` 符号治本（拥挤度口径）** —— 实测判定「净多占 OI 越高越利多」方向反了（GLD 年内五分位 Q1 前瞻 60 交易日 +6.45% vs Q5 +0.62%）⇒ 符号 `+` → `−`（静态带与滚动分位**两条路同改**）+ 测量方法入库（可复算脚本）+ 2 条不变式测试守住符号 | **V0.122.0** | [m7-factor-sign-calibration-v0.122.md](milestones/m7-factor-sign-calibration-v0.122.md) |
| **资金流面证据复算 + 订正「composite 前瞻主导」的推论** —— 拿**生产打分口径**（0~100 截断分 + 滚动分位带）重测：单因子证据**逐位复现**（+5.835pp / 三段同向）⇒ **符号修复保留不回滚**；但「资金流面 composite 是前瞻指标」**证伪**（现状 × 改号前 × GLD × 518880 四组**三问全不过**）⇒ 资金流面是「当下资金状态」的读数。可复算脚本 `scripts/verify_flow_face.py` + **13 条离线测试**守住分析口径 | **V0.123.0** | [m8-flow-face-evidence-v0.123.md](milestones/m8-flow-face-evidence-v0.123.md) |
| **宏观面历史深度 + 第一次真正的三问复测** —— 生产表从 201 天 / 4 个低频因子近空 → **11 因子 × 5 年 × 日历日 ≈ 2 万行**（point-in-time 重建 + 发布时滞模型：H.15/FRED = 下一个工作日 +1 天、Yahoo = +1 天、低频 = 实测常量）；**16 个读数全部未过三问**（`macro_all`/`macro_daily`/`macro_lowfreq`/`zscore_all` × GLD/518880 × h=60/20）⇒ **宏观面 35% 是「描述当下」的面，不是前瞻指标** ⇒ **权重与因子方向一律不动**。可复算脚本 `scripts/verify_macro_face.py` + 共用管线 `scripts/_evidence_core.py` + **23 条离线测试**（含正/负对照） | **V0.124.0** | [m9-macro-face-evidence-v0.124.md](milestones/m9-macro-face-evidence-v0.124.md) |
| 权重配置页（技术 5 维 + 合成比可调） | V0.20 | [CHANGELOG](../../CHANGELOG.md) |
| 阈值口径统一（4 组 IntEnum）+ 决策 9 档 + 共振反向识别 | **V0.78.0** | [CHANGELOG](../../CHANGELOG.md) |
| 动态化宏观阈值（252 日滚动 90/10 分位 + 24h TTL） | **V0.79.0** | [v0.79.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 技术面组内平均（3 组：trend / overbought / risk） | **V0.79.0** | [v0.79.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 样本阈值分层（总体 ≥10 / 分维度 ≥5） | **V0.79.0** | [v0.79.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 回测权重嵌套扩展（WeightGrid 3 维 × 阈值带） | **V0.79.0** | [v0.79.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 消息面未打分 → 综合指数 pending | **V0.100.0** | [v0.100.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 📋 **跨类：5 处「显示假的」修可信度 + 4 处坏门禁修复**（`days` 失效 / 上涨日数恒 0 / 60% 假消息面 / 回测 1 观测 / 升贴水表两个价）· **规划中，未实施** | 📋 V0.117.0 | [v0.117.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |

### 1.2 决策与持仓

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 个人交易跟踪（开仓 / 加减仓 / 软删除 / CSV） | V0.11 | [CHANGELOG](../../CHANGELOG.md) |
| 购买决策引擎（参数面 × 交易面 → 5 档 + 理由明细） | V0.11 | [CHANGELOG](../../CHANGELOG.md) |
| 仓位推荐（80 / 60 / 40 / 20 / 10%） | V0.20 | [CHANGELOG](../../CHANGELOG.md) |
| 交易闭环（金额↔份数 / 摊薄成本 / 已实现盈亏） | V0.55.0 | [CHANGELOG](../../CHANGELOG.md) |
| ETF 报价口径修正（`etf-quote` 独立端点） | V0.61.0 | [CHANGELOG](../../CHANGELOG.md) |
| 收益曲线（`/portfolio/equity-curve` + 最大回撤） | V0.61.0 | [CHANGELOG](../../CHANGELOG.md) |
| 获利分析（胜率 / 盈亏比 / 平均持仓天数） | V0.61.0 | [CHANGELOG](../../CHANGELOG.md) |
| 收益回放口径修复（行情未覆盖成交归入最后可得交易日） | V0.62.1 | [CHANGELOG](../../CHANGELOG.md) |
| 多账本（accounts 表 + 顶栏切换器 + 默认账户自愈） | V0.62.0 | [CHANGELOG](../../CHANGELOG.md) |
| 交易历史查询页（`/trades` + 多条件 + CSV） | V0.62.0 | [CHANGELOG](../../CHANGELOG.md) |
| 克数持仓（`grams_held` + 份/克切换 + `gram-quote`） | V0.70.0 | [CHANGELOG](../../CHANGELOG.md) |
| 决策可解释性（`ReasonItem` 红绿对照） | V0.54.0 | [CHANGELOG](../../CHANGELOG.md) |
| 决策时间线回放（后端 API） | V0.90.0 | [v0.90.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 共振信号（4 类 + 5 子类 + STRONG_UP 胜率） | V0.70.0 | [CHANGELOG](../../CHANGELOG.md) |

### 1.3 消息面

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 消息面评估页（每日 3 次打分 1:2:3 加权） | V0.65.0 | [CHANGELOG](../../CHANGELOG.md) |
| 12 个研判依据标签 + 复盘批注 | V0.66.0 | [CHANGELOG](../../CHANGELOG.md) |
| 研判复盘与准确率校准（T+1 / T+3 / T+5 + 校准曲线） | V0.66.0 | [CHANGELOG](../../CHANGELOG.md) |
| 首页综合研判结论卡（黄金 / 白银可切换） | V0.75.1 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md)（决策可解释性同期增强） |
| 首页内嵌消息面打分器 | V0.76.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 消息面未打分 → 综合指数 pending chip | V0.100.0 | [v0.100.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| **宏观因子手动校准**（用户录入当日读数覆盖过期常量） | **V0.110.0** | [v0.110.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 今日要闻（readhub 财经新闻流） | **V0.102** | 见 [§1.4.1](#141-今日要闻新闻流)（该产品线逐版本登记） |

### 1.4 多市场（NY / SGE / ETF / 白银 / 央行购金）

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 三市场基础（NY / SGE / ETF） | V0.11 | [CHANGELOG](../../CHANGELOG.md) |
| ETF vs 克价对照 | V0.11 | [CHANGELOG](../../CHANGELOG.md) |
| 多时间框架（60D / 52W / 24M） | V0.64.0 | [CHANGELOG](../../CHANGELOG.md) |
| 评估指数历史曲线（4 条线 + 极值卡） | V0.63.0 | [CHANGELOG](../../CHANGELOG.md) |
| 行情源 provider 配置化（akshare / mock / eastmoney / sina） | V0.59.0 | [CHANGELOG](../../CHANGELOG.md) |
| 行情实时性增强（cache TTL + 4 时点预热） | V0.60.0 | [CHANGELOG](../../CHANGELOG.md) |
| 白银追踪（`/market/silver/*` + `silver.html`） | V0.71.0 | [v0.92.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| Yahoo Silver provider + 自动降级 mock | V0.73.0 N+12 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 央行购金数据化（WGC + 自动调度） | V0.57.0 | [CHANGELOG](../../CHANGELOG.md) |
| 白银 SGE + 3-market 页面重构（升贴水表） | V0.99.0 | [v0.99.0.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| 白银页面数据时效透明化（`data_as_of` + 滞后 chip） | V0.109.2 | [v0.109.2.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 命中分析（scoring 命中分析 Tab + 4 dataset 柱状图） | V0.96.0 | [v0.96.0.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| COMEX 黄金库存日频入库 + 端点（`/market/gold/inventory`） | V0.115.0 | [v0.115.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| 首页贵金属走势区（金价 / 库存 / 央行购金三卡） | V0.115.0 | [v0.115.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |

### 1.4.1 今日要闻（新闻流）

> 本子表是 V0.102 起的一条独立产品线（readhub 财经流），能力密度高、单版本小步快跑，
> 因此**逐版本登记**而非按"首次落地"聚合。

| 能力 | 落地 | 详情 |
|------|------|------|
| 今日要闻新闻流（`news_feed_items` 表 + readhub fetcher） | V0.102.0 | [CHANGELOG](../../CHANGELOG.md) |
| 我的收藏（收藏 / 永久存储 / 档案管理页 + 9 端点） | V0.103.0 | [v0.103.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 按日期分页（单日模式 + 日期导航） | V0.104.0 | [v0.104.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 分类筛选（5 类关键词分类器 + 多 switch 正交叠加） | V0.105.0 | [v0.105.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 提级为顶级场景（独立顶 nav，无 sub-tabs）+ 调度 6h→4h | V0.106.0 | [v0.106.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 按天聚合 + 刷新 UX | V0.107.0 | [v0.107.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 分类聚焦 + 弃入「其他」+ page_size 20→50 | V0.107.1 | [v0.107.1.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 站点黑白名单 + 财经二次加强 | V0.108.0 | [v0.108.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 分类词边界修复 + 发布词精度 | V0.109.0 | [v0.109.0.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 分类架构改为「内容优先、站名兜底」 | V0.109.1 | [v0.109.1.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| **多源容灾（4 源链式 failover）+ 收藏有反馈** | **V0.114.0** | [v0.114.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| 修全站 favicon 404（21 页 rel=icon + 根作用域路由 + 门禁第 4 项） | V0.114.1 | [v0.114.1.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| 修点上传没有文件对话框（file input 改透明覆盖层，点击路径无 JS） | V0.114.2 | [v0.114.2.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| **首页贵金属走势区（COMEX 库存从零建 + 三卡 + 修 2 处 hero chip 静默失效）** | **V0.115.0** | [v0.115.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |

### 1.4.2 金价区间预测与趋势导航线（V0.127.0 起）

> 本子表是 V0.127.0 起的一条独立产品线：**不预测涨跌，只量化「未来 20 个交易日大致在什么区间」**，
> 区间宽度与形状都用 walk-forward **实测**过覆盖率，**实测值写进页面**（不是名义值）。

| 能力 | 落地 | 详情 |
|------|------|------|
| **金价区间预测**（`GET /api/v1/forecast/price` + `GET /api/v1/forecast/calibration`）—— 中心恒等于最新收盘价（**无漂移** `drift_mode="none"`），宽度取 EWMA 日波动率（λ=0.94）、形状取历史类比分位路径；覆盖率 50/80/90/98 四档**实测**（80% 档样本外 **79.2%**），口径产物入库 `src/app/assets/forecast/` | **V0.127.0** | [m12-price-range-forecast-v0.127.md](milestones/m12-price-range-forecast-v0.127.md) |
| **趋势导航线（扇形图）+ 独立页 `/price-forecast`**（结论卡 + 覆盖率切换 + 形状对照图 + 校准表 + 已知失效条件） | **V0.127.0** | [m12-price-range-forecast-v0.127.md](milestones/m12-price-range-forecast-v0.127.md) |
| **金价日历深度回填**（生产 `gold_price_daily` 的 `ny` 从 **97 行 → 2588 行**，2016-11-14 起，零 DDL、幂等可重跑） | **V0.127.0** | [m12-price-range-forecast-v0.127.md](milestones/m12-price-range-forecast-v0.127.md) |
| **经济危机金价拟合曲线**（`GET /api/v1/forecast/crisis-fit`）—— 历史危机周期**等权模板** → 缩放**精确穿过当前点** → 外推 N 个月；⚠ **历史形态参照，不是预测**；drift=0 对照 / 各轮终点区间 / 锚点敏感度 / 模板 clamp 边界 **常驻页面** | **V0.128.0** | [m13-crisis-cycle-fit-v0.128.md](milestones/m13-crisis-cycle-fit-v0.128.md) |
| **独立页 `/crisis-fit`** + 首页「形态拟合」磁贴（取代原「金价区间」磁贴；⚠ 扇形图的独立页/趋势页摘要卡/顶栏/命令面板入口**全部保留**） | **V0.128.0** | [m13-crisis-cycle-fit-v0.128.md](milestones/m13-crisis-cycle-fit-v0.128.md) |
| 区间中心「方向倾斜」（Phase B） | ❌ **不做**（前置未满足：消息面历史仅 37 天 ⇒ 综合指数无法 point-in-time 重放 ⇒ 不可测） | [m12-price-range-forecast-v0.127.md](milestones/m12-price-range-forecast-v0.127.md) §七 |

### 1.5 UI / UX

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 数据时效透明（freshness 角标 + 健康度） | V0.52.0 | [CHANGELOG](../../CHANGELOG.md) |
| 响应式 + 移动端适配（768 / 480 / 360 三档） | V0.53.0 | [CHANGELOG](../../CHANGELOG.md) |
| **窄屏可用性实测基线**（表格横向滚动容器 + 44px 触摸目标 + 聚焦不被顶栏遮挡） | **V0.113.0** | [v0.113.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| 操作闭环防错（二次确认 + 软删除 + 撤销） | V0.55.0 | [CHANGELOG](../../CHANGELOG.md) |
| 主动提醒（浏览器通知 + 提醒条） | V0.56.0 | [CHANGELOG](../../CHANGELOG.md) |
| 新手引导与帮助体系（tour + glossary + 15 项 inline tooltip） | V0.58.0 | [CHANGELOG](../../CHANGELOG.md) |
| 主题切换（4 主题：light / dark / auto / hc） | V0.69.0 | [CHANGELOG](../../CHANGELOG.md) |
| 导航折叠 + ⌘K 命令面板 + 埋点底座 | V0.68.0 | [CHANGELOG](../../CHANGELOG.md) |
| 仪表盘自定义（拖拽 + 键盘替代 + 布局持久化） | V0.74.0 N+17 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 告警规则 CRUD（discriminated union + UI 模态） | V0.74.0 N+18 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 界面聚类分组（`.pmc-cluster` 全站基元） | V0.77.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 主页 UI 改版 + 8 页面警示合并 + 静态门禁强化 | V0.83.0 | [v0.83.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 共享 topnav 抽离（跨 9 页复用） | V0.83.2 | [v0.83.2.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| freshness 降级 UX 重设计 + `sig()` 关键 bug 修复 | V0.83.4 | [v0.83.4.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 数据健康跳转 404 hotfix | V0.86.1 | [v0.86.1.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 状态条合并（数据时效 + 警示 → 1 个 disclosure） | V0.84.0 | [v0.84.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 数据健康摘要 chip / panel（`/data-health` 4-chip） | V0.85.0 | [v0.85.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 决策可解释性增强（拆解 + 对比 + tooltip 三件套） | V0.86.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| i18n 三语（zh-CN / en-US / zh-TW） | V0.73.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 失败态不再伪装正常（信任层修复） | V0.77.1 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 数据不丢与交互安全（4 处静默错误） | V0.77.2 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 双层导航（7 顶场景 + 4 子场景） | V0.98.0 | [v0.98.0.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| home.html 今日要闻 SW 缓存击穿（V0.102 部署后） | V0.100.1 | [v0.100.1.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| home.html 今日要闻 Top 5 → Top 20 | V0.100.2 | [v0.100.2.md](milestones/m3-headlines-and-news-face-v0.100-v0.110.md) |
| 场景卡与顶 nav 同步（5→7 卡） | V0.106.1 | [CHANGELOG](../../CHANGELOG.md) |
| 场景卡与顶 nav 同步（7→8 卡）+ 报告存档顶级场景 | **V0.111.0** | [v0.111.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| **报告存档**（HTML 上传 + 元数据登记表 + 新标签页 CSP sandbox 隔离） | **V0.111.0** | [v0.111.0.md](milestones/m4-archive-mobile-news-failover-v0.111-v0.115.md) |
| **首页「今日市场研究报告」入口**（只显示**最新上传**的那一份 + 点标题新标签页直达报告本体；新端点 `GET /api/v1/reports/latest`；口径 = `created_at` 倒序，与存档列表第一行同一份） | **V0.125.0** | [m10-home-latest-report-v0.125.md](milestones/m10-home-latest-report-v0.125.md) |

### 1.6 推送 / PWA / 部署

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| SMTP 邮件推送 | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| Server 酱微信推送 | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| Web Push（VAPID + 订阅闭环） | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| PWA（manifest + sw.js 双 cache + 离线兜底） | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 通知中心（`/static/settings.html` 5 区） | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 公开部署（Docker 多阶段 + Nginx + Let's Encrypt） | V0.72.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| Chart.js 本地 vendor（`static/vendor/chart.umd.min.js`） | V0.74.3 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| **生产库切到 MySQL 8.0.46**（结构 + 历史数据全迁 25 张表 / 88 284 行，逐表 SHA-256 一致；停机 30 秒；方言无关 upsert 抽象层；双方言备份；MySQL 上**禁跑 Alembic**） | **V0.126.0** | [m11-mysql-production-migration-v0.126.md](milestones/m11-mysql-production-migration-v0.126.md) |

### 1.7 认证 / 多用户

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| 认证骨架（bcrypt + 服务端 sessions + CSRF） | V0.75.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 单用户模式零回归（`AUTH_ENABLED=false` 默认） | V0.75.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| prod 写端点自动附加 `X-Admin-Token`（hotfix） | V0.80.1 | [v0.80.1.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 找回密码 + 用户管理页（V0.75.3 收口） | V0.81.0 | [v0.81.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| admin token 缺失提示横幅（hotfix） | V0.81.1 | [v0.81.1.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| admin session cookie + 单用户模式豁免（LAN 多终端） | V0.82.0 | [v0.82.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |

### 1.8 智能分析（AI 助手）

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| `/ask` AI 智能分析页（3 pane chat + 5 tool 只读） | V0.97.0 | [v0.97.0.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| SSE 流式（`sse-starlette` + EventSource） | V0.98.0 | [v0.98.0.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| 3 级降级兜底（tool_use+tool_result 平铺 / L3 仅原问题） | V0.97.2 | [v0.97.2.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| `/ask` 工具调用展示调整（UI hotfix） | V0.97.1 | [v0.97.1.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| miniMax 代理 2013 三级降级兜底（hotfix） | V0.97.2 | [v0.97.2-hotfix.md](milestones/m2-ai-and-multi-market-v0.96-v0.99.md) |
| AI 回复排版重做（清洗器换 DOM 白名单 + 移动端不裁切 + 标题/分隔线间距 + 表格横滚 + 代码复制） | V0.116.0 | [v0.116.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `/ask` 对话打不开修复（`tool_input` 落库 JSON 字符串未在接口边界解码 ⇒ 整个对话 500） | V0.120.2 | [v0.120.2.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| `/ask` 回复可读性修复（回传 assistant(tool_use) 回合 ⇒ 上游不再吐原生协议 + 读时清洗残留 + 工具层真缺陷 + 正文为空安全网） | V0.120.3 | [v0.120.3.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| 首页 hero 右侧「综合评估」结论块（综合趋势评估指数 + 4 面分数条 + 各面因子明细；零新增请求） | V0.120.4 | [v0.120.4.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |

### 1.9 维护线

| 能力 | 首次落地 | 详情 |
|------|----------|------|
| CI/CD（GitHub Actions + uv 缓存 + matrix 收口） | V0.67.0 | [CHANGELOG](../../CHANGELOG.md) |
| 测试基础设施修复 + 数据隔离第 2 批 | V0.80.0 | [v0.80.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 限速中间件（`/static/` bypass + 默认 600/min） | V0.83.3 | [v0.83.3.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| X-Request-ID 全链路追踪（contextvars + 日志） | V0.67.0 | [CHANGELOG](../../CHANGELOG.md) |
| 价格日历 schema 校验（close > 0 / source 白名单） | V0.67.0 | [CHANGELOG](../../CHANGELOG.md) |
| Alembic 迁移 + 启动幂等补列 | V0.50.0 | [CHANGELOG](../../CHANGELOG.md) |
| 每日 07:00 BJT 快照 + 央行月度自动调度 | V0.50.0 | [CHANGELOG](../../CHANGELOG.md) |
| `check_static_js.py` 前端内联 JS 门禁 | V0.74.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_docs_claims.py` 文档声明门禁 | V0.74.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_cluster_render.mjs` 渲染行为门禁（33 → 125 条） | V0.77.0 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_pwa_assets.py` PWA 资源门禁 | V0.78.1 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_links.py` 死链与锚点门禁 | V0.78.1 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_deps.py` 依赖声明门禁 | V0.78.1 | [v0.86.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| `check_routes.py` HTTP 路由门禁 | V0.87.0 | [v0.87.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 维护线 src/ 覆盖率 87 → 90%+ | V0.88.0 | [v0.88.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 复盘报告 PDF 一键导出 | V0.91.0 | [v0.91.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| 历史打分数据汇总 `scoring_daily_wide` 物化宽表 | V0.92.0 | [v0.92.0.md](milestones/m1-foundation-and-tooling-v0.79-v0.92.md) |
| **CI 三步预存红修绿**（`ruff lint` 290→0 / `ruff format` 79→0 / `pytest` 10→0） | **V0.116.1** | [v0.116.1.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **4 处版本号同步门禁 + CHANGELOG 顺序门禁 + 版本状态单一真源** | **V0.116.1** | [v0.116.1.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **3 处静默失效前端缺陷修掉**（admin/users 整页渲染成 i18n 键字面量 / `/ask` 状态条带 `hidden` 永不可见 / dismiss 勾选框没接上 `warning.js`） | **V0.116.2** | [v0.116.2.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **i18n 门禁递归扫子目录 + 浏览器门禁 23 → 42 条断言** | **V0.116.2** | [v0.116.2.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **命令面板自动聚焦修好**（V0.113.0 的 `visibility` 过渡把固定 30ms 聚焦打没了）+ 聚焦断言从 flaky 改成确定性判据 | **V0.116.3** | [v0.116.3.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **命令面板输入「决策」不再落到趋势追踪**（场景落地页被第一个子页顶掉）+ 命中分析 Tab 异常路径不再整块崩 + 门禁不再把 429 限流误判成 JS 错误 | **V0.116.4** | [v0.116.4.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **宏观因子历史回填**（H.15 12417 行 / FRED / Yahoo → 让 V0.79.0 的滚动 90/10 分位真正生效）+ 静态回退值不落表 | **V0.118.0** | [v0.118.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **回测「启用宏观内部权重」不再永远 0 行**（维度中文名 vs 快照因子 key 对不上） | **V0.118.0** | [v0.118.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **宏观面 8 → 11 因子**（+美/中/欧政府债务/GDP，组权重 12%）+ 低频因子 `cadence`/`max_lag_days` + 后端 `rolling_factors` 清单 | **V0.119.0** | [v0.119.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **资金流观测网格「今天」可注入**（`_collect_etf` / `_collect_us_liquidity` / `_collect_cn_margin` 接受可选 `today`，生产路径不传 ⇒ 行为不变）—— 拆掉 2 个已在 10-31 变红、2 个将在 11-01 变红的时间炸弹测试 | **V0.120.1** | [v0.120.1.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| 门禁 `scripts/_verify_macro_debt.mjs`（3 个新因子的 API / 权重页 / 趋势页 + **2 处反向验证**：删掉 mock 的 `max_lag_days` 后必须亮滞后红灯；把 mock 的 `rolling_factors` 砍到 3 个后角标必须显示「3 个可滚动因子」） | **V0.119.0** | [v0.119.0.md](milestones/m5-four-faces-and-ai-usability-v0.116-v0.120.md) |
| **门禁自愈批次**：`check_v084.mjs` 0/27 → **27/27**（过期断言对齐 V0.85 后的真实结构 + 反向断言）· `_verify_sw_update.mjs` 0 条 → **8 条**（含「缓存无陈旧副本」+ 持久化 profile）· `_verify_mobile.mjs` 聚焦断言改确定性轮询 | **V0.121.0** | [v0.121.0.md](milestones/m6-truthful-signals-v0.121.md) |
| **可信度 P0 批次**：`?days=` 进 served cache key（此前完全失效）· 新增 `price_direction` 列 + 迁移 `t2u3v4w5x6y`（上涨天数 0 → 11，方向已知天数可见）· 伪造消息面 50 分治源头 + 幂等回填（清掉 26 个伪造命中、29 行被消息面方向污染的 `direction`）· `/headlines` 相对时间 i18n key 字面量修好 + 门禁纳入 `time.` 命名空间 | **V0.121.1** | [v0.121.1.md](milestones/m6-truthful-signals-v0.121.md) |
| **诚实性与数据链批次**：价格日历**增量**补齐（`ny` 最新 2026-10-14 → **2026-11-06`，回测覆盖 15 → 22 天）· `group_combine` 的 5 个权重滑块**真正置灰** + 补 3 个**真的生效**的组权重滑块（技术面 16.4 → 4.7 → 还原 16.4）· 删掉 3 处**误导性**的数据时效调用 + 新增通用门禁 `check_freshness_consistency.py` · AI token 栏显示出来了（上游报 0 ⇒ 记 NULL 而不是 0）—— 并**顺带修好「/ask 的流式自 V0.98 起从未真正生效」**这个更大的缺陷 | **V0.121.2** | [v0.121.2.md](milestones/m6-truthful-signals-v0.121.md)|
| **P0-2 收尾 hotfix**：桶聚合**三处统一一份口径**（`/scoring/hit-stats` 与 `/scoring/hit-stats-all` 此前**漏填**上涨/下跌/方向已知 ⇒ API 返回 0，而 0 与 null 语义不同）· 宽表按补齐后的价格日历**重算**（`price_direction` 覆盖 28 → **45** 行，`hit_t1` 13 → **22** 行）· **服务已用 systemd 重启** ⇒ 首次「代码 = 服务」 | **V0.121.3** | [v0.121.3.md](milestones/m6-truthful-signals-v0.121.md) |
| **央行购金口径治本**：央行季度合计此前是**「WGC 全球合计行 + 各国明细行」一起求和** ⇒ 重复计数（2026Q2：336.7 = 288.9 + 47.8）· 合计行用伪 ISO `WGC_AGGR` 单独标记、两者**永不相加** · 首次取到 **2026Q3 = 321.2 吨**，滚动 12 月 842.6 → **885.1**，国家数 25 → **24** · 报告版本 q3→q2→q1 逐版回退 + 图表按**结构**识别（Q3 报告只有区域图 ⇒ **不伪造** Q3 国别明细）· 手工补丁不再覆盖 WGC 国别值（UZB H1：4 → **41.4 吨**） | **V0.121.4** | [v0.121.4.md](milestones/m6-truthful-signals-v0.121.md) |
| **`check_schema_drift.py` schema 漂移门禁**（ORM 声明 ↔ **真实库**逐列对账：列集合 / 类型家族 / 唯一性 / 可空性）—— 补上三处「只会说绿」的洞：测试库用 `create_all` ⇒ 永远等于 ORM · CI 不跑迁移链 · `_verify_mysql_schema()` 只比表名 ⇒ **列级漂移不可见** | **V0.129.0** | [m14-engineering-p0-v0.129.md](milestones/m14-engineering-p0-v0.129.md) |
| **`users` 表形状收敛**（新增迁移 `u3v4w5x6y7z`：legacy 的 `username`+无 `role` → ORM 的 `email`+`role`）+ 给 V0.75.0 的建表加存在性守卫（原先在已有该表的库上必炸 `table users already exists`） | **V0.129.0** | [m14-engineering-p0-v0.129.md](milestones/m14-engineering-p0-v0.129.md) |
| **全部 17 道门禁接进 CI**（此前 7 道「只存在不跑」：4 道浏览器门禁 + 路由 + 时效 + 导航上下文）+ **`PM_TEST_SCHEMA=migrations`** 测试模式与 CI 的 `schema-migration` job（按生产启动路径建库跑全量测试） | **V0.130.0** | [m15-engineering-p1-v0.130.md](milestones/m15-engineering-p1-v0.130.md) |
| Python 3.13 迁移收口 | **V0.101**（in progress） | — |

---

## §2 如何读这份索引

- **能力全景**（本表）回答"项目有什么、什么时候加的"
- **[CHANGELOG.md](../../CHANGELOG.md)** 回答"发版节点"（发行时刻 + 类型分类）
- **[docs/version-status.md](../version-status.md)** 回答"**现在到底是哪个版本**"（4 处版本号一致性 / 各来源覆盖矩阵 / 已知缺口 / 怎么自己查）
- **[docs/releases/milestones/](milestones/)** 回答"历史里程碑 + 演进脉络"（16 份里程碑文档，覆盖 V0.11 → 当前）
- **[docs/roadmap.md](../roadmap.md)** 回答"**现在要做什么**"（唯一活跃路线，逐条带实测判据）
- **[docs/releases/milestones/](milestones/)** 里程碑文档回答"该阶段的实现细节（根因 / 修法 / 验证 / 教训）"

> ⚠️ **少数 release notes 是「规划」而非「已发」** —— 标 📋 的行（如 V0.117.0）记录的是
> **已实测定位但尚未编码**的缺陷与修复方向，**不代表该版本已经发布**。
> 判据：文件头若写 `planning · 未实施`，就只是方向记录。

> **三源重复是有意为之** —— 每份文档的读者视角不同：
> - `index.md`（本表）= 想了解"项目有什么 / 什么时候加的"
> - `CHANGELOG.md` = 想看"什么时候发了什么版本"
> - `milestones/` = 想看"演进逻辑 + 阶段归纳"
>
> 三份互相 **link-back**，发版时三处都要改（3 分钟成本），换来的是"任何入口都能找到答案"。

---

## §3 本表如何维护

**发版时**：

1. 在本表对应能力行的"首次落地"列写新版本号（如果新增了能力）
2. 在本表对应能力行的"详情"列加超链接，指向**该版本所属的里程碑文档**
3. 在 [CHANGELOG.md](../../CHANGELOG.md) 顶部加发版条目
4. 在对应**里程碑文档**的「版本一览」增 1 行（如果属于历史里程碑级别）

**不发版**（小修小补）：**不改**本表。本表只记录"能力首次落地"，不记录后续小修。

**撤销能力**：在该行加删除线 ~~V0.X.Y~~ + 备注"已回滚"。

> **本表不参与 `check_docs_claims.py` 扫描**（与 `docs/reports/` 同原则）—— 本表必然引用"未来版本号"（尚未发布的 V0.101+）与"已废弃的早期实体名"（V0.20 时代）。详见 [scripts/check_docs_claims.py:68-80](https://github.com/surui1981/gold-etf-analyzer/blob/main/scripts/check_docs_claims.py)。
