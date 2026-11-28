import { getBooking, listBookings } from "../db/bookings.js";
import { cancelBooking } from "../booking/cancel.js";
import { formatJst, formatJstDate } from "../lib/date.js";

function toView(booking) {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
  };
}

export function getBookingView(id) {
  const booking = getBooking(id);
  return booking ? toView(booking) : null;
}

export function listBookingViews(userId) {
  return listBookings()
    .filter((b) => b.userId === userId)
    .map(toView);
}

export async function cancel(id, reason = null) {
  const booking = await cancelBooking(id, new Date(), reason);
  return toView(booking);
}

// 自分の予約を、日本時間の日付ごとにまとめる。日付の古い順
export function listBookingViewsByDate(userId) {
  const groups = new Map();
  const mine = listBookings()
    .filter((b) => b.userId === userId)
    .sort((a, b) => new Date(a.startsAt) - new Date(b.startsAt));
  for (const booking of mine) {
    const day = formatJstDate(new Date(booking.startsAt));
    if (!groups.has(day)) groups.set(day, []);
    groups.get(day).push(toView(booking));
  }
  return [...groups].map(([day, items]) => ({ day, items }));
}
