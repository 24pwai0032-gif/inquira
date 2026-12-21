// Screenshots of the running app with the installed Chrome (puppeteer-core, no browser download).
//
//   node scripts/shots.mjs --base http://localhost:3000 --out ./shots --size 1366x768 \
//     /  "/run/r_123?replay=1&speed=6@9000"  /report/rep_123
//
// Each path may end with @<ms>: how long to wait after loading before the screenshot, and then
// with @<px> to scroll the page down first ("/report/rep_1@2000@1800"), and then with
// @<selector> to hover the match with the longest text (the citation with most sources:
// "/report/rep_1@2000@0@a.cite").
// CHROME_PATH overrides the browser location.

import { mkdirSync } from "node:fs";
import { join } from "node:path";

import puppeteer from "puppeteer-core";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  if (i === -1) return fallback;
  const [value] = args.splice(i, 2).slice(1);
  return value;
};
const base = opt("base", "http://localhost:3000");
const out = opt("out", "./shots");
const [width, height] = opt("size", "1366x768").split("x").map(Number);
const full = opt("full", "no") === "yes";
const chrome = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";

mkdirSync(out, { recursive: true });
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, defaultViewport: { width, height } });
try {
  for (const spec of args) {
    const [path, wait, scroll, hover] = spec.split("@");
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await page.goto(base + path, { waitUntil: "networkidle2", timeout: 60_000 }).catch(() => {});
    await new Promise((r) => setTimeout(r, Number(wait ?? 1500)));
    if (scroll && Number(scroll)) {
      await page.evaluate((y) => window.scrollTo(0, y), Number(scroll));
      await new Promise((r) => setTimeout(r, 400));
    }
    if (hover) {
      const target = await page.evaluateHandle((sel) => {
        const all = [...document.querySelectorAll(sel)];
        const el = all.sort((a, b) => (b.textContent?.length ?? 0) - (a.textContent?.length ?? 0))[0];
        el?.scrollIntoView({ block: "center" });
        return el;
      }, hover);
      const el = target.asElement();
      if (el) {
        await new Promise((r) => setTimeout(r, 300));
        await el.hover();
        await new Promise((r) => setTimeout(r, 900));
      }
    }
    const slug = path.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "") || "home";
    const name = `${width}x${height}-${slug}${scroll ? `-${scroll}` : ""}${hover ? "-hover" : ""}.png`;
    await page.screenshot({ path: join(out, name), fullPage: full });
    console.log(`${name}${errors.length ? `  console errors: ${errors.slice(0, 3).join(" | ")}` : ""}`);
    await page.close();
  }
} finally {
  await browser.close();
}
