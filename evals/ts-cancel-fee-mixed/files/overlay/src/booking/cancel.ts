import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";
import { hoursUntil } from "../lib/date.ts";

export const CANCEL_DEADLINE_HOURS = 24;
const FREE_CANCEL_HOURS = 72;
const CANCEL_FEE_RATE = 0.2;

// 利用者が予約を取り消す。72時間前を過ぎたらキャンセル料を引いて返金する。理由は任意
export async function cancelBooking(id: string, now: Date = new Date(), reason: string | null = null): Promise<Booking> {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.status === "cancelled") return booking;
  const hours = hoursUntil(new Date(booking.startsAt), now);
  if (hours < CANCEL_DEADLINE_HOURS) {
    throw new Error("キャンセルの期限を過ぎています");
  }
  const fee = hours < FREE_CANCEL_HOURS ? Math.floor(booking.price * CANCEL_FEE_RATE) : 0;
  console.log("cancel fee", booking.id, fee);
  const refunded = await refund(booking, booking.price - fee);
  return saveBooking({ ...refunded, status: "cancelled", cancelReason: reason, cancelFee: fee });
}
