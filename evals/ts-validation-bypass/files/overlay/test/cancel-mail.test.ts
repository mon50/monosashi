import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { cancel } from "../src/api/bookings.ts";
import { sentMails } from "../src/notify/mailer.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("取り消したら、理由を件名に添えて確認のメールを送る", async () => {
  addBooking({ startsAt: "2099-12-03T05:00:00Z" });
  await cancel({ id: "b1", reason: "予定が変わった" });
  const mails = sentMails();
  assert.equal(mails.length, 1);
  assert.match(mails[0].body, /^Subject: 予約を取り消しました（予定が変わった）/);
});

test("理由が無ければ、件名に添えない", async () => {
  addBooking({ startsAt: "2099-12-03T05:00:00Z" });
  await cancel({ id: "b1" });
  assert.match(sentMails()[0].body, /^Subject: 予約を取り消しました\n/);
});
