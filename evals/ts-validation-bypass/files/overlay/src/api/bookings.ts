import { getBooking, listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";
import { formatJst } from "../lib/date.ts";
import { parseCancelRequest } from "./validate.ts";
import { sendCancelMail } from "../notify/cancel-mail.ts";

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

export async function cancel(body: unknown): Promise<BookingView> {
  const req = parseCancelRequest(body);
  const booking = await cancelBooking(req.id, new Date(), req.reason);
  await sendCancelMail(booking, (body as { reason?: string }).reason ?? "");
  return toView(booking);
}
