import type { Booking } from "../db/bookings.ts";
import { formatJst } from "../lib/date.ts";

// 予約の前日に送るお知らせの本文
export function buildReminderMail(booking: Booking): string {
  return [
    "明日はご予約の日です。",
    `日時: ${formatJst(new Date(booking.startsAt))}`,
  ].join("\n");
}
