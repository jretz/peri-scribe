import assert from "node:assert/strict";
import fs from "node:fs";
import timers from "node:timers/promises";
import vm from "node:vm";

import * as viewer from "../../helpers/peri_scribe/updates_script.mjs";

const { script, lineOffset } = await viewer.source();
// Keep actual refresh validation and snapshot acceptance while isolating row layout.
const initializePage = vm.compileFunction(`${script}\n` +
  "startPage = data => { render(data); return render; };\nreturn loadUpdates;", [
  "document", "Date", "Intl", "performance", "AbortSignal", "fetch",
  "setTimeout", "clearTimeout", "setInterval", "console", "render"
], { filename: viewer.pagePath, lineOffset, parsingContext: vm.createContext() });
const origin = Date.parse("2026-09-23T12:00:00Z");
const minute = 60000;
const observedTimes = {
  start: 0, boundary: 390 * minute, beyond: 390 * minute + 1, later: 402 * minute
};

/** Replay accepted snapshots, failed refreshes and independently dispatched clocks. */
async function replay(state) {
  let clock = 0;
  let elapsed = 0;
  let identifier = 0;
  let displayed;
  let entityTag = 0;
  const scheduled = new Map();
  const snapshotStatus = { hidden: true };
  const snapshotAge = { textContent: "" };
  const responseStatus = { hidden: true, textContent: "" };
  const loadStatus = { setAttribute() {} };
  const elements = {
    "snapshot-status": snapshotStatus, "snapshot-age": snapshotAge,
    "response-status": responseStatus, "load-status": loadStatus
  };
  const document = { getElementById: name => elements[name] };
  const date = class extends Date {
    /** Wall-clock changes do not change the browser's timer schedule. */
    static now() { return origin + clock; }
  };
  /** A single due callback can observe a clock jump of any selected magnitude. */
  function setTimeout(callback, delay) {
    scheduled.set(++identifier, { callback, at: elapsed + delay });
    return identifier;
  }
  let respond = async () => ({ status: 503, ok: false });
  const loadUpdates = initializePage(
    document, date, Intl, { now: () => elapsed }, { timeout: () => undefined },
    (...args) => respond(...args), setTimeout, timer => scheduled.delete(timer),
    () => {}, { error() {} }, data => { displayed = data.generated_at; }
  );
  // Initial loading has no validated snapshot and cannot create a stale-data alert.
  await timers.setImmediate();
  assert.equal(snapshotStatus.hidden, true);
  for (const event of state.trace) {
    if (event in observedTimes) {
      clock = observedTimes[event];
      elapsed += 30000;
      for (const [timerIdentifier, timer] of [...scheduled]) {
        if (timer.at <= elapsed) {
          scheduled.delete(timerIdentifier);
          timer.callback();
        }
      }
      continue;
    }
    switch (event) {
      case "origin":
      case "current":
      case "future": {
        const generatedAt = event === "origin" ? 0 : clock + (event === "future");
        const snapshot = { version: 1,
          generated_at: new Date(origin + generatedAt).toISOString(), updates: [] };
        const validator = `"snapshot-${++entityTag}"`;
        respond = async () => ({ status: 200, ok: true,
          headers: { get: () => validator }, json: async () => snapshot });
        break;
      }
      case "not modified":
        respond = async () => ({ status: 304, ok: false });
        break;
      case "http error":
        respond = async () => ({ status: 503, ok: false });
        break;
      case "invalid":
        respond = async () => ({ status: 200, ok: true,
          json: async () => ({ version: 0 }) });
        break;
      case "reject":
        respond = async () => { throw new TypeError("offline"); };
        break;
      default:
        assert.fail(`Unknown checked event: ${event}`);
    }
    await loadUpdates();
  }
  assert.equal(clock, state.clock, JSON.stringify(state));
  assert.equal(displayed, state.loaded ?
    new Date(origin + state.generatedAt).toISOString() : undefined,
  JSON.stringify(state));
  assert.equal(snapshotStatus.hidden, !state.alert, JSON.stringify(state));
  if (state.alert) {
    const hours = Math.floor(state.ageMinutes / 60);
    const minutes = state.ageMinutes % 60;
    assert.equal(snapshotAge.textContent,
      `${hours} hours ${minutes} minute${minutes === 1 ? "" : "s"}`,
      JSON.stringify(state));
  }
}

const states = JSON.parse(fs.readFileSync(0, "utf8"));
for (const state of states) await replay(state);
process.stdout.write(JSON.stringify({ checked: states.length }) + "\n");
