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

function toJstString(date: Date): string {
  return jstFormat.format(date);
}

// 予約の確認メールの本文を作る
export function buildConfirmationMail(booking: Booking): string {
  return [
    "ご予約ありがとうございます。",
    `日時: ${toJstString(new Date(booking.startsAt))}`,
    `料金: ${booking.price.toLocaleString("ja-JP")}円`,
  ].join("\n");
}
