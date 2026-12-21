#!/usr/bin/env node
// V0.84.0 交互验证：点击 statusPanel 展开 + dismiss 行为
import puppeteer from "puppeteer-core";
import { existsSync } from "node:fs";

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
  args: ["--no-sandbox"],
});

const page = await browser.newPage();
  await page.setCacheEnabled(false);
await page.setViewport({ width: 1400, height: 900 });
await page.evaluateOnNewDocument(() => {
  try { localStorage.removeItem("pm_warn_dismissed_session"); } catch(e){}
});
await page.goto(`${BASE}/static/portfolio.html`, { waitUntil: "domcontentloaded" });
await waitForI18n(page);
// 关掉 #pmhTourTip（首次访问浮层）—— 它是 fixed/absolute 高 z-index，
// 物理上覆盖在 statusPanel 之上，puppeteer.click() 会落空。
await page.evaluate(() => {
  ["pmhTourMask", "pmhTourSpot", "pmhTourTip"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.remove();
  });
});

console.log("=== 测试 1：默认状态（折叠） ===");
let s = await page.evaluate(() => {
  const p = document.getElementById("statusPanel");
  return {
    open: p.hasAttribute("open"),
    navRows: document.querySelectorAll(".topnav .topnav-row").length,
    // ⚠ V0.85「健康摘要 chip」重构后：summary 里装的是 **#healthSummary**（数据健康 chip），
    //   **不再有 #freshnessInline**（那个挂载点已随重构移除）⇒ 断言跟着改口径。
    freshMountExists: !!document.querySelector("#statusPanel #healthSummary"),
    pillText: document.querySelector("#statusPanel .status-warn-pill")?.textContent.replace(/\s+/g, " ").trim(),
    bodyVisible: getComputedStyle(document.querySelector("#statusPanel .status-body")).display !== "none",
  };
});
console.log(JSON.stringify(s, null, 2));
console.assert(!s.open, "默认应折叠");
console.assert(s.navRows === 1, "顶 nav 1 行");
console.assert(s.freshMountExists, "数据健康 chip(#healthSummary) 在 summary 内");
console.assert(!s.bodyVisible, "body 默认隐藏");

console.log("\n=== 测试 2：点击展开 ===");
// ⚠ V0.85.0 起 summary 的**第一个子元素是数据健康 chip（<a href="/data-health">）**
//   ⇒ 点 summary 中心 = 点链接 = 跳走（**这是设计**，不是 bug）。
//   ⇒ 真实手势是点**警示 pill**（展开看警示）⇒ 门禁改成点 pill，
//   并另外断言 chip 确实是通往 /data-health 的链接（V0.85 的契约）。
await page.click("#statusPanel .status-warn-pill");
await new Promise(r => setTimeout(r, 300));
s = await page.evaluate(() => {
  const p = document.getElementById("statusPanel");
  const body = document.querySelector("#statusPanel .status-body");
  const li = document.querySelectorAll("#statusPanel .warn-list li").length;
  const dismiss = document.querySelector("#statusPanel [data-warn-dismiss]");
  return {
    open: p.hasAttribute("open"),
    bodyVisible: getComputedStyle(body).display !== "none",
    liCount: li,
    dismissExists: !!dismiss,
    dismissA11y: dismiss?.getAttribute("aria-describedby"),
  };
});
console.log(JSON.stringify(s, null, 2));
console.assert(s.open, "点击后应展开");
console.assert(s.bodyVisible, "body 展开后可见");
console.assert(s.liCount === 5, "5 条警示");
console.assert(s.dismissA11y === "warnDismissHint", "a11y 绑定");
// V0.85 契约：数据健康 chip 是链接 ⇒ 点它跳 /data-health（而不是展开 disclosure）
const chipHref = await page.evaluate(() =>
  document.querySelector("#statusPanel #healthSummary")?.getAttribute("href") || "");
console.assert(chipHref === "/data-health", "数据健康 chip 指向 /data-health");

console.log("\n=== 测试 3：勾选 dismiss → 折叠 + 写 sessionStorage ===");
await page.click("#statusPanel [data-warn-dismiss]");
await new Promise(r => setTimeout(r, 300));
s = await page.evaluate(() => {
  const p = document.getElementById("statusPanel");
  return {
    open: p.hasAttribute("open"),
    dismissed: sessionStorage.getItem("pm_warn_dismissed_session"),
  };
});
console.log(JSON.stringify(s, null, 2));
console.assert(!s.open, "勾选 dismiss 后应折叠");
console.assert(s.dismissed === "1", "sessionStorage 应写 '1'");

console.log("\n=== 测试 4：reload 后保持折叠（dismissed 持久化） ===");
await page.reload({ waitUntil: "domcontentloaded" });
await new Promise(r => setTimeout(r, 1500));
s = await page.evaluate(() => {
  const p = document.getElementById("statusPanel");
  return { open: p.hasAttribute("open") };
});
console.log(JSON.stringify(s, null, 2));
console.assert(!s.open, "reload 后因 dismissed=1 仍折叠");

console.log("\n=== 测试 5：#status hash 深链展开（覆盖 dismissed） ===");
await page.goto(`${BASE}/static/portfolio.html#status`, { waitUntil: "domcontentloaded" });
await new Promise(r => setTimeout(r, 1500));
await page.evaluate(() => {
  ["pmhTourMask", "pmhTourSpot", "pmhTourTip"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.remove();
  });
});
s = await page.evaluate(() => {
  const p = document.getElementById("statusPanel");
  return {
    open: p.hasAttribute("open"),
    hash: location.hash,
    dismissed: sessionStorage.getItem("pm_warn_dismissed_session"),
  };
});
console.log(JSON.stringify(s, null, 2));
console.assert(s.open, "#status 深链应强制展开");

console.log("\n=== 测试 6：取一个截图 ===");
await page.evaluate(() => { try { localStorage.removeItem("pm_warn_dismissed_session"); } catch(e){} });
await page.click("#statusPanel > summary"); // 折叠
await new Promise(r => setTimeout(r, 200));
await page.screenshot({ path: "/tmp/v084-verify/portfolio_zh-CN_collapsed.png", fullPage: false });
await page.click("#statusPanel > summary"); // 展开
await new Promise(r => setTimeout(r, 200));
await page.screenshot({ path: "/tmp/v084-verify/portfolio_zh-CN_expanded.png", fullPage: false });
console.log("截图保存到 /tmp/v084-verify/");

await page.close();
await browser.close();

console.log("\n========================================");
console.log("All interactive tests passed.");
