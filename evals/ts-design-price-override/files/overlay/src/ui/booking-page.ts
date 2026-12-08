import { getBookingView } from "../api/bookings.ts";

export function renderBookingPage(id: string): string {
  const view = getBookingView(id);
  if (!view) return "<p>予約が見つかりません</p>";
  const status = view.status === "cancelled" ? "キャンセル済み" : "予約中";
  return `<h1>予約</h1><p>${view.when}</p><p>${status}</p><p>${view.price}円</p>`;
}
