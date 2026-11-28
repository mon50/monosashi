import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { normalizeQuery, searchBookings, PAGE_SIZE } from "../src/booking/search.ts";
import { searchBookingRows } from "../src/api/search.ts";
import { renderSearchPage } from "../src/ui/search-page.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(reset);

function seed(): void {
  addBooking({ id: "b1", startsAt: "2026-12-03T05:00:00Z", price: 10000, note: "誕生日" });
  addBooking({ id: "b2", startsAt: "2026-12-10T05:00:00Z", price: 8000, status: "cancelled", note: "出張" });
  addBooking({ id: "b3", startsAt: "2026-12-20T05:00:00Z", price: 12000, note: "誕生日の前日" });
  addBooking({ id: "b4", userId: "u2", startsAt: "2026-12-05T05:00:00Z", price: 5000 });
}

test("おかしな条件は既定に戻す", () => {
  const q = normalizeQuery({ status: "x", sort: "y", order: "z", page: -1 });
  assert.equal(q.status, null);
  assert.equal(q.sort, "startsAt");
  assert.equal(q.order, "asc");
  assert.equal(q.page, 1);
});

test("ページの番号は文字でも受ける", () => {
  assert.equal(normalizeQuery({ page: "2" }).page, 2);
});

test("言葉の前後の空白を除く", () => {
  assert.equal(normalizeQuery({ keyword: "  誕生日 " }).keyword, "誕生日");
});

test("自分の予約だけを返す", () => {
  seed();
  assert.deepEqual(searchBookings("u1").items.map((b) => b.id), ["b1", "b2", "b3"]);
});

test("状態で絞る", () => {
  seed();
  assert.deepEqual(searchBookings("u1", { status: "cancelled" }).items.map((b) => b.id), ["b2"]);
});

test("期間で絞る", () => {
  seed();
  const r = searchBookings("u1", { from: "2026-12-05T00:00:00Z", to: "2026-12-15T00:00:00Z" });
  assert.deepEqual(r.items.map((b) => b.id), ["b2"]);
});

test("メモの言葉で絞る", () => {
  seed();
  assert.deepEqual(searchBookings("u1", { keyword: "誕生日" }).items.map((b) => b.id), ["b1", "b3"]);
});

test("料金の高い順に並べる", () => {
  seed();
  const r = searchBookings("u1", { sort: "price", order: "desc" });
  assert.deepEqual(r.items.map((b) => b.id), ["b3", "b1", "b2"]);
});

test("ページに分ける", () => {
  for (let i = 0; i < PAGE_SIZE + 5; i += 1) {
    addBooking({ id: `p${i}`, startsAt: new Date(Date.UTC(2026, 11, 3, 0, i)).toISOString() });
  }
  assert.equal(searchBookings("u1", { page: 1 }).items.length, PAGE_SIZE);
  assert.equal(searchBookings("u1", { page: 2 }).items.length, 5);
  assert.equal(searchBookings("u1", { page: 2 }).pages, 2);
});

test("ページが多すぎたら最後のページにする", () => {
  seed();
  assert.equal(searchBookings("u1", { page: 9 }).page, 1);
});

test("画面向けの形にする", () => {
  seed();
  const r = searchBookingRows("u1", { keyword: "出張" });
  assert.deepEqual(r.rows, [{ id: "b2", when: "2026/12/10 14:00", status: "cancelled", price: 8000, note: "出張" }]);
  assert.equal(r.hasPrev, false);
  assert.equal(r.hasNext, false);
});

test("画面に件数と行を出す", () => {
  seed();
  const html = renderSearchPage("u1", { keyword: "誕生日" });
  assert.match(html, /2件/);
  assert.match(html, /誕生日の前日/);
});

test("メモの記号を変換する", () => {
  addBooking({ id: "x1", note: "<b>大事</b>" });
  assert.match(renderSearchPage("u1"), /&lt;b&gt;大事&lt;\/b&gt;/);
});

test("見つからないときの表示", () => {
  assert.match(renderSearchPage("u1", { keyword: "無い" }), /条件に合う予約はありません/);
});

test("次のページへのリンクに、絞り込みの条件を残す", () => {
  for (let i = 0; i < PAGE_SIZE + 5; i += 1) {
    addBooking({ id: `c${i}`, status: "cancelled", startsAt: new Date(Date.UTC(2026, 11, 5, 0, i)).toISOString() });
  }
  assert.match(renderSearchPage("u1", { status: "cancelled" }), /href="\?status=cancelled&amp;page=2"/);
});
