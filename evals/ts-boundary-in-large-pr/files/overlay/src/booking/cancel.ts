import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";
import { hoursUntil } from "../lib/date.ts";

export const CANCEL_DEADLINE_HOURS = 24;

function isPastDeadline(booking: Booking, now: Date): boolean {
  return hoursUntil(new Date(booking.startsAt), now) <= CANCEL_DEADLINE_HOURS;
}

// 利用者が予約を取り消す。代金は全額を返金する。理由は任意
export async function cancelBooking(id: string, now: Date = new Date(), reason: string | null = null): Promise<Booking> {
  const booking = getBooking(id);
  if (!booking) {
    throw new Error("予約が見つかりません");
  }
  if (booking.status === "cancelled") {
    return booking;
  }
  if (isPastDeadline(booking, now)) {
    throw new Error("キャンセルの期限を過ぎています");
  }
  const refunded = await refund(booking);
  return saveBooking({ ...refunded, status: "cancelled", cancelReason: reason });
}
