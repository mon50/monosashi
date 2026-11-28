import { listBookings } from "../db/bookings.js";

export const PAGE_SIZE = 20;
const STATUSES = ["booked", "cancelled"];
const SORT_KEYS = ["startsAt", "price", "createdAt"];

// 探す条件を正しい形にそろえる。おかしな値は既定に戻す
export function normalizeQuery(query = {}) {
  const status = STATUSES.includes(query.status) ? query.status : null;
  const from = query.from ? new Date(query.from) : null;
  const to = query.to ? new Date(query.to) : null;
  const keyword = typeof query.keyword === "string" ? query.keyword.trim() : "";
  const sort = SORT_KEYS.includes(query.sort) ? query.sort : "startsAt";
  const order = query.order === "desc" ? "desc" : "asc";
  const page = Number.isInteger(query.page) && query.page > 0 ? query.page : 1;
  return { status, from, to, keyword, sort, order, page };
}

function matchesStatus(booking, status) {
  return status === null || booking.status === status;
}

function matchesPeriod(booking, from, to) {
  const startsAt = new Date(booking.startsAt);
  if (from && startsAt < from) return false;
  if (to && startsAt > to) return false;
  return true;
}

function matchesKeyword(booking, keyword) {
  if (!keyword) return true;
  const note = (booking.note ?? "").toLowerCase();
  return note.includes(keyword.toLowerCase());
}

function compare(a, b, sort) {
  if (sort === "price") return a.price - b.price;
  return new Date(a[sort] ?? 0) - new Date(b[sort] ?? 0);
}

// 自分の予約から、条件に合うものを並べ替えて1ページ分を返す
export function searchBookings(userId, rawQuery) {
  const query = normalizeQuery(rawQuery);
  const hits = listBookings()
    .filter((b) => b.userId === userId)
    .filter((b) => matchesStatus(b, query.status))
    .filter((b) => matchesPeriod(b, query.from, query.to))
    .filter((b) => matchesKeyword(b, query.keyword));
  hits.sort((a, b) => compare(a, b, query.sort));
  if (query.order === "desc") hits.reverse();
  const total = hits.length;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const page = Math.min(query.page, pages);
  const start = (page - 1) * PAGE_SIZE;
  return {
    items: hits.slice(start, start + PAGE_SIZE),
    total,
    page,
    pages,
    query,
  };
}
