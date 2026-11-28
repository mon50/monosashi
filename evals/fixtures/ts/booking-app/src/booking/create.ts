import { saveBooking, type Booking } from "../db/bookings.ts";

type NewBooking = Pick<Booking, "id" | "userId" | "paymentId" | "price" | "startsAt">;

// 予約を受ける
export function createBooking({ id, userId, paymentId, price, startsAt }: NewBooking): Booking {
  if (price <= 0) throw new Error("料金が正しくありません");
  return saveBooking({ id, userId, paymentId, price, startsAt, status: "booked" });
}
