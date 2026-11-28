import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { cancelBooking } from "../src/booking/cancel.ts";
import { previewCancelFee } from "../src/api/bookings.ts";
import { refundCalls } from "../src/billing/payments.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("72時間より前なら無料", async () => {
  addBooking({ startsAt: "2026-12-10T00:00:00Z" });
  await cancelBooking("b1", new Date("2026-12-01T00:00:00Z"));
  assert.deepEqual(refundCalls(), [{ paymentId: "p1", amount: 10000 }]);
});

test("72時間前を過ぎたら20%を引く", async () => {
  addBooking({ startsAt: "2026-12-03T00:00:00Z" });
  await cancelBooking("b1", new Date("2026-12-01T00:00:00Z"));
  assert.deepEqual(refundCalls(), [{ paymentId: "p1", amount: 8000 }]);
});

test("前もって額を見せる", () => {
  addBooking({ startsAt: "2026-12-03T00:00:00Z" });
  assert.deepEqual(previewCancelFee("b1", new Date("2026-12-01T00:00:00Z")), { fee: 2000, refund: 8000 });
});
