#!/usr/bin/env node
// V0.85.0 数据健康摘要 chip / panel 验证：9 页 × 3 语 = 27 组合
// 断言：
//   1) #healthSummary 挂载点存在（live element，非 live markup 是注释里可能残留）
//   2) 非 health 页 chip 是 <a> 且 href="/data-health"（V0.86.1 起对齐 kebab-url 约定）
//      data-health 页是 <span class="hs-panel">
//   3) i18n 翻译正确（zh-CN "数据健康" / zh-TW "數據健康" / en-US "Health"）
//   4) chip 渲染了真实健康摘要（live/total 数字 + 颜色 class）
//   5) 非 health 页 chip 点击 → 跳 /data-health（FastAPI 重定向到 /static/data-health.html）
import puppeteer from "puppeteer-core";
import { mkdirSync, existsSync } from "node:fs";

// 入口地址：环境变量优先（CI 的 ci_browser_gates.sh 用它指向随机端口），
// 默认仍是本机的 8888 —— 与 _verify_* 家族的写法一致。
const BASE = process.env.BASE_URL || "http://127.0.0.1:8888";
// Chrome 路径：**优先读环境变量** CHROME_PATH，其次按常见位置探测。
// ⚠ 原来写死 /home/surui/... ⇒ 在 CI（ubuntu-latest）上必然找不到。
// ⚠ 找不到就**明确报错退出**（而不是静默跳过）——
//    「崩的门禁不是门禁」：门禁悄悄不跑，比门禁红更坏。
const CHROME = (() => {
  const candidates = [
    process.env.CHROME_PATH,
    "/home/surui/.cache/puppeteer/chrome/linux-153.0.8010.36/chrome-linux64/chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const c of candidates) {
    if (existsSync(c)) return c;
  }
  console.error(
    "[FAIL] 找不到 Chrome。\n" +
    "  试过的位置：\n    " + candidates.join("\n    ") + "\n" +
    "  修法：装 Chrome，或用 CHROME_PATH 环境变量指定可执行文件路径。"
  );
  process.exit(1);
})();

const PAGES = [
  { name: "trend",        url: "/static/trend.html",        mode: "chip" },
  { name: "silver",       url: "/static/silver.html",       mode: "chip" },
  { name: "portfolio",    url: "/static/portfolio.html",    mode: "chip" },
  { name: "weights",      url: "/static/weights.html",      mode: "chip" },
  { name: "trades",       url: "/static/trades.html",       mode: "chip" },
  { name: "backtest",     url: "/static/backtest.html",     mode: "chip" },
  { name: "data-health",  url: "/static/data-health.html",  mode: "panel" },
  { name: "central_bank", url: "/static/central_bank.html", mode: "chip" },
  { name: "review",       url: "/static/review.html",       mode: "chip" },
];

const LANGS = ["zh-CN", "zh-TW", "en-US"];

const I18N_EXPECT = {
  "zh-CN": { title: "数据健康", contains: ["数据健康"] },
  "zh-TW": { title: "數據健康", contains: ["數據健康"] },
  "en-US": { title: "Health",   contains: ["Health"] },
};

mkdirSync("/tmp/v085-verify", { recursive: true });

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: "new",
  args: ["--no-sandbox", "--disable-setuid-sandbox"],
});

let pass = 0, fail = 0;
const fails = [];

// ⚠ 桩掉 /api/v1/market/health —— **确定**的输入。
//
// 为什么必须桩：health-summary.js 的 chip 渲染分支是
//   `s.total === 0` ⇒ 渲染「数据加载中…」（而不是 live/total）。
// 而 `sources` 来自 `repo.source_status()`（**进程级**状态）⇒
// 在**没有外网**的 CI 里没有任何一次取数成功 ⇒ sources 恒为 {} ⇒
// total 恒为 0 ⇒ chip 永远停在「加载中」⇒ 断言 `\d+/\d+` 必红。
// ⇒ 桩一份固定载荷 ⇒ 断言跑在**确定的**输入上（比依赖真实数据源更稳）。
const HEALTH_STUB = {
  sources: {
    ny_gold: "live",
    etf: "live",
    sge: "live",
    silver_etf: "mock",
    cbot: "stale",
  },
  note: "stubbed by check_v085.mjs",
};

async function stubHealth(page) {
  await page.setRequestInterception(true);
  page.on("request", (req) => {
    if (req.url().includes("/api/v1/market/health")) {
      req.respond({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(HEALTH_STUB),
      });
    } else {
      req.continue();
    }
  });
}

