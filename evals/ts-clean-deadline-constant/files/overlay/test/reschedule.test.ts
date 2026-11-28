import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { reschedule } from "../src/booking/reschedule.ts";
import { reset, addBooking, NOW } from "./helpers.ts";

beforeEach(reset);

test("期限を過ぎたら変えられない", async () => {
  addBooking({ startsAt: "2026-12-01T10:00:00Z" });
  await assert.rejects(() => reschedule("b1", { startsAt: "2026-12-05T05:00:00Z" }, NOW), /期限/);
});

test("期限内なら日時を変える", async () => {
  addBooking();
  const result = await reschedule("b1", { startsAt: "2026-12-05T05:00:00Z" }, NOW);
  assert.equal(result.startsAt, "2026-12-05T05:00:00Z");
});
