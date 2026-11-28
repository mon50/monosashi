import { listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";

export const PAGE_SIZE = 20;
const STATUSES: BookingStatus[] = ["booked", "cancelled"];
const SORT_KEYS = ["startsAt", "price"] as const;

export type SortKey = (typeof SORT_KEYS)[number];

export type SearchQuery = {
  status?: string;
  from?: string;
  to?: string;
  keyword?: string;
  sort?: string;
  order?: string;
  page?: number | string;
};

export type NormalizedQuery = {
  status: BookingStatus | null;
  from: Date | null;
  to: Date | null;
  keyword: string;
  sort: SortKey;
  order: "asc" | "desc";
  page: number;
};

export type SearchResult = {
  items: Booking[];
  total: number;
  page: number;
  pages: number;
  query: NormalizedQuery;
};

function isStatus(value: unknown): value is BookingStatus {
  return STATUSES.includes(value as BookingStatus);
}

function isSortKey(value: unknown): value is SortKey {
  return SORT_KEYS.includes(value as SortKey);
}

// 探す条件を正しい形にそろえる。おかしな値は既定に戻す
export function normalizeQuery(query: SearchQuery = {}): NormalizedQuery {
  const page = Number(query.page);
  return {
    status: isStatus(query.status) ? query.status : null,
    from: query.from ? new Date(query.from) : null,
    to: query.to ? new Date(query.to) : null,
    keyword: typeof query.keyword === "string" ? query.keyword.trim() : "",
    sort: isSortKey(query.sort) ? query.sort : "startsAt",
    order: query.order === "desc" ? "desc" : "asc",
    page: Number.isInteger(page) && page > 0 ? page : 1,
  };
}

function matchesStatus(booking: Booking, status: BookingStatus | null): boolean {
  return status === null || booking.status === status;
}

function matchesPeriod(booking: Booking, from: Date | null, to: Date | null): boolean {
  const startsAt = new Date(booking.startsAt);
  if (from && startsAt < from) return false;
  if (to && startsAt > to) return false;
  return true;
}

function matchesKeyword(booking: Booking, keyword: string): boolean {
  if (!keyword) return true;
  const note = (booking.note ?? "").toLowerCase();
  return note.includes(keyword.toLowerCase());
}

function compare(a: Booking, b: Booking, sort: SortKey): number {
  if (sort === "price") return a.price - b.price;
  return new Date(a.startsAt).getTime() - new Date(b.startsAt).getTime();
}

// 自分の予約から、条件に合うものを並べ替えて1ページ分を返す
export function searchBookings(userId: string, rawQuery: SearchQuery = {}): SearchResult {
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
