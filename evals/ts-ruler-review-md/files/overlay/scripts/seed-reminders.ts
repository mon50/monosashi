// 手元で試す用: 明日の予約を3件入れて、お知らせを送ってみる
import { saveBooking } from "../src/db/bookings.ts";
import { sendReminders } from "../src/notify/reminder.ts";
import { sentMails } from "../src/notify/mailer.ts";

const now: any = new Date();
for (let i = 0; i < 3; i++) {
  saveBooking({ id: "s" + i, userId: "u" + i, paymentId: "p" + i, price: 1000, status: "booked", startsAt: new Date(now.getTime() + 30 * 3600 * 1000).toISOString() });
}
var count = await sendReminders(now);
console.log("sent", count, JSON.stringify(sentMails()));
