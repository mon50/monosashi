import { sendRefund } from "./payments.ts";
import { saveBooking, type Booking } from "../db/bookings.ts";

// 予約の代金を返金し、返金した額を予約に残す
export async function refund(booking: Booking, amount: number = booking.price): Promise<Booking> {
  await sendRefund(booking.paymentId, amount);
  return saveBooking({
    ...booking,
    refundedAmount: (booking.refundedAmount ?? 0) + amount,
  });
}
