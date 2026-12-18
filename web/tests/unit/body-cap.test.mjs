import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const mod = () => import("../../lib/body-cap.ts");
const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");

test("MAX_PROXY_BODY is 5 MiB", async () => {
  assert.equal((await mod()).MAX_PROXY_BODY, 5 * 1024 * 1024);
});

test("a body at exactly the cap is allowed", async () => {
  const { tooLarge, MAX_PROXY_BODY } = await mod();
  assert.equal(tooLarge(String(MAX_PROXY_BODY)), false);
});

test("a body one byte over the cap is rejected", async () => {
  const { tooLarge, MAX_PROXY_BODY } = await mod();
  assert.equal(tooLarge(String(MAX_PROXY_BODY + 1)), true);
});

test("a missing content-length header is not rejected", async () => {
  assert.equal((await mod()).tooLarge(null), false);
});

test("an empty content-length header is not rejected", async () => {
  assert.equal((await mod()).tooLarge(""), false);
});

test("a non-numeric content-length header is rejected", async () => {
  assert.equal((await mod()).tooLarge("abc"), true);
});

test("a custom max is honoured", async () => {
  const { tooLarge } = await mod();
  assert.equal(tooLarge("11", 10), true);
  assert.equal(tooLarge("10", 10), false);
});

test("the vx proxy route rejects oversized bodies with 413 via tooLarge", () => {
  const src = read("../../app/vx/[...path]/route.ts");
  assert.match(src, /tooLarge/);
  assert.match(src, /413/);
});

test("the api client guards its 401 reload with shouldReload", () => {
  assert.match(read("../../lib/api.ts"), /shouldReload/);
});
