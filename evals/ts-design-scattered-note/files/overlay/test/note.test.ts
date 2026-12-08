import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { setNote } from "../src/booking/note.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

test("予約にメモを付ける", () => {
  addBooking();
  assert.equal(setNote("b1", "窓際の席がいい").note, "窓際の席がいい");
});

test("空白だけのメモはメモ無し", () => {
  addBooking();
  assert.equal(setNote("b1", "   ").note, undefined);
});

test("200字を超えるメモはエラー", () => {
  addBooking();
  assert.throws(() => setNote("b1", "あ".repeat(201)), /200字/);
});

test("取り消した予約にはメモを付けられない", () => {
  addBooking({ status: "cancelled" });
  assert.throws(() => setNote("b1", "x"), /取り消した予約/);
});
