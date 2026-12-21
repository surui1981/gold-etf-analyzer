#!/usr/bin/env node
// V0.84.0 状态条方案 C 验证：9 页 × 3 语 = 27 组合
// 断言：statusPanel 存在 + summary 1 行 + 计数 pill + 时效 mount + dismiss 行为
import puppeteer from "puppeteer-core";
import { mkdirSync, writeFileSync, existsSync } from "node:fs";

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
  { name: "trend",       url: "/static/trend.html",       expectedCount: 5 },
  { name: "silver",      url: "/static/silver.html",      expectedCount: 5 },
  { name: "portfolio",   url: "/static/portfolio.html",   expectedCount: 5 },
  { name: "weights",     url: "/static/weights.html",     expectedCount: 5 },
  { name: "trades",      url: "/static/trades.html",      expectedCount: 5 },
  { name: "backtest",    url: "/static/backtest.html",    expectedCount: 5 },
  { name: "data-health", url: "/static/data-health.html", expectedCount: 3 },
  { name: "central_bank",url: "/static/central_bank.html",expectedCount: 4 },
  { name: "review",      url: "/static/review.html",      expectedCount: 5 },
];

const LANGS = ["zh-CN", "zh-TW", "en-US"];

mkdirSync("/tmp/v084-verify", { recursive: true });

// ⚠ 等待 i18n 应用完成 —— **不要**用固定 sleep。
// i18n.js 初始化完会把语言写到 `document.body[data-lang]`（static/i18n.js:119/254）
// ⇒ 那是"已应用"的**确定信号**。
// ⚠ 固定 sleep 在**冷启动**的服务上不够：i18n 还没 apply ⇒
//   `data-lang` 为 null ⇒ 断言会误判成"翻译缺失"。
//   （V0.130.0 实测：CI 式的冷服务上固定 2000ms ⇒ data-lang=null ⇒ 假红）
const WAIT_I18N_TIMEOUT = 15000;

async function waitForI18n(page) {
  await page
    .waitForFunction(() => !!document.body.getAttribute("data-lang"), {
      timeout: WAIT_I18N_TIMEOUT,
      polling: 200,
    })
    .catch(() => {
      // 不抛 —— 让下面的断言去报"翻译缺失"，错误信息更具体
    });
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: "new",
  args: ["--no-sandbox", "--disable-setuid-sandbox"],
});

let pass = 0, fail = 0;
const fails = [];

