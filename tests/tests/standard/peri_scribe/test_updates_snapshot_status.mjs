import assert from "node:assert/strict";
import test from "node:test";

import * as viewer from "../../../helpers/doubles/peri_scribe/updates_page.mjs";

test("createSnapshotMonitor shows stale data on its first load", async () => {
    const page = await viewer.page({
        ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
    });

    assert.equal(page.snapshotStatus.hidden, false);
    assert.equal(page.snapshotAge.textContent, "6 hours 42 minutes");
    assert.equal(page.rendered.length, 1);
});

test("createSnapshotMonitor waits until the age exceeds six hours thirty minutes",
    async () => {
        const page = await viewer.page({
            ...viewer.snapshot(), generated_at: "2026-09-23T05:30:00Z",
        }, { ETag: '"unchanged"' });
        assert.equal(page.snapshotStatus.hidden, true);

        await page.advance(1);

        assert.equal(page.snapshotStatus.hidden, false);
        assert.equal(page.snapshotAge.textContent, "6 hours 30 minutes");
    });

test("createSnapshotMonitor ages data despite successful unchanged responses",
    async () => {
        const page = await viewer.page({
            ...viewer.snapshot(), generated_at: "2026-09-23T05:30:30Z",
        }, { ETag: '"unchanged"' });
        await page.tick();
        assert.equal(page.snapshotStatus.hidden, true);

        await page.advance(1);

        assert.equal(page.snapshotStatus.hidden, false);
        assert.equal(page.responseStatus.hidden, true);
        assert.equal(page.rendered.length, 1);
        assert.equal(page.jsonCalls.length, 1);
    });

test("createSnapshotMonitor keeps data current until its actual generation expires",
    async () => {
        const page = await viewer.page({
            ...viewer.snapshot(), generated_at: "2026-09-23T12:30:00Z",
        });

        await page.tick();

        assert.equal(page.snapshotStatus.hidden, true);
    });

for (const [description, snapshot, response] of [
    ["a network failure", viewer.snapshot(), {
        requestError: new TypeError("Connection unavailable"),
    }],
    ["an HTTP error", viewer.snapshot(), { status: 503 }],
    ["invalid JSON", viewer.snapshot(), { jsonError: new SyntaxError("Invalid JSON") }],
    ["invalid data", null, {}],
]) {
    test(`createSnapshotMonitor stays hidden without displayed data: ${description}`,
        async () => {
            const page = await viewer.page(snapshot, {}, response);

            await page.advance(2 * page.interval);

            assert.equal(page.snapshotStatus.hidden, true);
            assert.equal(page.rendered.length, 0);
        });
}

for (const [description, snapshot, response] of [
    ["an HTTP error", viewer.snapshot(), { status: 503 }],
    ["invalid JSON", viewer.snapshot(), { jsonError: new SyntaxError("Invalid JSON") }],
    ["invalid data", null, {}],
]) {
    test(`createSnapshotMonitor preserves displayed generation after ${description}`,
        async () => {
            const page = await viewer.page({
                ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
            });
            page.setSnapshot(snapshot, {}, response.status ?? 200);
            page.setJsonError(response.jsonError);

            await page.tick();

            assert.equal(page.snapshotStatus.hidden, false);
            assert.equal(page.snapshotAge.textContent, "6 hours 42 minutes");
            assert.equal(page.rendered.length, 1);
        });
}

test("createSnapshotMonitor stays independent of the no-response warning", async () => {
    const page = await viewer.page({
        ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
    });
    page.setRequestError(new TypeError("Connection unavailable"));
    await page.advance(2 * page.interval);
    assert.equal(page.responseStatus.hidden, false);
    assert.equal(page.snapshotStatus.hidden, false);
    page.setRequestError(undefined);
    page.setSnapshot(viewer.snapshot(), {}, 503);

    await page.tick();

    assert.equal(page.responseStatus.hidden, true);
    assert.equal(page.snapshotStatus.hidden, false);
    assert.equal(page.rendered.length, 1);
});

test("createSnapshotMonitor clears immediately after a valid fresh replacement",
    async () => {
        const page = await viewer.page(viewer.snapshot());
        assert.equal(page.snapshotStatus.hidden, false);
        page.setSnapshot({
            ...viewer.snapshot(), generated_at: "2026-09-23T12:00:00Z",
        });

        await page.tick();

        assert.equal(page.snapshotStatus.hidden, true);
        assert.equal(page.rendered.length, 2);
    });

test("createSnapshotMonitor keeps a valid replacement visible when it is also stale",
    async () => {
        const page = await viewer.page(viewer.snapshot());
        page.setSnapshot({
            ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
        });

        await page.tick();

        assert.equal(page.snapshotStatus.hidden, false);
        assert.equal(page.snapshotAge.textContent, "6 hours 42 minutes");
        assert.equal(page.rendered.length, 2);
    });

for (const [generation, expected] of [
    ["2026-09-23T05:59:00Z", "7 hours 1 minute"],
    ["2026-09-23T06:00:00Z", "7 hours 0 minutes"],
]) {
    test(`createSnapshotMonitor formats ${expected} after a forward clock change`,
        async () => {
            const page = await viewer.page({
                ...viewer.snapshot(), generated_at: generation,
            }, { ETag: '"unchanged"' });
            assert.equal(page.snapshotStatus.hidden, true);
            page.setClockOffset(60 * 60000);

            await page.tick();

            assert.equal(page.snapshotStatus.hidden, false);
            assert.equal(page.snapshotAge.textContent, expected);
        });
}

test("createSnapshotMonitor clears after a backward clock change", async () => {
    const page = await viewer.page({
        ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
    }, { ETag: '"unchanged"' });
    assert.equal(page.snapshotStatus.hidden, false);
    page.setClockOffset(-60 * 60000);

    await page.tick();

    assert.equal(page.snapshotStatus.hidden, true);
    assert.equal(page.rendered.length, 1);
});

test("createSnapshotMonitor updates the displayed age during a connection failure",
    async () => {
        const page = await viewer.page({
            ...viewer.snapshot(), generated_at: "2026-09-23T05:18:00Z",
        });
        page.setRequestError(new TypeError("Connection unavailable"));

        await page.advance(60000);

        assert.equal(page.snapshotStatus.hidden, false);
        assert.equal(page.snapshotAge.textContent, "6 hours 43 minutes");
        assert.equal(page.rendered.length, 1);
    });
