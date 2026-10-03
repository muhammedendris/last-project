const ORIGIN = "http://localhost:5184";
const WIDTHS = [360, 414, 768, 1024, 1440];

async function signIn(page, email) {
  await page.goto(`${ORIGIN}/login`);
  await page.waitForSelector('input[type="password"]', { timeout: 20000 });
  await page.locator('input[type="email"], input[name="email"]').first().fill(email);
  await page.locator('input[type="password"]').first().fill("Demo1234!");
  await page.locator('button[type="submit"]').first().click();
  await page.waitForURL((u) => !String(u).includes("/login"), { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(1800);
}

// Report horizontal overflow plus which elements are the culprits.
async function measure(page) {
  return page.evaluate(() => {
    const doc = document.documentElement;
    const overflow = doc.scrollWidth - doc.clientWidth;
    const culprits = [];
    if (overflow > 1) {
      const limit = doc.clientWidth;
      document.querySelectorAll("main *").forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.right > limit + 1) {
          // Skip elements inside a deliberately scrollable container.
          let p = el.parentElement;
          let scrollable = false;
          while (p && p !== document.body) {
            const s = getComputedStyle(p);
            if (s.overflowX === "auto" || s.overflowX === "scroll") { scrollable = true; break; }
            p = p.parentElement;
          }
          if (!scrollable) {
            culprits.push({
              tag: el.tagName.toLowerCase(),
              cls: (el.className || "").toString().slice(0, 90),
              right: Math.round(r.right),
            });
          }
        }
      });
    }
    return { overflow, culprits: culprits.slice(0, 5) };
  });
}

export default async function run(page) {
  const out = {};

  const CASES = [
    ["admin@wcpms.local", ["/platform"]],
    ["admin@acme.demo", ["/dashboard", "/projects", "/expenses", "/bidding", "/payments",
                         "/documents", "/reports", "/billing", "/users"]],
    ["engineer@buildright.demo", ["/dashboard", "/workforce", "/materials", "/projects"]],
  ];

  for (const [email, paths] of CASES) {
    await signIn(page, email);
    for (const path of paths) {
      await page.goto(ORIGIN + path);
      await page.waitForTimeout(1400);
      for (const w of WIDTHS) {
        await page.setViewportSize({ width: w, height: 900 });
        await page.waitForTimeout(350);
        const m = await measure(page);
        if (m.overflow > 1) {
          out[`${path} @${w}`] = m;
        }
      }
      await page.setViewportSize({ width: 1440, height: 900 });
    }
  }
  return Object.keys(out).length ? out : { clean: "no horizontal overflow at any width" };
}
