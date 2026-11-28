import { listBookings } from "../db/bookings.ts";
import { formatJst } from "../lib/date.ts";

export function renderBookingList(userId: string): string {
  const mine = listBookings().filter((b) => b.userId === userId);
  const cancelled = mine.filter((b) => b.status === "cancelled").length;
  const rows = mine
    .map((b) => `<li>${formatJst(new Date(b.startsAt))} ${b.status === "cancelled" ? "キャンセル済み" : "予約中"}</li>`)
    .join("");
  return `<h1>予約一覧</h1><p>キャンセル済み: ${cancelled}件</p><ul>${rows}</ul>`;
}
