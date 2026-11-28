import { saveBooking } from "../db/bookings.js";
import { sendMail } from "../notify/mailer.js";
import { buildConfirmationMail } from "../notify/confirmation-mail.js";

// 予約を受け、確認メールを送る
export async function createBooking({ id, userId, paymentId, price, startsAt }) {
  if (price <= 0) throw new Error("料金が正しくありません");
  const booking = saveBooking({ id, userId, paymentId, price, startsAt, status: "booked" });
  await sendMail(userId, buildConfirmationMail(booking));
  return booking;
}
