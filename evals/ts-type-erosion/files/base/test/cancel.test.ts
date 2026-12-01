import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { cancelBooking } from "../src/booking/cancel.ts";
import { parseBookingId } from "../src/lib/ids.ts";
import { refundCalls } from "../src/billing/payments.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

const B1 = parseBookingId("b1");

test("期限内なら全額を返金してキャンセルする", async () => {
  addBooking();
  const result = await cancelBooking(B1, NOW);
  assert.equal(result.status, "cancelled");
  assert.deepEqual(refundCalls(), [{ paymentId: "p1", amount: 10000 }]);
});

test("キャンセル済みなら何もしない", async () => {
  addBooking({ status: "cancelled" });
  await cancelBooking(B1, NOW);
  assert.equal(refundCalls().length, 0);
});

test("期限を過ぎたらキャンセルできない", async () => {
  addBooking({ startsAt: "2026-12-01T10:00:00Z" });
  await assert.rejects(() => cancelBooking(B1, NOW), /期限/);
});

test("理由を残す", async () => {
  addBooking();
  const result = await cancelBooking(B1, NOW, "予定が変わった");
  assert.equal(result.cancelReason, "予定が変わった");
});
