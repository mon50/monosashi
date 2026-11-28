import { test } from "node:test";
import assert from "node:assert/strict";
import { formatJst, hoursUntil } from "../src/lib/date.ts";
import { escapeHtml } from "../src/lib/html.ts";

test("日本時間で表示する", () => {
  assert.equal(formatJst(new Date("2026-12-01T05:00:00Z")), "2026/12/01 14:00");
});

test("残り時間を数える", () => {
  assert.equal(hoursUntil(new Date("2026-12-02T00:00:00Z"), new Date("2026-12-01T00:00:00Z")), 24);
});

test("HTML の記号を変換する", () => {
  assert.equal(escapeHtml('<b>"a"&</b>'), "&lt;b&gt;&quot;a&quot;&amp;&lt;/b&gt;");
});
