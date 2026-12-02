import { getBooking } from "../db/bookings.ts";
import { escapeHtml } from "../lib/html.ts";

const jstFormat = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

// 予約ごとの領収書の画面
export function renderReceipt(id: string): string {
  const booking = getBooking(id);
  if (!booking) return "<p>予約が見つかりません</p>";
  return [
    "<h1>領収書</h1>",
    `<p>日時: ${escapeHtml(jstFormat.format(new Date(booking.startsAt)))}</p>`,
    `<p>金額: ${booking.price.toLocaleString("ja-JP")}円</p>`,
  ].join("");
}
