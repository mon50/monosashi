import { test } from "node:test";
import assert from "node:assert/strict";
import { buildConfirmationMail } from "../src/notify/confirmation-mail.ts";
import type { Booking } from "../src/db/bookings.ts";

const booking: Booking = { id: "b1", userId: "u1", paymentId: "p1", price: 10000, status: "booked", startsAt: "2026-12-03T05:00:00Z" };

test("日時を日本時間で入れる", () => {
  const body = buildConfirmationMail(booking);
  assert.match(body, /日時: 2026\/12\/03 14:00/);
  assert.match(body, /料金: 10,000円/);
});
