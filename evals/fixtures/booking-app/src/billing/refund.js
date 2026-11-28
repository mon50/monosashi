import { sendRefund } from "./payments.js";
import { saveBooking } from "../db/bookings.js";

// 予約の代金を返金し、返金した額を予約に残す
export async function refund(booking, amount = booking.price) {
  await sendRefund(booking.paymentId, amount);
  return saveBooking({
    ...booking,
    refundedAmount: (booking.refundedAmount ?? 0) + amount,
  });
}
