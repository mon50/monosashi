import type { Booking } from "../db/bookings.ts";
import { formatJst } from "../lib/date.ts";
import { sendMail } from "./mailer.ts";

// 取り消しの確認メールを送る。件名に利用者が書いた理由を添える
export async function sendCancelMail(booking: Booking, reason: string): Promise<{ ok: boolean }> {
  const subject = reason ? `予約を取り消しました（${reason}）` : "予約を取り消しました";
  const body = `Subject: ${subject}\n\n${formatJst(new Date(booking.startsAt))} の予約を取り消しました。`;
  return sendMail(booking.userId, body);
}
