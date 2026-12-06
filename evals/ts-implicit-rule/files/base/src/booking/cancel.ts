import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";
import { hoursUntil } from "../lib/date.ts";
import { recordEvent } from "./events.ts";

export const CANCEL_DEADLINE_HOURS = 24;

// 利用者が予約を取り消す。代金は全額を返金する。理由は任意
export async function cancelBooking(id: string, now: Date = new Date(), reason: string | null = null): Promise<Booking> {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.status === "cancelled") return booking;
  if (hoursUntil(new Date(booking.startsAt), now) < CANCEL_DEADLINE_HOURS) {
    throw new Error("キャンセルの期限を過ぎています");
  }
  const refunded = await refund(booking);
  const saved = saveBooking({ ...refunded, status: "cancelled", cancelReason: reason });
  recordEvent(saved, "cancelled", now);
  return saved;
}
