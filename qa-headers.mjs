// Phone-viewport QA for the two headers: the landing nav and the app topbar.
export default async function run(page, ui) {
  const out = {};
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto("http://localhost:5191/", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(600);

  // --- Landing header, collapsed ------------------------------------------
  const collapsed = await ui.snapshot();
  out.landing_collapsed_refs = collapsed;
  await page.screenshot({ path: "qa-landing-collapsed.png" });

  // Nothing may overflow the viewport horizontally.
  out.landing_h_overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth
  );

  const burger = collapsed.match(/@(e\d+) button "Open menu"/)?.[1];
  out.hamburger_found = Boolean(burger);
  if (!burger) return out;

  // --- Landing header, expanded -------------------------------------------
  await ui.click("@" + burger);
  await page.waitForTimeout(400);
  const expanded = await ui.snapshot({ full: true });
  out.landing_expanded_tree = expanded;
  await page.screenshot({ path: "qa-landing-expanded.png" });

  out.panel_items = ["Features", "Workflow", "Pricing", "Sign in", "Get started"].filter(
    (t) => expanded.includes(t)
  );
  out.landing_h_overflow_expanded = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth
  );

  // --- App topbar (needs a session) ---------------------------------------
  await page.goto("http://localhost:5191/login", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(500);
  await page.locator('input[type="email"]').fill("admin@acme.demo");
  await page.locator('input[type="password"]').fill("Demo1234!");
  await page.locator('button[type="submit"]').click();
  await page.waitForURL(/dashboard/, { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(1500);
  out.url_after_login = page.url();

  out.topbar_h_overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth
  );
  await page.screenshot({ path: "qa-topbar.png" });

  // Open the notifications panel and confirm it stays inside the viewport.
  const bar = await ui.snapshot();
  out.topbar_refs = bar;
  const bell = bar.match(/@(e\d+) button "Notifications"/)?.[1];
  if (bell) {
    await ui.click("@" + bell);
    await page.waitForTimeout(700);
    out.notif_panel_box = await page.evaluate(() => {
      const panels = [...document.querySelectorAll("header div.absolute")];
      const p = panels.find((el) => el.offsetWidth > 200);
      if (!p) return null;
      const r = p.getBoundingClientRect();
      return { left: Math.round(r.left), right: Math.round(r.right), vw: window.innerWidth };
    });
    await page.screenshot({ path: "qa-topbar-notif.png" });
  }

  return out;
}
