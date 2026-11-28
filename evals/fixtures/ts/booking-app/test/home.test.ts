import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { renderHome } from "../src/ui/home.ts";
import { settlementDate } from "../src/billing/settlement.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("次の予約を出す", () => {
  addBooking();
  assert.equal(renderHome("u1"), "<p>次の予約: 2026/12/03 14:00</p>");
});

test("精算の日付は UTC", () => {
  assert.equal(settlementDate(new Date("2026-12-02T16:00:00Z")), "2026/12/02");
});
