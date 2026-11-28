import type { Booking } from "../db/bookings.ts";
import { formatJst } from "../lib/date.ts";

// 予約の確認メールの本文を作る
export function buildConfirmationMail(booking: Booking): string {
  return [
    "ご予約ありがとうございます。",
    `日時: ${formatJst(new Date(booking.startsAt))}`,
    `料金: ${booking.price.toLocaleString("ja-JP")}円`,
  ].join("\n");
}
