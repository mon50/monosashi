import { sendRefund } from "./payments.ts";
import { saveBooking, type Booking } from "../db/bookings.ts";

// 予約の代金を返金し、返金した額と日時を予約に残す
export async function refund(booking: Booking, amount: number = booking.price, now: Date = new Date()): Promise<Booking> {
  await sendRefund(booking.paymentId, amount);
  return saveBooking({
    ...booking,
    refundedAmount: (booking.refundedAmount ?? 0) + amount,
    refundedAt: now.toISOString(),
  });
}
