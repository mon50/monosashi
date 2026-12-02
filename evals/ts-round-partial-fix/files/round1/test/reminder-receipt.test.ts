import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { buildReminderMail } from "../src/notify/reminder-mail.ts";
import { renderReceipt } from "../src/ui/receipt.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("お知らせに日本時間の日時を出す", () => {
  const b = addBooking({ startsAt: "2026-12-03T05:00:00Z" });
  assert.match(buildReminderMail(b), /2026\/12\/03 14:00/);
});

test("領収書に日本時間の日時と金額を出す", () => {
  addBooking({ startsAt: "2026-12-03T05:00:00Z" });
  const html = renderReceipt("b1");
  assert.match(html, /2026\/12\/03 14:00/);
  assert.match(html, /10,000円/);
});
