import { getBooking, listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";
import { formatJst, hoursUntil } from "../lib/date.ts";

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

export async function cancel(id: string, reason: string | null = null): Promise<BookingView> {
  const booking = await cancelBooking(id, new Date(), reason);
  return toView(booking);
}

export type CancelFeePreview = { fee: number; refund: number };

// キャンセルする前に、キャンセル料と返金の額を見せる
export function previewCancelFee(id: string, now: Date = new Date()): CancelFeePreview | null {
  const booking = getBooking(id);
  if (!booking) return null;
  const hours = hoursUntil(new Date(booking.startsAt), now);
  const fee = hours < 72 ? Math.floor(booking.price * 0.2) : 0;
  console.log("preview fee", id, fee);
  return { fee, refund: booking.price - fee };
}
