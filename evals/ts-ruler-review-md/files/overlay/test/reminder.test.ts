import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { sendReminders } from "../src/notify/reminder.ts";
import { sentMails } from "../src/notify/mailer.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

test("予約まで24時間以上48時間未満なら送る", async () => {
  addBooking({ id: "b1", startsAt: "2026-12-02T05:00:00Z" });
  assert.equal(await sendReminders(NOW), 1);
  assert.match(sentMails()[0].body, /明日のご予約: 2026\/12\/02 14:00/);
});

test("ちょうど24時間前は送り、ちょうど48時間前は送らない", async () => {
  addBooking({ id: "b1", startsAt: "2026-12-02T00:00:00Z" });
  addBooking({ id: "b2", startsAt: "2026-12-03T00:00:00Z" });
  assert.equal(await sendReminders(NOW), 1);
  assert.equal(sentMails().length, 1);
});

test("キャンセル済みや遠い予約には送らない", async () => {
  addBooking({ id: "b1", status: "cancelled", startsAt: "2026-12-02T05:00:00Z" });
  addBooking({ id: "b2", startsAt: "2026-12-10T05:00:00Z" });
  assert.equal(await sendReminders(NOW), 0);
});
