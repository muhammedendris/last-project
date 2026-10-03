const ORIGIN = "http://localhost:5184";

export default async function run(page) {
  await page.goto(`${ORIGIN}/login`);
  await page.waitForSelector('input[type="password"]', { timeout: 20000 });
  await page.locator('input[type="email"], input[name="email"]').first().fill("admin@wcpms.local");
  await page.locator('input[type="password"]').first().fill("Demo1234!");
  await page.locator('button[type="submit"]').first().click();
  await page.waitForTimeout(2500);

  const results = {};
  for (const w of [360, 768]) {
    await page.setViewportSize({ width: w, height: 900 });
    await page.goto(`${ORIGIN}/platform`);
    await page.waitForTimeout(1800);
    results[`w${w}`] = await page.evaluate(() => {
      const doc = document.documentElement;
      const limit = doc.clientWidth;
      // An element only *causes* document overflow if it sticks out past the
      // viewport AND no ancestor clips it.
      const clipped = (el) => {
        let p = el.parentElement;
        while (p) {
          const s = getComputedStyle(p);
          if (s.overflowX !== "visible" || s.overflow !== "visible") return true;
          p = p.parentElement;
        }
        return false;
      };
      const rows = [];
      document.querySelectorAll("body *").forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && Math.round(r.right) > limit + 1 && !clipped(el)) {
          const s = getComputedStyle(el);
          rows.push({
            tag: el.tagName.toLowerCase(),
            cls: (el.className || "").toString().replace(/\s+/g, " ").slice(0, 75),
            left: Math.round(r.left),
            right: Math.round(r.right),
            w: Math.round(r.width),
            pos: s.position,
          });
        }
      });
      return {
        viewport: limit,
        htmlScrollW: doc.scrollWidth,
        bodyScrollW: document.body.scrollWidth,
        overflow: doc.scrollWidth - limit,
        unclippedOffenders: rows.slice(0, 10),
      };
    });
  }
  return results;
}
