import assert from "node:assert/strict";
import { existsSync, readdirSync } from "node:fs";
import { chromium } from "playwright-core";

const routes = ["/docs/project/", "/docs/components/", "/docs/verification/"];
if (existsSync("doc/dist/r01")) routes.push("/docs/architecture/bom/", "/docs/project/revisions/");
const records = "docs/components/records";
for (const dir of readdirSync("doc/dist/" + records, { withFileTypes: true })) {
  if (dir.isDirectory()) routes.push(`/${records}/${dir.name}/`);
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
try {
  for (const width of [390, 1023, 1024, 1440]) {
    const page = await browser.newPage({
      baseURL: "http://127.0.0.1:3131",
      viewport: { width, height: width === 390 ? 844 : 1000 },
      colorScheme: width === 390 || width === 1024 ? "dark" : "light",
    });
    page.setDefaultTimeout(6000);
    for (const route of routes) {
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
      if (route.endsWith("/bom/")) {
        const table = page.locator("article table").first();
        assert((await table.innerText()).includes("C5440667"));
        if (width === 390) {
          assert(await table.evaluate(el => {
            for (; el && el.tagName !== "BODY"; el = el.parentElement) {
              if (el.scrollWidth > el.clientWidth && /auto|scroll/.test(getComputedStyle(el).overflowX)) {
                el.scrollLeft = 50;
                return el.scrollLeft > 0;
              }
            }
            return false;
          }), "BOM must scroll inside the article");
        }
      }
      if (route.endsWith("/revisions/")) {
        for (const file of ["kohaku-r01.pdf", "kohaku-r01-bom.csv"]) {
          const link = page.locator(`article a[href="/r01/${file}"]`).first();
          await link.waitFor();
          assert.equal((await page.request.get(await link.getAttribute("href"))).status(), 200);
        }
      }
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
