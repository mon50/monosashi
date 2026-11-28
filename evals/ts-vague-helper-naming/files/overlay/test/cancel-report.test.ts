import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { renderCancelReport } from "../src/admin/cancel-report.ts";
import { reset, addBooking } from "./helpers.ts";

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

test("理由の記号を変換する", () => {
  addBooking({ id: "b1", status: "cancelled", cancelReason: "<b>急用</b>" });
  assert.match(renderCancelReport(), /&lt;b&gt;急用&lt;\/b&gt;: 1件/);
});
