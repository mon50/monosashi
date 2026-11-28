import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { renderBookingList } from "../src/ui/booking-list.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("キャンセル済みの件数を出す", () => {
  addBooking({ id: "b1" });
  addBooking({ id: "b2", status: "cancelled" });
  addBooking({ id: "b3", userId: "u2", status: "cancelled" });
  assert.match(renderBookingList("u1"), /キャンセル済み: 1件/);
});
