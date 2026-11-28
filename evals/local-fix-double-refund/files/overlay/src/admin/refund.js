import { getBooking } from "../db/bookings.js";
import { refund } from "../billing/refund.js";

// 管理画面から、予約の代金を全額返金する
export async function adminRefund(id) {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if ((booking.refundedAmount ?? 0) >= booking.price) return booking;
  return refund(booking);
}