async function checkOne(pageCfg, lang) {
  const page = await browser.newPage();
  await page.setCacheEnabled(false);
  // 关键：必须在文档加载前 setItem，i18n.js init() 读 localStorage
  await page.evaluateOnNewDocument((l) => { try { localStorage.setItem("pm_lang", l); } catch(e){} }, lang);
  const url = `${BASE}${pageCfg.url}`;
  try {
    await page.goto(url, { waitUntil: "domcontentloaded", timeout: 30000 });
    // 等待 i18n.js + warning.js 跑完
    await waitForI18n(page);

    const result = await page.evaluate((expectedCount) => {
      const out = { ok: true, errors: [], bodyLang: document.body.getAttribute("data-lang") };

      // Debug: check if i18n keys exist
      const labelEl = document.querySelector("[data-i18n='status.warn_pill_label']");
      if (labelEl) {
        out.labelText = labelEl.textContent;
        out.labelKey = labelEl.getAttribute("data-i18n");
      }
      const unitEl = document.querySelector("[data-i18n='status.warn_pill_unit']");
      if (unitEl) {
        out.unitText = unitEl.textContent;
      }
      // Check if I18n global is available
      out.hasI18n = !!(window.I18n);
      if (window.I18n) {
        out.i18nLang = window.I18n.lang;
        out.i18nT = window.I18n.t("status.warn_pill_label");
        out.i18nTUnit = window.I18n.t("status.warn_pill_unit");
      }

      // 1) statusPanel 存在
      const panel = document.getElementById("statusPanel");
      if (!panel) { out.ok = false; out.errors.push("statusPanel 缺失"); return out; }

      // 2) warnFooter 不应再存在
      const oldFooter = document.getElementById("warnFooter");
      if (oldFooter) { out.ok = false; out.errors.push("warnFooter 仍残留"); }

      // 3) topnav-meta 不应存在（class 选择器为空）
      const oldMeta = document.querySelector(".topnav .topnav-meta");
      if (oldMeta) { out.ok = false; out.errors.push("topnav-meta 仍残留"); }

      // 4) summary 包含**时效摘要 chip**（V0.85.0 起）
      //    ⚠ V0.121.0 修：原断言查的是 `#freshnessInline`，
      //    但 V0.85.0「数据时效迁移到 /data-health.html」已把它换成
      //    `<a id="healthSummary" class="hs-chip-link">`（data-health 页是
      //    `<span id="healthSummary" class="hs-panel">`）⇒ **本门禁 27 组合全红**
      //    （实测 PASS: 0 / 27，唯一的失败项就是这一条）——
      //    「崩的门禁不是门禁」：它让人以为 V0.84 的行为还在被守着。
      //    现在断言当前**真实**结构，并加一条反向断言防止旧 mount 点复活。
      const health = panel.querySelector("summary #healthSummary");
      if (!health) { out.ok = false; out.errors.push("summary 内 #healthSummary 缺失（时效摘要 chip 未 mount）"); }
      if (document.getElementById("freshnessInline")) {
        out.ok = false; out.errors.push("#freshnessInline 仍存在（V0.85.0 起已并入 #healthSummary）");
      }

      // 5) summary 包含 status-warn-pill + data-warn-count
      const pill = panel.querySelector(".status-warn-pill");
      if (!pill) { out.ok = false; out.errors.push(".status-warn-pill 缺失"); }
      const countEl = panel.querySelector("[data-warn-count]");
      if (!countEl) { out.ok = false; out.errors.push("[data-warn-count] 缺失"); }
      else {
        const n = parseInt(countEl.textContent.trim(), 10);
        if (n !== expectedCount) { out.ok = false; out.errors.push(`count=${n} 期望 ${expectedCount}`); }
      }

      // 6) body 包含 warn-list + 5 li + dismiss
      const list = panel.querySelector(".warn-list");
      if (!list) { out.ok = false; out.errors.push(".warn-list 缺失"); }
      else {
        const li = list.querySelectorAll("li").length;
        if (li !== expectedCount) { out.ok = false; out.errors.push(`li=${li} 期望 ${expectedCount}`); }
      }
      const dismiss = panel.querySelector("[data-warn-dismiss]");
      if (!dismiss) { out.ok = false; out.errors.push("[data-warn-dismiss] 缺失"); }

      // 7) aria-describedby 已绑定
      if (dismiss && dismiss.getAttribute("aria-describedby") !== "warnDismissHint") {
        out.ok = false; out.errors.push("aria-describedby 未绑");
      }

      // 8) 默认折叠态（无 open attr）
      if (panel.hasAttribute("open")) {
        out.ok = false; out.errors.push("默认应折叠但带 open attr");
      }

      // 9) topnav 1 行（无 .topnav-row 之外的 .topnav 子元素）
      const navRows = document.querySelectorAll(".topnav .topnav-row");
      if (navRows.length !== 1) { out.ok = false; out.errors.push(`topnav 1 行校验失败 rows=${navRows.length}`); }

      // 10) 抓 pill 显示文本（i18n 后）
      if (pill) {
        out.pillText = pill.textContent.replace(/\s+/g, " ").trim();
      }
      if (countEl) {
        out.countText = countEl.textContent.trim();
      }
      return out;
    }, pageCfg.expectedCount);

    if (!result.ok) {
      fail++;
      fails.push({ page: pageCfg.name, lang, errors: result.errors });
      console.log(`✗ ${pageCfg.name} [${lang}] (data-lang=${result.bodyLang}): ${result.errors.join("; ")}`);
    } else {
      pass++;
      console.log(`✓ ${pageCfg.name} [${lang}] (data-lang=${result.bodyLang}) label="${result.labelText}" unit="${result.unitText}" i18nLang=${result.i18nLang} i18n.t(label)="${result.i18nT}" i18n.t(unit)="${result.i18nTUnit}"`);
    }

    // 截图
    const shotPath = `/tmp/v084-verify/${pageCfg.name}_${lang}.png`;
    await page.screenshot({ path: shotPath, fullPage: false });
  } catch (e) {
    fail++;
    fails.push({ page: pageCfg.name, lang, errors: ["EXCEPTION: " + e.message] });
    console.log(`✗ ${pageCfg.name} [${lang}]: EXCEPTION ${e.message}`);
  } finally {
    await page.close();
  }
}

console.log("V0.84.0 状态条方案 C 验证（9 页 × 3 语）\n");
for (const page of PAGES) {
  for (const lang of LANGS) {
    await checkOne(page, lang);
  }
}

await browser.close();

console.log(`\n========================================`);
console.log(`PASS: ${pass} / ${pass + fail}`);
// ⚠ 必须真的输出「结果：N passed」—— 门禁崩掉却报全绿 = 没有门禁
// （记忆「崩的门禁不是门禁」）。上面的 PASS 行是给人看的，这一行是给
// 「跑门禁只看这一行」的自动化用的。
console.log(`结果：${pass} passed / ${fail} failed`);
if (fail > 0) {
  console.log(`FAIL: ${fail}`);
  console.log(JSON.stringify(fails, null, 2));
  process.exit(1);
}
console.log("All checks green.");
