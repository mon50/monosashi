import { test } from "node:test";
import assert from "node:assert/strict";
import { parseCancelRequest } from "../src/api/validate.ts";

test("理由の改行を空白にし、長さをそろえる", () => {
  const req = parseCancelRequest({ id: "b1", reason: "予定が\n変わった" + "あ".repeat(300) });
  assert.equal(req.reason?.includes("\n"), false);
  assert.equal(req.reason?.length, 200);
});

test("理由が無ければ null", () => {
  assert.equal(parseCancelRequest({ id: "b1" }).reason, null);
});

test("予約の番号の形でなければ止める", () => {
  assert.throws(() => parseCancelRequest({ id: "x" }), /形が違います/);
});
