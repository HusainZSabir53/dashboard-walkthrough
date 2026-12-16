// Stills tour, step 1: capture the screens and the boxes to highlight. Run: node walkthrough/capture.mjs
import { startCapture } from "../.claude/skills/dashboard-walkthrough/skills/dashboard-walkthrough/stills/capture.mjs";

const cap = await startCapture({ out: new URL("./shots", import.meta.url).pathname, baseUrl: "http://localhost:3000", allow: ["/api/auth/sign-in"] });
const { page } = cap;
try {
  await page.goto(cap.baseUrl + "/login");
  await page.getByLabel("Email").fill("demo@example.test");
  await page.getByLabel("Password").fill("demo-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/orders");

  await cap.fit(); await cap.shot("orders");
  await cap.rec("orders", {
    filters: () => cap.sbox('[data-testid="order-filters"]'),
    late: () => cap.tbox("Late", 2, { exact: true }),
  });

  await cap.page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("link", { name: /^#10/ }).first().click();
  await page.getByRole("heading", { name: /Order #/ }).waitFor();
  await cap.fit(); await cap.shot("order");
  await cap.rec("order", {
    items: () => cap.sbox("table"),
    ship: () => cap.tbox("Ship order", 0, { exact: true, sel: "button" }),
  });
} finally { await cap.close(); }
