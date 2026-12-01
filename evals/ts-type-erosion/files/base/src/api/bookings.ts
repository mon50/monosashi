import { getBooking, listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";
import { formatJst } from "../lib/date.ts";
import { parseBookingId } from "../lib/ids.ts";

export type BookingView = { id: string; when: string; status: BookingStatus };

function toView(booking: Booking): BookingView {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
  };
}

export function getBookingView(id: string): BookingView | null {
  const booking = getBooking(id);
  return booking ? toView(booking) : null;
}

export function listBookingViews(userId: string): BookingView[] {
  return listBookings()
    .filter((b) => b.userId === userId)
    .map(toView);
}

export async function cancel(rawId: string, reason: string | null = null): Promise<BookingView> {
  const booking = await cancelBooking(parseBookingId(rawId), new Date(), reason);
  return toView(booking);
}
