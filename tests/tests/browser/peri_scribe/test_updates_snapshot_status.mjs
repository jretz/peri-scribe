import {
  test, expect, update, openedAt
} from "../../../helpers/browser/updates.mjs";

test.use({ reuseContext: true });

for (const width of [736, 320]) {
  for (const colorScheme of ["light", "dark"]) {
    test(`snapshot status keeps both notices readable at ${width}px in ${colorScheme}`,
      async ({ viewer }) => {
        const page = viewer.page;
        const records = [update("Timber", 10)];
        const generatedAt = new Date(openedAt.getTime() - 402 * 60000).toISOString();
        let rejectRequests = false;
        await page.setViewportSize({ width, height: 740 });
        await page.emulateMedia({ colorScheme });
        await page.route("**/updates.json", async route => {
          if (rejectRequests) {
            await route.abort("failed");
          } else {
            await route.fulfill({
              contentType: "application/json",
              headers: { ETag: '"stale"' },
              json: { version: 1, generated_at: generatedAt, updates: records }
            });
          }
        });
        await viewer.open(records);
        const staleStatus = page.locator("#snapshot-status");
        await expect(staleStatus).toBeVisible();
        await expect(staleStatus).toHaveAttribute("role", "alert");
        await expect(staleStatus).toHaveText(
          "Updates are out of date The latest data is 6 hours 42 minutes old.");
        await expect(viewer.row("Timber")).toBeVisible();
        await expect(page.locator(".snapshot time"))
          .toHaveAttribute("datetime", generatedAt);

        rejectRequests = true;
        await page.clock.fastForward(60001);
        const responseStatus = page.locator("#response-status");
        await expect(responseStatus).toBeVisible();
        await expect(staleStatus).toBeVisible();
        const staleBounds = await staleStatus.boundingBox();
        const responseBounds = await responseStatus.boundingBox();
        expect(staleBounds.y + staleBounds.height <= responseBounds.y ||
          responseBounds.y + responseBounds.height <= staleBounds.y).toBe(true);
        for (const notice of [staleStatus, responseStatus]) {
          const bounds = await notice.boundingBox();
          expect(bounds.x).toBeGreaterThanOrEqual(0);
          expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
          expect(await notice.evaluate(node =>
            node.scrollWidth <= node.clientWidth)).toBe(true);
        }
        expect(await staleStatus.evaluate(node =>
          getComputedStyle(node).backgroundColor)).not.toBe(
          await responseStatus.evaluate(node => getComputedStyle(node).backgroundColor));
        expect(await page.evaluate(() =>
          document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      });
  }
}
