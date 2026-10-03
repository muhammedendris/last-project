const ORIGIN = "http://localhost:5184";

export default async function run(page) {
  await page.goto(`${ORIGIN}/login`);
  await page.waitForSelector('input[type="password"]', { timeout: 20000 });
  await page.locator('input[type="email"], input[name="email"]').first().fill("admin@wcpms.local");
  await page.locator('input[type="password"]').first().fill("Demo1234!");
  await page.locator('button[type="submit"]').first().click();
  await page.waitForTimeout(2500);

  await page.setViewportSize({ width: 768, height: 900 });
  await page.goto(`${ORIGIN}/platform`);
  await page.waitForTimeout(1800);

  // Walk from the table up to <body>, printing each ancestor's box + the
  // properties that decide whether it can shrink.
  return page.evaluate(() => {
    const table = document.querySelector("table");
    const chain = [];
    let el = table;
    while (el && el !== document.documentElement) {
      const s = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      chain.push({
        tag: el.tagName.toLowerCase(),
        cls: (el.className || "").toString().replace(/\s+/g, " ").slice(0, 60),
        w: Math.round(r.width),
        scrollW: el.scrollWidth,
        clientW: el.clientWidth,
        display: s.display,
        overflowX: s.overflowX,
        minWidth: s.minWidth,
        gridCol: s.gridColumn,
      });
      el = el.parentElement;
    }
    return { viewport: document.documentElement.clientWidth, chain };
  });
}
