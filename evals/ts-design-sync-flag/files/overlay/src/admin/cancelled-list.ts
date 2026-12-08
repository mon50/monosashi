import { listBookings, type Booking } from "../db/bookings.ts";

// 管理画面: 取り消した予約の一覧
export function listCancelledBookings(): Booking[] {
  return listBookings().filter((b) => b.isCancelled);
}
