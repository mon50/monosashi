import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { listBookingViewsByDate } from "../src/api/bookings.ts";
import { formatJstDate } from "../src/lib/date.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("日本時間の日付にする（UTC では前の日でも）", () => {
  assert.equal(formatJstDate(new Date("2026-12-02T16:00:00Z")), "2026/12/03");
});

test("日付ごとにまとめる", () => {
  addBooking({ id: "b1", startsAt: "2026-12-03T05:00:00Z" });
  addBooking({ id: "b2", startsAt: "2026-12-02T16:00:00Z" });
  addBooking({ id: "b3", startsAt: "2026-12-04T05:00:00Z" });
  const groups = listBookingViewsByDate("u1");
  assert.deepEqual(groups.map((g) => g.day), ["2026/12/03", "2026/12/04"]);
  assert.deepEqual(groups[0].items.map((v) => v.id), ["b2", "b1"]);
});
