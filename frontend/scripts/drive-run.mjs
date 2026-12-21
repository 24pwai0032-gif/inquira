// Drives one real research run through the UI, like a first-time user would, with the installed
// Chrome (puppeteer-core). It types the question, taps the first suggested answer for each
// clarifying question, approves the plan, waits for the report, opens it and checks every export.
//
// USES REAL QUOTA: one run costs about 16 to 25 Groq requests and a few Tavily searches. Use it
// at phase gates and to record demo replays only.
//
//   node scripts/drive-run.mjs --base http://localhost:3000 --api http://localhost:8000/api \
//     --out ./shots --question "What does research say about AI tutors and student learning?"
//
// --run r_123 picks up a run that is already going (or paused) instead of starting one.

import { mkdirSync } from "node:fs";
import { join } from "node:path";

import puppeteer from "puppeteer-core";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i === -1 ? fallback : args[i + 1];
};
const base = opt("base", "http://localhost:3000");
const api = opt("api", "http://localhost:8000/api");
const out = opt("out", "./shots");
const existing = opt("run", null);
const question = opt("question", "What does research say about AI tutors and student learning?");
const [width, height] = opt("size", "1366x768").split("x").map(Number);
const every = Number(opt("every", "20")) * 1000;
const limit = Number(opt("timeout", "720")) * 1000;
const chrome = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";

mkdirSync(out, { recursive: true });
const started = Date.now();
const log = (msg) => console.log(`[${String(Math.round((Date.now() - started) / 1000)).padStart(4)}s] ${msg}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, defaultViewport: { width, height } });
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
let shot = 0;
const snap = async (label) => {
  const file = join(out, `${String(++shot).padStart(2, "0")}-${label}.png`);
  await page.screenshot({ path: file });
  log(`screenshot ${file}`);
};

/** Click the first visible button or link whose text starts with `text`. */
async function click(text, selector = "button, a") {
  const handle = await page.waitForFunction(
    (sel, t) => [...document.querySelectorAll(sel)].find((el) => el.textContent?.trim().startsWith(t) && !el.disabled && el.offsetParent),
    { timeout: 60_000 },
    selector,
    text,
  );
  await handle.asElement().click();
}

// a reload (the dev server restarting, a reconnect) destroys the page context: just look again
const textOnPage = (t) => page.evaluate((s) => document.body?.innerText.includes(s) ?? false, t).catch(() => false);

try {
  // 1. Ask
  if (existing) {
    await page.goto(`${base}/run/${existing}`, { waitUntil: "networkidle2" });
  } else {
    await page.goto(`${base}/new`, { waitUntil: "networkidle2" });
    await page.type("textarea", question, { delay: 15 });
    await snap("new");
    await click("Start research");
    await page.waitForFunction(() => location.pathname.startsWith("/run/"), { timeout: 30_000 });
  }
  const runId = page.url().split("/run/")[1].split(/[?#]/)[0];
  log(`run ${runId}`);

  // 2. Clarify (the Clarifier may also decide the question is clear and skip this)
  let clarified = false;
  let planned = false;
  let lastShot = Date.now();
  let report = null;
  while (Date.now() - started < limit) {
    if (!clarified && (await textOnPage("A few quick questions first"))) {
      await sleep(600);
      await snap("clarify");
      await page.evaluate(() => {
        for (const item of document.querySelectorAll("form ol > li")) item.querySelector("button")?.click();
      });
      await sleep(300);
      await snap("clarify-answered");
      await click("Continue");
      clarified = true;
      log("answered the clarifying questions");
    }
    if (!planned && (await textOnPage("Check the plan"))) {
      await sleep(600);
      await snap("plan");
      await click("Approve and start research");
      planned = true;
      log("approved the plan");
    }
    if (await textOnPage("Open report")) {
      await sleep(1500);
      await snap("done");
      report = await page.evaluate(() => [...document.querySelectorAll("a")].find((a) => a.textContent?.includes("Open report"))?.getAttribute("href"));
      break;
    }
    if ((await textOnPage("The run stopped")) || (await textOnPage("The run was stopped"))) {
      await snap("failed");
      throw new Error("the run failed, see the screenshot");
    }
    if (Date.now() - lastShot > every) {
      await snap("live");
      lastShot = Date.now();
    }
    await sleep(1000);
  }
  if (!report) throw new Error("no report before the time limit");
  log(`report ${report}`);

  // 3. Read the report
  await page.goto(`${base}${report}`, { waitUntil: "networkidle2" });
  await sleep(1500);
  await snap("report");
  const cite = await page.$("a.cite");
  if (cite) {
    await cite.hover();
    await sleep(800);
    await snap("citation-hover");
  }

  // 4. Exports
  const reportId = report.split("/report/")[1];
  for (const fmt of ["md", "pdf", "docx"]) {
    const res = await fetch(`${api}/reports/${reportId}/export?format=${fmt}`);
    const bytes = (await res.arrayBuffer()).byteLength;
    log(`export ${fmt}: ${res.status} ${res.headers.get("content-type")} ${bytes} bytes, ${res.headers.get("content-disposition")}`);
    if (!res.ok || bytes < 500) throw new Error(`export ${fmt} failed`);
  }
  log(`done in ${Math.round((Date.now() - started) / 1000)}s`);
} finally {
  if (errors.length) log(`browser console errors:\n  ${[...new Set(errors)].slice(0, 8).join("\n  ")}`);
  await browser.close();
}
