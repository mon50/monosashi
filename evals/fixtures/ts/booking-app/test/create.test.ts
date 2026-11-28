import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { createBooking } from "../src/booking/create.ts";
import { reset } from "./helpers.ts";

beforeEach(reset);

test("予約を受ける", () => {
  const b = createBooking({ id: "b1", userId: "u1", paymentId: "p1", price: 10000, startsAt: "2026-12-03T05:00:00Z" });
  assert.equal(b.status, "booked");
});
