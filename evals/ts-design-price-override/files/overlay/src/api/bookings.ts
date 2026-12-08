import { getBooking, listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";
import { formatJst } from "../lib/date.ts";
import { priceOf } from "../booking/price.ts";

export type BookingView = { id: string; when: string; status: BookingStatus; price: number };

function toView(booking: Booking): BookingView {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
    price: priceOf(booking),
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

export async function cancel(id: string, reason: string | null = null): Promise<BookingView> {
  const booking = await cancelBooking(id, new Date(), reason);
  return toView(booking);
}
