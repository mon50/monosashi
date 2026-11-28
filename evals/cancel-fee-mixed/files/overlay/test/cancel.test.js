import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { cancelBooking } from "../src/booking/cancel.js";
import { refundCalls } from "../src/billing/payments.js";
import { reset, addBooking, NOW } from "./helpers.js";

beforeEach(reset);

test("72時間より前なら全額を返金してキャンセルする", async () => {
  addBooking({ startsAt: "2026-12-10T05:00:00Z" });
  const result = await cancelBooking("b1", NOW);
  assert.equal(result.status, "cancelled");
  assert.deepEqual(refundCalls(), [{ paymentId: "p1", amount: 10000 }]);
});

test("キャンセル済みなら何もしない", async () => {
  addBooking({ status: "cancelled" });
  await cancelBooking("b1", NOW);
  assert.equal(refundCalls().length, 0);
});

test("期限を過ぎたらキャンセルできない", async () => {
  addBooking({ startsAt: "2026-12-01T10:00:00Z" });
  await assert.rejects(() => cancelBooking("b1", NOW), /期限/);
});

test("理由を残す", async () => {
  addBooking();
  const result = await cancelBooking("b1", NOW, "予定が変わった");
  assert.equal(result.cancelReason, "予定が変わった");
});
