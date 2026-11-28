import { saveBooking, type Booking } from "../db/bookings.ts";
import { sendMail } from "../notify/mailer.ts";
import { buildConfirmationMail } from "../notify/confirmation-mail.ts";

type NewBooking = Pick<Booking, "id" | "userId" | "paymentId" | "price" | "startsAt">;

// 予約を受け、確認メールを送る
export async function createBooking({ id, userId, paymentId, price, startsAt }: NewBooking): Promise<Booking> {
  if (price <= 0) throw new Error("料金が正しくありません");
  const booking = saveBooking({ id, userId, paymentId, price, startsAt, status: "booked" });
  await sendMail(userId, buildConfirmationMail(booking));
  return booking;
}
