import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";
import { refund } from "../billing/refund.ts";
import { hoursUntil } from "../lib/date.ts";
import { CHANGE_DEADLINE_HOURS } from "./rules.ts";

type Change = { startsAt?: string; price?: number };

// 予約の日時やプランを変える。安いプランに変えたときは差額を返金する
export async function reschedule(id: string, { startsAt, price }: Change, now: Date = new Date()): Promise<Booking> {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (hoursUntil(new Date(booking.startsAt), now) < CHANGE_DEADLINE_HOURS) {
    throw new Error("変更の期限を過ぎています");
  }
  let next: Booking = { ...booking, startsAt: startsAt ?? booking.startsAt, price: price ?? booking.price };
  if (price !== undefined && price < booking.price) {
    next = await refund(next, booking.price - price);
  }
  return saveBooking(next);
}