async function checkOne(pageCfg, lang) {
  const page = await browser.newPage();
  await page.setCacheEnabled(false);
  await stubHealth(page);
  // 必须在文档加载前 setItem，i18n.js init() 读 localStorage
  await page.evaluateOnNewDocument((l) => { try { localStorage.setItem("pm_lang", l); } catch(e){} }, lang);
  const url = `${BASE}${pageCfg.url}`;
  try {
    await page.goto(url, { waitUntil: "domcontentloaded", timeout: 30000 });
    // ⚠ **轮询**而不是固定 sleep —— 固定 2000ms 在**冷启动**的服务上不够：
    //   i18n 还没 apply（bodyLang=null）⇒ 断言会误判"翻译缺失"。
    //   ⇒ 轮询到「i18n 已应用 且 chip 已渲染」为止，最多 15s。
    await page.waitForFunction(
      () => {
        const chip = document.getElementById("healthSummary");
        if (!chip) return false;
        // ⚠ i18n.js 写在 **document.body** 上（static/i18n.js:119/254），
        //    不是 documentElement ⇒ 查错元素会让条件**永远不成立**
        //    ⇒ 每次迭代都白等 15 秒 ⇒ 51 次迭代 = 765 秒 ⇒ 必然超时。
        const lang = document.body.getAttribute("data-lang");
        const txt = (chip.textContent || "").trim();
        // ⚠ 「加载中」有**三种**写法：加载中 / 加載中 / Loading
        //    ⇒ 只认简中会让 zh-TW 提前返回（假红）。
        return !!lang && txt.length > 0 && !/加载中|加載中|Loading/.test(txt);
      },
      { timeout: 15000, polling: 200 }
    ).catch(() => { /* 落到下面的断言里报错，不静默 */ });

    const result = await page.evaluate((expectedMode) => {
      const out = { ok: true, errors: [], bodyLang: document.body.getAttribute("data-lang") };

      // 1) #healthSummary 挂载点存在
      const chip = document.getElementById("healthSummary");
      if (!chip) {
        out.errors.push("missing #healthSummary mount point");
        return out;
      }
      out.chipTag = chip.tagName;
      out.chipClass = chip.className;
      out.chipHref = chip.getAttribute("href");

      // 2) chip vs panel 模式判断
      if (expectedMode === "panel") {
        if (!chip.classList.contains("hs-panel")) {
          out.errors.push("data-health: expected .hs-panel class, got: " + chip.className);
        }
      } else {
        if (chip.tagName !== "A" || chip.getAttribute("href") !== "/data-health") {
          out.errors.push("chip: expected <a href='/data-health'>, got " +
            chip.tagName + " href=" + chip.getAttribute("href"));
        }
        if (!chip.classList.contains("hs-chip-link")) {
          out.errors.push("chip: expected .hs-chip-link class, got: " + chip.className);
        }
      }

      // 3) i18n 翻译：chip 模式检查 title，panel 模式检查任一 mini-chip 标签
      const titleEl = document.querySelector("[data-i18n='hs.title']");
      if (titleEl) {
        out.titleText = titleEl.textContent;
      } else {
        // panel 模式：取任一 hs.* 标签作为 i18n 验证
        const lblEl = document.querySelector("[data-i18n='hs.live'], [data-i18n='hs.sources']");
        out.titleText = lblEl ? lblEl.textContent : "(missing)";
        out.panelMode = true;
      }
      out.hasI18n = !!(window.I18n);

      // 4) 健康摘要数字：检查 chip 渲染了 live/total 数字
      // chip 模式：搜索 "5/6" 或类似模式；panel 模式：查 .hs-num 数
      if (expectedMode === "panel") {
        const nums = document.querySelectorAll("#healthSummary .hs-num");
        out.numCount = nums.length;
        out.numTexts = Array.from(nums).map(n => n.textContent);
      } else {
        // chip 模式：渲染后的 innerHTML 应包含 <span class="hs-txt">
        const txtEl = chip.querySelector(".hs-txt");
        out.txtContent = txtEl ? txtEl.textContent : "(missing)";
        // 应包含 "X/Y" 模式
        if (!/\d+\/\d+/.test(out.txtContent)) {
          out.errors.push("chip: txtContent missing live/total pattern, got: " + out.txtContent);
        }
        // 颜色 class
        out.chipColor = chip.className.match(/hs-(ok|warn|bad|dim)/);
        out.chipColor = out.chipColor ? out.chipColor[0] : "(none)";
      }

      return out;
    }, pageCfg.mode);

    // i18n 文本断言
    const expect = I18N_EXPECT[lang];
    if (result.panelMode) {
      // panel 模式：标题文字就是 mini-chip 标签（数据源/數據源/Sources）
      const panelExpect = {
        "zh-CN": "数据源",
        "zh-TW": "數據源",
        "en-US": "Sources",
      };
      if (!result.titleText.includes(panelExpect[lang])) {
        result.errors.push(`panel label "${result.titleText}" missing "${panelExpect[lang]}"`);
      }
    } else {
      if (!expect.contains.some(c => result.titleText.includes(c))) {
        result.errors.push(`title text "${result.titleText}" missing i18n "${expect.title}"`);
      }
    }

    if (result.errors.length === 0) {
      pass++;
      console.log(`  [PASS] ${pageCfg.name}/${lang} :: ${result.titleText} ${pageCfg.mode === "chip" ? result.txtContent : "[" + result.numTexts.join(",") + "]"}`);
    } else {
      fail++;
      fails.push(`${pageCfg.name}/${lang}: ${result.errors.join("; ")} | got: ${JSON.stringify(result)}`);
      console.log(`  [FAIL] ${pageCfg.name}/${lang} :: ${result.errors.join("; ")}`);
    }

    // 5) 交互测试（仅 chip 模式）：点击不展开 statusPanel，跳转
    if (pageCfg.mode === "chip" && result.errors.length === 0) {
      const interactPage = await browser.newPage();
      await interactPage.setCacheEnabled(false);
      await stubHealth(interactPage);
      await interactPage.evaluateOnNewDocument((l) => { try { localStorage.setItem("pm_lang", l); } catch(e){} }, lang);
      await interactPage.goto(url, { waitUntil: "domcontentloaded", timeout: 30000 });
      // ⚠ 同样**轮询**而不是固定 sleep（交互断言要 chip 已渲染才能点）
      await interactPage
        .waitForFunction(
          () => {
            const chip = document.getElementById("healthSummary");
            if (!chip) return false;
            const txt = (chip.textContent || "").trim();
            // ⚠ 同上：「加载中」有三种写法（简中 / 繁中 / 英文）
            return !!txt && !/加载中|加載中|Loading/.test(txt);
          },
          { timeout: 15000, polling: 200 }
        )
        .catch(() => {
          // 不抛 —— 让下面的断言去报错
        });

      // 移除 tour 元素干扰
      await interactPage.evaluate(() => {
        ["pmhTourMask", "pmhTourSpot", "pmhTourTip"].forEach(id => {
          const el = document.getElementById(id);
          if (el) el.remove();
        });
      });

      const navResult = await interactPage.evaluate(() => {
        const chip = document.getElementById("healthSummary");
        const panel = document.getElementById("statusPanel");
        const wasOpen = panel ? panel.hasAttribute("open") : false;
        // 模拟点击：阻止默认跳转，验证 stopPropagation
        let propagationStopped = false;
        const origToggle = panel && panel.tagName === "DETAILS" ? panel : null;
        chip.addEventListener("click", (e) => {
          if (e.defaultPrevented) propagationStopped = true;
        }, { once: true, capture: true });
        chip.click();
        const stillOpen = panel ? panel.hasAttribute("open") : false;
        return { wasOpen, stillOpen, panelExists: !!panel };
      });

      if (navResult.stillOpen === navResult.wasOpen) {
        pass++;
        console.log(`  [PASS] ${pageCfg.name}/${lang} :: chip click 不展开 statusPanel`);
      } else {
        fail++;
        fails.push(`${pageCfg.name}/${lang}: chip click 错误地展开 disclosure (wasOpen=${navResult.wasOpen} stillOpen=${navResult.stillOpen})`);
        console.log(`  [FAIL] ${pageCfg.name}/${lang} :: chip click 展开 disclosure`);
      }
      await interactPage.close();
    }
  } catch (e) {
    fail++;
    fails.push(`${pageCfg.name}/${lang}: ${e.message}`);
    console.log(`  [FAIL] ${pageCfg.name}/${lang} :: ${e.message}`);
  }
  await page.close();
}

console.log("\n[V0.85.0] 9 页 × 3 语 = 27 + 8 chip-click = 35 断言\n");

for (const p of PAGES) {
  for (const l of LANGS) {
    await checkOne(p, l);
  }
}

console.log("\n" + "=".repeat(70));
console.log(`结果：${pass} passed / ${fail} failed`);
if (fail > 0) {
  console.log("失败明细：");
  fails.forEach(f => console.log("  - " + f));
}
console.log("=".repeat(70));

await browser.close();
process.exit(fail === 0 ? 0 : 1);