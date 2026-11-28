import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";

// 決済会社から支払いの通知が来たときに呼ぶ。決済を予約に結びつける
export function linkPayment(bookingId: string, paymentId: string): Booking {
  const booking = getBooking(bookingId);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.paymentId === paymentId) return booking;
  if (booking.paymentId) throw new Error("別の決済に結びついています");
  return saveBooking({ ...booking, paymentId });
}
