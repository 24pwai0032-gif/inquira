// Checks that a replay works with no internet: every request to a host other than this machine is
// blocked, then a recorded run is replayed to the end and its report opened. Also confirms the
// replay made no Groq request (GET /api/usage before and after).
//
//   node scripts/offline-check.mjs --base http://localhost:3000 --api http://localhost:8000/api --run r_123

import puppeteer from "puppeteer-core";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i === -1 ? fallback : args[i + 1];
};
const base = opt("base", "http://localhost:3000");
const api = opt("api", "http://localhost:8000/api");
const runId = opt("run", null);
const chrome = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
if (!runId) throw new Error("--run <run id> is required");

const local = (url) => ["localhost", "127.0.0.1", "[::1]"].includes(new URL(url).hostname);
const requests = async () =>
  (await (await fetch(`${api}/usage`)).json()).models.reduce((n, m) => n + m.requests, 0);

const before = await requests();
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, defaultViewport: { width: 1366, height: 768 } });
const blocked = [];
let ok = false;
try {
  const page = await browser.newPage();
  await page.setRequestInterception(true);
  page.on("request", (req) => {
    const url = req.url();
    if (url.startsWith("data:") || url.startsWith("blob:") || local(url)) return void req.continue();
    blocked.push(url);
    void req.abort("internetdisconnected");
  });
  const started = Date.now();
  await page.goto(`${base}/run/${runId}?replay=1&speed=20`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.body.innerText.includes("Open report"), { timeout: 120_000 });
  console.log(`replay finished in ${Math.round((Date.now() - started) / 1000)} s`);
  const href = await page.evaluate(() => [...document.querySelectorAll("a")].find((a) => a.textContent?.includes("Open report"))?.getAttribute("href"));
  await page.goto(`${base}${href}`, { waitUntil: "networkidle2" });
  const cites = await page.$$eval("a.cite", (els) => els.length);
  const refs = await page.$$eval("#references li", (els) => els.length);
  console.log(`report opened: ${cites} citations, ${refs} references`);
  ok = cites > 0 && refs > 0;
} finally {
  await browser.close();
}
const after = await requests();
console.log(`requests to other hosts blocked: ${blocked.length}${blocked.length ? ` (${[...new Set(blocked.map((u) => new URL(u).hostname))].join(", ")})` : ""}`);
console.log(`Groq requests during the check: ${after - before}`);
if (!ok || after !== before) process.exit(1);
console.log("offline replay: OK");
