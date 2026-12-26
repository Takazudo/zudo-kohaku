import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
try {
  for (const width of [390, 1023, 1024, 1440]) {
    const page = await browser.newPage({
      baseURL: "http://127.0.0.1:3131",
      viewport: { width, height: width === 390 ? 844 : 1000 },
      colorScheme: width === 390 || width === 1024 ? "dark" : "light",
    });
    page.setDefaultTimeout(6000);
    for (const route of ["/docs/project/", "/docs/components/", "/docs/verification/"]) {
      assert.equal((await page.goto(route)).status(), 200);
      await page.locator("main h1").first().waitFor();
      const metrics = await page.evaluate(async () => {
        await document.fonts.ready;
        const article = document.querySelector("main article");
        return [document.documentElement.lang, document.documentElement.scrollWidth,
          article.clientWidth, getComputedStyle(article).color];
      });
      console.log(width, route, metrics);
      assert.equal(metrics[0], "ja");
      assert.equal(metrics[1], width);
      assert(metrics[2] > 200 && metrics[2] <= width);
    }
    await page.locator("[data-open-search]").filter({visible:true}).first().click();
    const search = page.locator("[data-search-dialog] input");
    await search.fill("Kohaku");
    await page.locator("[data-search-dialog] a").first().waitFor();
    await search.fill("no-match-kohaku-987654321");
    await page.getByText("検索結果が見つかりませんでした。").first().waitFor();
    await page.keyboard.press("Escape");
    assert.equal((await page.goto("/missing-kohaku-route/")).status(), 404);
    await page.close();
  }
} finally {
  await browser.close();
}
