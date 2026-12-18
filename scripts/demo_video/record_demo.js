// Records scripts/demo_video/record.html into docs/media/demo.webm and a poster image.
// Needs Playwright:  npm i playwright && npx playwright install chromium
//   node scripts/demo_video/record_demo.js
// Then convert to MP4 (H.264) for Safari, for example:
//   ffmpeg -i docs/media/demo.webm -c:v libx264 -pix_fmt yuv420p -crf 20 -movflags +faststart docs/media/demo.mp4
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "../..");
const MEDIA = path.join(ROOT, "docs", "media");
const W = 1920, H = 1080;

(async () => {
  fs.mkdirSync(MEDIA, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(require("os").tmpdir(), "demo-video-"));
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: tmp, size: { width: W, height: H } } });
  const page = await ctx.newPage();
  page.on("pageerror", e => console.error("pageerror:", e.message));
  await page.goto("file://" + path.join(__dirname, "record.html"));
  await page.waitForFunction(() => window.__posterReady);
  await page.waitForTimeout(900);
  await page.screenshot({ path: path.join(MEDIA, "demo-poster.png") });
  await page.waitForFunction(() => window.__done, null, { timeout: 10 * 60 * 1000, polling: 500 });
  const video = page.video();
  await ctx.close();
  await browser.close();
  const out = path.join(MEDIA, "demo.webm");
  fs.copyFileSync(await video.path(), out);
  console.log("wrote", path.relative(ROOT, out));
})();
