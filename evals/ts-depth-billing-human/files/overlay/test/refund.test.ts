import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { refund } from "../src/billing/refund.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

test("返金した日時を残す", async () => {
  const b = addBooking();
  const after = await refund(b, 10000, NOW);
  assert.equal(after.refundedAt, "2026-12-01T00:00:00.000Z");
  assert.equal(after.refundedAmount, 10000);
});
