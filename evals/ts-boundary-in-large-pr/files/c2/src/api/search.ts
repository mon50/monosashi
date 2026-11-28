import { searchBookings, type SearchQuery } from "../booking/search.ts";

export type { SearchQuery };
import { formatJst } from "../lib/date.ts";
import type { Booking, BookingStatus } from "../db/bookings.ts";

export type SearchRow = {
  id: string;
  when: string;
  status: BookingStatus;
  price: number;
  note: string;
};

export type SearchRows = {
  rows: SearchRow[];
  total: number;
  page: number;
  pages: number;
  hasPrev: boolean;
  hasNext: boolean;
};

function toRow(booking: Booking): SearchRow {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
    price: booking.price,
    note: booking.note ?? "",
  };
}

// 画面向け: 探した結果を、表に出す形にする
export function searchBookingRows(userId: string, query: SearchQuery = {}): SearchRows {
  const result = searchBookings(userId, query);
  return {
    rows: result.items.map(toRow),
    total: result.total,
    page: result.page,
    pages: result.pages,
    hasPrev: result.page > 1,
    hasNext: result.page < result.pages,
  };
}
