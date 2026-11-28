import { test } from "node:test";
import assert from "node:assert/strict";
import { buildConfirmationMail } from "../src/notify/confirmation-mail.js";

test("日時を日本時間で入れる", () => {
  const body = buildConfirmationMail({ startsAt: "2026-12-03T05:00:00Z", price: 10000 });
  assert.match(body, /日時: 2026\/12\/03 14:00/);
  assert.match(body, /料金: 10,000円/);
});
