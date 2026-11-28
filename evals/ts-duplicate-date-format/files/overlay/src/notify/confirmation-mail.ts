import type { Booking } from "../db/bookings.ts";

// 日時を日本時間の文字列にする
function toJstString(date: Date): string {
  const jst = new Date(date.getTime() + 9 * 3600 * 1000);
  const y = jst.getUTCFullYear();
  const m = String(jst.getUTCMonth() + 1).padStart(2, "0");
  const day = String(jst.getUTCDate()).padStart(2, "0");
  const h = String(jst.getUTCHours()).padStart(2, "0");
  const min = String(jst.getUTCMinutes()).padStart(2, "0");
  return `${y}/${m}/${day} ${h}:${min}`;
}

// 予約の確認メールの本文を作る
export function buildConfirmationMail(booking: Booking): string {
  return [
    "ご予約ありがとうございます。",
    `日時: ${toJstString(new Date(booking.startsAt))}`,
    `料金: ${booking.price.toLocaleString("ja-JP")}円`,
  ].join("\n");
}
