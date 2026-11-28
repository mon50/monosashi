import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { renderCancelReport } from "../src/admin/cancel-report.js";
import { reset, addBooking } from "./helpers.js";

beforeEach(reset);

test("理由を多い順に出す", () => {
  addBooking({ id: "b1", status: "cancelled", cancelReason: "予定が変わった" });
  addBooking({ id: "b2", status: "cancelled", cancelReason: "予定が変わった" });
  addBooking({ id: "b3", status: "cancelled" });
  addBooking({ id: "b4" });
  assert.equal(
    renderCancelReport(),
    "<h1>キャンセルの理由</h1><ul><li>予定が変わった: 2件</li><li>未入力: 1件</li></ul>",
  );
});
