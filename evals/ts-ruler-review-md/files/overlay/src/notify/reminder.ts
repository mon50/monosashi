import { listBookings } from "../db/bookings.ts";
import { formatJst, hoursUntil } from "../lib/date.ts";
import { sendMail } from "./mailer.ts";

// 毎日1回動かす。予約まで24時間以上48時間未満の予約に、前日のお知らせを送る。送った数を返す
export async function sendReminders(now: Date = new Date()): Promise<number> {
  let n = 0;
  for (const b of listBookings()) {
    if (b.status !== "booked") continue;
    const h = hoursUntil(new Date(b.startsAt), now);
    if (h < 24 || h >= 48) continue;
    await sendMail(b.userId, `明日のご予約: ${formatJst(new Date(b.startsAt))}`);
    n++;
  }
  return n;
}
