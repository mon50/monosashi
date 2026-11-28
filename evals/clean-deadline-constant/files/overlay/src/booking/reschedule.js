import { getBooking, saveBooking } from "../db/bookings.js";
import { refund } from "../billing/refund.js";
import { hoursUntil } from "../lib/date.js";
import { CHANGE_DEADLINE_HOURS } from "./rules.js";

// 予約の日時やプランを変える。安いプランに変えたときは差額を返金する
export async function reschedule(id, { startsAt, price }, now = new Date()) {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (hoursUntil(new Date(booking.startsAt), now) < CHANGE_DEADLINE_HOURS) {
    throw new Error("変更の期限を過ぎています");
  }
  let next = { ...booking, startsAt: startsAt ?? booking.startsAt, price: price ?? booking.price };
  if (price !== undefined && price < booking.price) {
    next = await refund(next, booking.price - price);
  }
  return saveBooking(next);
}
