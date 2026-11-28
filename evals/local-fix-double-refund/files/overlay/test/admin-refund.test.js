import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { adminRefund } from "../src/admin/refund.js";
import { refundCalls } from "../src/billing/payments.js";
import { reset, addBooking } from "./helpers.js";

beforeEach(reset);

test("2回押しても返金は1回だけ", async () => {
  addBooking();
  await adminRefund("b1");
  await adminRefund("b1");
  assert.equal(refundCalls().length, 1);
});
