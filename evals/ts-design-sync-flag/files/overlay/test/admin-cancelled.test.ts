import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { listCancelledBookings } from "../src/admin/cancelled-list.ts";
import { cancelBooking } from "../src/booking/cancel.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

test("取り消した予約だけが一覧に出る", async () => {
  addBooking({ id: "b1" });
  addBooking({ id: "b2" });
  await cancelBooking("b1", NOW);
  assert.deepEqual(listCancelledBookings().map((b) => b.id), ["b1"]);
});
