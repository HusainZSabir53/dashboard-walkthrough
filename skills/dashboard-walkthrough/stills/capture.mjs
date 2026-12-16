// Capture real screens of a running app as 3x stills, plus the boxes of the elements to highlight.
//   const cap = await startCapture({ out: "walkthrough/shots", baseUrl: "http://localhost:3000" });
//   await cap.page.goto(cap.baseUrl + "/"); await cap.fit(); await cap.shot("home");
//   await cap.rec("home", { card: () => cap.tbox("Welcome back", 1), save: () => cap.sbox("button[type=submit]") });
//   await cap.burst("search", async (b) => { await b.type(cap.page.locator("#search"), "Jun"); await b.hold(0.5); });
//   await cap.close();
// Boxes are [x, y, w, h] in CSS px of the full-page shot, which is what spec rects use.
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const LIB = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "lib", "walkthrough.js");
const req = createRequire(LIB);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// readOnly (default): the page may only read. Any other request is aborted unless its path ends with one of `allow`
// (e.g. the sign-in call), so taking shots on a shared or production site never changes its data.
export async function startCapture({ out, baseUrl = "", width = 1440, height = 900, readOnly = true, allow = [], storageState, headless = true }) {
  req("./walkthrough.js").ensureDeps();
  const { chromium } = req("playwright");
  mkdirSync(out, { recursive: true });
  const boxesFile = path.join(out, "boxes.json");
  const boxes = existsSync(boxesFile) ? JSON.parse(readFileSync(boxesFile, "utf8")) : {};
  const browser = await chromium.launch({ headless });
  const context = await browser.newContext({ deviceScaleFactor: 3, viewport: { width, height }, storageState });
  if (readOnly) {
    await context.route("**/*", (route) => {
      const r = route.request(), m = r.method(), p = new URL(r.url()).pathname;
      if (["GET", "HEAD", "OPTIONS"].includes(m) || allow.some((a) => p.endsWith(a))) return route.continue();
      console.log("BLOCKED", m, p); return route.abort();
    });
  }
  const page = await context.newPage();

  // CSS zoom on <html>/<body> scales getBoundingClientRect; multiply it back so boxes match the shot.
  const zoomOf = () => (parseFloat(getComputedStyle(document.documentElement).zoom) || 1) * (parseFloat(getComputedStyle(document.body).zoom) || 1);

  // Smallest visible element whose text equals (exact) or starts with `text`, then `up` parents.
  const tbox = (text, up = 0, opts = {}) => page.evaluate(([text, up, opts, zsrc]) => {
    const all = [...document.querySelectorAll(opts.sel || "body *")].filter((e) => {
      const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
      const t = (e.innerText || "").trim().replace(/\s+/g, " ");
      return opts.exact ? t === text : t.startsWith(text);
    });
    if (!all.length) return null;
    const area = (e) => { const r = e.getBoundingClientRect(); return r.width * r.height; };
    all.sort((a, b) => area(a) - area(b));
    let e = all[opts.nth || 0];
    for (let k = 0; k < up; k++) e = e.parentElement;
    const r = e.getBoundingClientRect(), z = new Function("return (" + zsrc + ")()")();
    return [r.x, r.y, r.width, r.height].map((v) => Math.round(v * z));
  }, [text, up, opts, zoomOf.toString()]);

  const sbox = (sel, nth = 0) => page.evaluate(([sel, nth, zsrc]) => {
    const e = document.querySelectorAll(sel)[nth]; if (!e) return null;
    const r = e.getBoundingClientRect(), z = new Function("return (" + zsrc + ")()")();
    return [r.x, r.y, r.width, r.height].map((v) => Math.round(v * z));
  }, [sel, nth, zoomOf.toString()]);

  // Grow the viewport until nothing scrolls, including inner scroll panes that fullPage screenshots miss.
  async function fit(minH = height) {
    await page.setViewportSize({ width, height: minH }); await sleep(600);
    for (let k = 0; k < 3; k++) {
      const extra = await page.evaluate((zsrc) => {
        const z = new Function("return (" + zsrc + ")()")();
        let m = Math.max(0, document.documentElement.scrollHeight - innerHeight / z);
        for (const el of document.querySelectorAll("*")) {
          const cs = getComputedStyle(el);
          if (/(auto|scroll)/.test(cs.overflowY) && el.scrollHeight > el.clientHeight + 2 && el.clientHeight > 200 && el.clientWidth > 600) m = Math.max(m, el.scrollHeight - el.clientHeight);
        }
        return m * z;
      }, zoomOf.toString());
      if (extra < 2) break;
      await page.setViewportSize({ width, height: Math.min(4000, page.viewportSize().height + extra) }); await sleep(700);
    }
    return page.viewportSize().height;
  }

  // Blur focus and park the mouse so no focus ring or hover state lands in the still.
  async function shot(name) {
    await page.evaluate(() => document.activeElement?.blur());
    await page.mouse.move(width - 5, 5); await sleep(500);
    await page.screenshot({ path: path.join(out, name + ".png") });
    console.log("shot", name, page.viewportSize().height);
  }

  // Measure boxes in the same page state as the shot they belong to.
  async function rec(name, map) {
    boxes[name] = boxes[name] || {};
    for (const [k, f] of Object.entries(map)) boxes[name][k] = await f().catch(() => null);
    console.log(name, JSON.stringify(boxes[name]));
    writeFileSync(boxesFile, JSON.stringify(boxes, null, 1));
  }

  // Motion as a burst of 3x frames, each taken after one small step, so playback is smooth however slow the
  // screenshots are. Writes <out>/<name>/NNNN.png + frames.json, and <name>.png (the last frame) for the still.
  // b.frame(dt) shoots and moves the clock on by dt seconds; b.hold(s) adds time with no new frame;
  // b.type(locator, text) types one letter per frame; b.animate(trigger) steps the CSS transitions a click starts;
  // b.run(ms) advances timers (setInterval streaming) on a page that called page.clock.install() before loading.
  async function burst(name, fn, { fps = 15 } = {}) {
    const dir = path.join(out, name); mkdirSync(dir, { recursive: true });
    const frames = []; let t = 0;
    const frame = async (dt = 1 / fps) => {
      const file = String(frames.length).padStart(4, "0") + ".png";
      await page.screenshot({ path: path.join(dir, file) }); frames.push({ file, t: +t.toFixed(3) }); t += dt;
    };
    const b = {
      frame, hold: async (sec) => { t += sec; },
      async type(locator, text, cps = 14) {
        await locator.click(); await page.mouse.move(width - 5, 5); await frame();
        for (const ch of text) { await page.keyboard.type(ch); await frame(1 / cps); }
      },
      async animate(trigger, n = 12) {
        await frame();
        await trigger();
        const ms = await page.evaluate(() => {
          document.body.offsetWidth;   // start any pending transitions
          const as = document.getAnimations(); as.forEach((a) => { a.pause(); a.currentTime = 0; });
          return Math.max(0, ...as.map((a) => a.effect.getComputedTiming().endTime || 0));
        });
        for (let k = 1; k <= n; k++) {
          await page.evaluate((v) => document.getAnimations().forEach((a) => { a.currentTime = v; }), (ms * k) / n);
          await frame(ms / n / 1000);
        }
        await page.evaluate(() => document.getAnimations().forEach((a) => a.finish()));
      },
      async run(ms, steps = Math.round((ms / 1000) * fps)) {
        await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1));   // timers move only with the frames
        for (let k = 0; k < steps; k++) { await page.clock.runFor(ms / steps); await frame(ms / steps / 1000); }
      },
    };
    await fn(b);
    if (!frames.length) await frame();
    const last = frames[frames.length - 1];
    writeFileSync(path.join(dir, "frames.json"), JSON.stringify({ frames, length: +t.toFixed(3) }, null, 1));
    writeFileSync(path.join(out, name + ".png"), readFileSync(path.join(dir, last.file)));
    console.log("burst", name, frames.length, "frames,", t.toFixed(2), "s");
  }

  return { browser, context, page, baseUrl, boxes, tbox, sbox, fit, shot, rec, burst, sleep, close: () => browser.close() };
}
