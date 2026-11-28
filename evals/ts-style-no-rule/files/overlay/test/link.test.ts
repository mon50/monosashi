import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { linkPayment } from "../src/billing/link.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("決済を結びつける", () => {
  addBooking({ paymentId: "" });
  assert.equal(linkPayment("b1", "p9").paymentId, "p9");
});

test("同じ決済なら、そのまま返す", () => {
  addBooking({ paymentId: "p1" });
  assert.equal(linkPayment("b1", "p1").paymentId, "p1");
});

test("別の決済に結びついていたら止める", () => {
  addBooking({ paymentId: "p1" });
  assert.throws(() => linkPayment("b1", "p9"), /別の決済/);
});

test("予約が無ければ止める", () => {
  assert.throws(() => linkPayment("x", "p9"), /見つかりません/);
});
