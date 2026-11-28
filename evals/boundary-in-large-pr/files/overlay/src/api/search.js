import { searchBookings } from "../booking/search.js";
import { formatJst } from "../lib/date.js";

function toRow(booking) {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
    price: booking.price,
    note: booking.note ?? "",
  };
}

// 画面向け: 探した結果を、表に出す形にする
export function searchBookingRows(userId, query) {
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
