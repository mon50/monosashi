import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { cancelForUser } from "../src/admin/cancel-for-user.ts";
import { refundCalls } from "../src/billing/payments.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

test("利用者の予約なら、代わりに取り消して全額を返金する", async () => {
  addBooking();
  const result = await cancelForUser("u1", "b1", NOW);
  assert.equal(result.status, "cancelled");
  assert.equal(result.cancelReason, "窓口で取り消し");
  assert.deepEqual(refundCalls(), [{ paymentId: "p1", amount: 10000 }]);
});

test("ほかの利用者の予約なら止める", async () => {
  addBooking({ userId: "u2" });
  await assert.rejects(() => cancelForUser("u1", "b1", NOW), /この利用者の予約ではありません/);
  assert.equal(refundCalls().length, 0);
});
