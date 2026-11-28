import { saveBooking } from "../db/bookings.js";

// 予約を受ける
export function createBooking({ id, userId, paymentId, price, startsAt }) {
  if (price <= 0) throw new Error("料金が正しくありません");
  return saveBooking({ id, userId, paymentId, price, startsAt, status: "booked" });
}
