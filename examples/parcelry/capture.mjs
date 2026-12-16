import { startCapture } from "../../skills/dashboard-walkthrough/stills/capture.mjs";
const cap = await startCapture({ out: new URL("./shots", import.meta.url).pathname, baseUrl: process.env.BASE_URL || "http://localhost:8767" });
const { page } = cap; const go = async (p) => { await page.setViewportSize({ width: 1440, height: 900 }); await page.goto(cap.baseUrl + p); await cap.sleep(400); };
try {
  await go("/dashboard.html"); await cap.fit(); await cap.shot("dashboard");
  await cap.rec("dashboard", { kpis: () => cap.sbox(".kpis, .kpi-grid, .grid"), late: () => cap.sbox(".kpi.late"), chart: () => cap.tbox("Weekly orders", 2), lateCard: () => cap.tbox("Late orders", 2, { exact: true }) });

  await go("/orders.html");
  await cap.rec("search", { search: () => cap.sbox("#search"), rows: () => cap.sbox("table") });
  await cap.burst("search", async (b) => { await b.type(page.locator("#search"), "Jun"); await b.hold(0.8); });
  await cap.rec("search", { rows2: () => cap.sbox("table") });

  await go("/order.html"); await cap.shot("order");
  await cap.rec("order", { items: () => cap.tbox("Items", 2, { exact: true }), low: () => cap.tbox("2 left", 0, { exact: true }), tlbtn: () => cap.sbox("#open-timeline"), ship: () => cap.sbox("#ship") });
  await cap.burst("timeline", async (b) => { await b.animate(() => page.click("#open-timeline")); await b.hold(0.6); });
  await cap.rec("timeline", { panel: () => cap.sbox("#panel"), events: () => cap.sbox("ul.tl") });
  await page.click("#close-timeline"); await cap.sleep(800);
  await page.click("#ship"); await cap.sleep(300); await cap.shot("dialog");
  await cap.rec("dialog", { dialog: () => cap.sbox("#dialog"), book: () => cap.sbox("#book") });

  await page.clock.install();
  await go("/assistant.html");
  await cap.rec("assistant", { ask: () => cap.sbox("#ask"), send: () => cap.sbox("#send") });
  await cap.burst("assistant", async (b) => {
    await b.type(page.locator("#ask"), "Why are orders late today?", 18);
    await page.click("#send"); await page.mouse.move(1435, 5); await b.frame(0.25);
    await b.run(3600, 36); await b.hold(0.8);
  });
  await cap.rec("assistant", { reply: () => cap.sbox("#msgs .msg.bot:last-child .bubble"), msgs: () => cap.sbox("#msgs") });
} finally { await cap.close(); }
