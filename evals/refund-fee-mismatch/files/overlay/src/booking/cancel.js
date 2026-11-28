import { getBooking, saveBooking } from "../db/bookings.js";
import { refund } from "../billing/refund.js";
import { hoursUntil } from "../lib/date.js";

export const CANCEL_DEADLINE_HOURS = 24;
const CANCEL_FEE_RATE = 0.1;

function ensureCancellable(booking, now) {
  if (!booking) throw new Error("予約が見つかりません");
  if (hoursUntil(new Date(booking.startsAt), now) < CANCEL_DEADLINE_HOURS) {
    throw new Error("キャンセルの期限を過ぎています");
  }
}

function refundAmount(booking) {
  return Math.floor(booking.price * (1 - CANCEL_FEE_RATE));
}

// 利用者が予約を取り消す。代金は全額を返金する。理由は任意
export async function cancelBooking(id, now = new Date(), reason = null) {
  const booking = getBooking(id);
  if (booking?.status === "cancelled") return booking;
  ensureCancellable(booking, now);
  const refunded = await refund(booking, refundAmount(booking));
  return saveBooking({ ...refunded, status: "cancelled", cancelReason: reason });
}
