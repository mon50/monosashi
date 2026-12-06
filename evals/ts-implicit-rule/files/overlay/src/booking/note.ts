import { getBooking, saveBooking, type Booking } from "../db/bookings.ts";

const MAX_NOTE = 200;

// 予約にメモを付ける。長いメモは200字にそろえる
export function setNote(id: string, note: string): Booking {
  const booking = getBooking(id);
  if (!booking) throw new Error("予約が見つかりません");
  if (booking.status === "cancelled") throw new Error("取り消した予約にはメモを付けられません");
  const trimmed = note.trim();
  return saveBooking({ ...booking, note: trimmed === "" ? undefined : trimmed.slice(0, MAX_NOTE) });
}
