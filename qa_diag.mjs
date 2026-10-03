const ORIGIN = "http://localhost:5184";

async function signIn(page, email) {
  await page.goto(`${ORIGIN}/login`);
  await page.waitForSelector('input[type="password"]', { timeout: 20000 });
  await page.locator('input[type="email"], input[name="email"]').first().fill(email);
  await page.locator('input[type="password"]').first().fill("Demo1234!");
  await page.locator('button[type="submit"]').first().click();
  await page.waitForURL((u) => !String(u).includes("/login"), { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(1800);
}

// Walk the whole tree (not just main) and report every element extending past
// the viewport, with its scrollWidth vs clientWidth so we can tell a genuine
// blowout from a deliberately-scrollable container.
async function diagnose(page) {
  return page.evaluate(() => {
    const doc = document.documentElement;
    const limit = doc.clientWidth;
    const rows = [];
    document.querySelectorAll("body *").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && Math.round(r.right) > limit + 1) {
        const s = getComputedStyle(el);
        rows.push({
          tag: el.tagName.toLowerCase(),
          cls: (el.className || "").toString().replace(/\s+/g, " ").slice(0, 70),
          right: Math.round(r.right),
          w: Math.round(r.width),
          scrollW: el.scrollWidth,
          ovx: s.overflowX,
          minW: s.minWidth,
        });
      }
    });
    return {
      viewport: limit,
      docScroll: doc.scrollWidth,
      overflow: doc.scrollWidth - limit,
      offenders: rows.slice(0, 12),
    };
  });
}

export default async function run(page) {
  const out = {};

  await signIn(page, "admin@wcpms.local");
  for (const w of [360, 768]) {
    await page.setViewportSize({ width: w, height: 900 });
    await page.goto(`${ORIGIN}/platform`);
    await page.waitForTimeout(1800);
    out[`platform@${w}`] = await diagnose(page);
  }

  await signIn(page, "admin@acme.demo");
  for (const [path, w] of [["/reports", 768], ["/dashboard", 768], ["/users", 360]]) {
    await page.setViewportSize({ width: w, height: 900 });
    await page.goto(ORIGIN + path);
    await page.waitForTimeout(1600);
    out[`${path}@${w}`] = await diagnose(page);
  }
  return out;
}
