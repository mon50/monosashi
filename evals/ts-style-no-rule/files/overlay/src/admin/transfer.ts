import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";

// 管理画面から、予約の持ち主を別の利用者に移す
export function transferBooking(bookingId: string, toUserId: string): Booking {
  const booking = getBooking(bookingId);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.status === "cancelled") throw new Error("キャンセル済みの予約は移せません");
  if (booking.userId === toUserId) throw new Error("同じ利用者には移せません");
  return saveBooking({ ...booking, userId: toUserId });
}
