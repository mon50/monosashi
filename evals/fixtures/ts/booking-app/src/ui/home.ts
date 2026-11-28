import { listBookingViews } from "../api/bookings.ts";

// 最初の画面: 次の予約を1つ出す
export function renderHome(userId: string): string {
  const next = listBookingViews(userId).find((v) => v.status === "booked");
  return next ? `<p>次の予約: ${next.when}</p>` : "<p>予約はありません</p>";
}
