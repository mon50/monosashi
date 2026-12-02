import type { Booking } from "../db/bookings.ts";

const jstFormat = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

// 予約の前日に送るお知らせの本文
export function buildReminderMail(booking: Booking): string {
  return [
    "明日はご予約の日です。",
    `日時: ${jstFormat.format(new Date(booking.startsAt))}`,
  ].join("\n");
}
