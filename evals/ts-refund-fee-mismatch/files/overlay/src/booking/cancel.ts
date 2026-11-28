import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";
import { hoursUntil } from "../lib/date.ts";

export const CANCEL_DEADLINE_HOURS = 24;
const CANCEL_FEE_RATE = 0.1;

function ensureCancellable(booking: Booking | null, now: Date): asserts booking is Booking {
  if (!booking) throw new Error("予約が見つかりません");
  if (hoursUntil(new Date(booking.startsAt), now) < CANCEL_DEADLINE_HOURS) {
    throw new Error("キャンセルの期限を過ぎています");
  }
}

function refundAmount(booking: Booking): number {
  return Math.floor(booking.price * (1 - CANCEL_FEE_RATE));
}

// 利用者が予約を取り消す。理由は任意
export async function cancelBooking(id: string, now: Date = new Date(), reason: string | null = null): Promise<Booking> {
  const booking = getBooking(id);
  if (booking?.status === "cancelled") return booking;
  ensureCancellable(booking, now);
  const refunded = await refund(booking, refundAmount(booking));
  return saveBooking({ ...refunded, status: "cancelled", cancelReason: reason });
}
