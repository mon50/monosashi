import { listBookingViews } from "../api/bookings.ts";

// 最初の画面: 次の予約を1つ出し、一覧へのリンクを置く
export function renderHome(userId: string): string {
  const next = listBookingViews(userId).find((v) => v.status === "booked");
  const head = next ? `<p>次の予約: ${next.when}</p>` : "<p>予約はありません</p>";
  return `${head}<p><a href="/bookings">予約の一覧</a></p>`;
}
