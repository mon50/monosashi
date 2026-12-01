import { test } from "node:test";
import assert from "node:assert/strict";
import { parseBookingId } from "../src/lib/ids.ts";

test("予約の番号の形なら通す", () => {
  assert.equal(parseBookingId("b12"), "b12");
});

test("予約の番号の形でなければ止める", () => {
  assert.throws(() => parseBookingId("u1"), /形が違います/);
  assert.throws(() => parseBookingId(""), /形が違います/);
});
