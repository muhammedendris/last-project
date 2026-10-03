const ORIGIN = "http://localhost:5184";

export default async function run(page) {
  await page.goto(`${ORIGIN}/login`);
  await page.waitForSelector('input[type="password"]', { timeout: 20000 });
  await page.locator('input[type="email"], input[name="email"]').first().fill("admin@wcpms.local");
  await page.locator('input[type="password"]').first().fill("Demo1234!");
  await page.locator('button[type="submit"]').first().click();
  await page.waitForTimeout(2500);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${ORIGIN}/platform`);
  await page.waitForTimeout(1800);

  // Does the *page* actually pan horizontally, or is the overflow contained?
  const before = await page.evaluate(() => window.scrollX);
  await page.evaluate(() => window.scrollTo(9999, 0));
  await page.waitForTimeout(300);
  const after = await page.evaluate(() => window.scrollX);

  const filters = await page.evaluate(() => {
    const rows = [];
    document.querySelectorAll("main input, main select").forEach((el) => {
      const r = el.getBoundingClientRect();
      rows.push({
        tag: el.tagName.toLowerCase(),
        aria: el.getAttribute("aria-label") || el.id,
        left: Math.round(r.left),
        right: Math.round(r.right),
        w: Math.round(r.width),
      });
    });
    return { viewport: document.documentElement.clientWidth, rows };
  });

  return { pagePansHorizontally: after > before, scrollX: after, filters };
}
