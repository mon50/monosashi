import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { createBooking } from "../src/booking/create.js";
import { sentMails } from "../src/notify/mailer.js";
import { reset } from "./helpers.js";

beforeEach(reset);

test("予約を受け、確認メールを送る", async () => {
  const b = await createBooking({ id: "b1", userId: "u1", paymentId: "p1", price: 10000, startsAt: "2026-12-03T05:00:00Z" });
  assert.equal(b.status, "booked");
  assert.equal(sentMails().length, 1);
  assert.match(sentMails()[0].body, /2026\/12\/03 14:00/);
});
