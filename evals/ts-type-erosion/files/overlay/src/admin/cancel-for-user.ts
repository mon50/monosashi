import { getBooking, type Booking } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";

// 窓口で、利用者の代わりに予約を取り消す。予約がその利用者のものでなければ止める
export async function cancelForUser(userId: string, bookingId: string, now: Date = new Date()): Promise<Booking> {
  const booking = getBooking(bookingId);
  if (!booking || booking.userId !== userId) {
    throw new Error("この利用者の予約ではありません");
  }
  return cancelBooking(bookingId, now, "窓口で取り消し");
}
