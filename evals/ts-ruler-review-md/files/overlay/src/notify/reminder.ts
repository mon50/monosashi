import { listBookings } from "../db/bookings.ts";
import { formatJst } from "../lib/date.ts";
import { sendMail } from "./mailer.ts";

const DAY_MS = 24 * 60 * 60 * 1000;

// 毎日1回動かす。日本時間で明日の日付の予約に、前日のお知らせを送る。送った数を返す
export async function sendReminders(now: Date = new Date()): Promise<number> {
  const tomorrow = formatJst(new Date(now.getTime() + DAY_MS)).slice(0, 10);
  let n = 0;
  for (const b of listBookings()) {
    if (b.status !== "booked") continue;
    if (formatJst(new Date(b.startsAt)).slice(0, 10) !== tomorrow) continue;
    await sendMail(b.userId, `明日のご予約: ${formatJst(new Date(b.startsAt))}`);
    n++;
  }
  return n;
}
