import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { transferBooking } from "../src/admin/transfer.ts";
import { getBooking } from "../src/db/bookings.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("予約の持ち主を移す", () => {
  addBooking();
  transferBooking("b1", "u2");
  assert.equal(getBooking("b1")?.userId, "u2");
});

test("キャンセル済みは移せない", () => {
  addBooking({ status: "cancelled" });
  assert.throws(() => transferBooking("b1", "u2"), /キャンセル済み/);
});

test("同じ利用者には移せない", () => {
  addBooking();
  assert.throws(() => transferBooking("b1", "u1"), /同じ利用者/);
});

test("予約が無ければ止める", () => {
  assert.throws(() => transferBooking("x", "u2"), /見つかりません/);
});
