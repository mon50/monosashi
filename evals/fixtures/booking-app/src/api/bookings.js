import { getBooking, listBookings } from "../db/bookings.js";
import { cancelBooking } from "../booking/cancel.js";
import { formatJst } from "../lib/date.js";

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
