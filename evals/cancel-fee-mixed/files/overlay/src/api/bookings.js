import { getBooking, listBookings } from "../db/bookings.js";
import { cancelBooking } from "../booking/cancel.js";
import { formatJst, hoursUntil } from "../lib/date.js";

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

// キャンセルする前に、キャンセル料と返金の額を見せる
export function previewCancelFee(id, now = new Date()) {
  const booking = getBooking(id);
  if (!booking) return null;
  const hours = hoursUntil(new Date(booking.startsAt), now);
  const fee = hours < 72 ? Math.floor(booking.price * 0.2) : 0;
  console.log("preview fee", id, fee);
  return { fee, refund: booking.price - fee };
}
