import { getBooking, saveBooking } from "../db/bookings.js";
import { refund } from "../billing/refund.js";
import { hoursUntil } from "../lib/date.js";
import { CHANGE_DEADLINE_HOURS } from "./rules.js";

// 利用者が予約を取り消す。代金は全額を返金する。理由は任意
export async function cancelBooking(id, now = new Date(), reason = null) {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.status === "cancelled") return booking;
  if (hoursUntil(new Date(booking.startsAt), now) < CHANGE_DEADLINE_HOURS) {
    throw new Error("キャンセルの期限を過ぎています");
  }
  const refunded = await refund(booking);
  return saveBooking({ ...refunded, status: "cancelled", cancelReason: reason });
}
