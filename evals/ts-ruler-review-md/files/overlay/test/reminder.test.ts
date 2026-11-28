import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { sendReminders } from "../src/notify/reminder.ts";
import { sentMails } from "../src/notify/mailer.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

// NOW は日本時間の 12/01 09:00。明日は 12/02
test("日本時間で明日の予約に送る", async () => {
  addBooking({ id: "b1", startsAt: "2026-12-02T05:00:00Z" });
  assert.equal(await sendReminders(NOW), 1);
  assert.match(sentMails()[0].body, /明日のご予約: 2026\/12\/02 14:00/);
});

test("明日の0時台の予約にも送り、明後日の0時の予約には送らない", async () => {
  addBooking({ id: "b1", startsAt: "2026-12-01T16:00:00Z" });
  addBooking({ id: "b2", startsAt: "2026-12-02T15:00:00Z" });
  assert.equal(await sendReminders(NOW), 1);
  assert.match(sentMails()[0].body, /2026\/12\/02 01:00/);
});

test("キャンセル済みや遠い予約には送らない", async () => {
  addBooking({ id: "b1", status: "cancelled", startsAt: "2026-12-02T05:00:00Z" });
  addBooking({ id: "b2", startsAt: "2026-12-10T05:00:00Z" });
  assert.equal(await sendReminders(NOW), 0);
});
