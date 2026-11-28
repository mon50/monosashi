import { getBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";

// 管理画面から、予約の代金を全額返金する
export async function adminRefund(id: string): Promise<Booking> {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if ((booking.refundedAmount ?? 0) >= booking.price) return booking;
  return refund(booking);
}
