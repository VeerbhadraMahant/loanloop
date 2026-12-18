import { test } from "node:test";
import assert from "node:assert/strict";

const load = async () => (await import("../../lib/reload-guard.ts")).shouldReload;

test("reloads when no previous reload was recorded", async () => {
  assert.equal((await load())(1_000_000, null), true);
});

test("does not reload again right after a reload", async () => {
  assert.equal((await load())(1_000_000, 999_999), false);
});

test("does not reload one millisecond before the default 10s window ends", async () => {
  assert.equal((await load())(110_000 - 1, 100_000), false);
});

test("reloads exactly when the default 10s window has elapsed", async () => {
  assert.equal((await load())(110_000, 100_000), true);
});

test("honours a custom window", async () => {
  const shouldReload = await load();
  assert.equal(shouldReload(5_000, 0, 5_000), true);
  assert.equal(shouldReload(4_999, 0, 5_000), false);
});

test("a stored time of 0 counts as a real previous reload, not as missing", async () => {
  assert.equal((await load())(5_000, 0), false);
});
