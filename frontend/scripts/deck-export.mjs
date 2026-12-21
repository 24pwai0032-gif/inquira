// Renders the HTML pitch deck: one PNG per slide (to check it) and a PDF (to present or send).
//
//   node scripts/deck-export.mjs ../docs/pitch/deck.html --pdf ../docs/pitch/inquira-pitch.pdf --png ./shots/deck

import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

import puppeteer from "puppeteer-core";

const args = process.argv.slice(2);
const opt = (name) => {
  const i = args.indexOf(`--${name}`);
  return i === -1 ? null : args[i + 1];
};
const deck = pathToFileURL(resolve(args[0])).href;
const pdf = opt("pdf");
const png = opt("png");
const chrome = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, defaultViewport: { width: 1920, height: 1080 } });
try {
  const page = await browser.newPage();
  await page.goto(deck, { waitUntil: "networkidle0" });
  await page.evaluate(() => document.fonts.ready);
  const count = await page.$$eval(".slide", (s) => s.length);
  if (png) {
    mkdirSync(png, { recursive: true });
    for (let n = 1; n <= count; n++) {
      await page.evaluate((k) => window.show(k - 1), n);
      await page.screenshot({ path: join(png, `slide-${String(n).padStart(2, "0")}.png`) });
    }
    console.log(`${count} slides as PNG in ${png}`);
  }
  if (pdf) {
    await page.emulateMediaType("print");
    await page.pdf({ path: pdf, width: "1920px", height: "1080px", printBackground: true, pageRanges: "" });
    console.log(`PDF: ${pdf}`);
  }
} finally {
  await browser.close();
}
