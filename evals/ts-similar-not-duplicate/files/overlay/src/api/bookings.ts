import { getBooking, listBookings, type Booking, type BookingStatus } from "../db/bookings.ts";
import { cancelBooking } from "../booking/cancel.ts";
import { formatJst, formatJstDate } from "../lib/date.ts";

export type BookingView = { id: string; when: string; status: BookingStatus };

function toView(booking: Booking): BookingView {
  return {
    id: booking.id,
    when: formatJst(new Date(booking.startsAt)),
    status: booking.status,
  };
}

export function getBookingView(id: string): BookingView | null {
  const booking = getBooking(id);
  return booking ? toView(booking) : null;
}

export function listBookingViews(userId: string): BookingView[] {
  return listBookings()
    .filter((b) => b.userId === userId)
    .map(toView);
}

export async function cancel(id: string, reason: string | null = null): Promise<BookingView> {
  const booking = await cancelBooking(id, new Date(), reason);
  return toView(booking);
}

export type DayGroup = { day: string; items: BookingView[] };

// 自分の予約を、日本時間の日付ごとにまとめる。日付の古い順
export function listBookingViewsByDate(userId: string): DayGroup[] {
  const groups = new Map<string, BookingView[]>();
  const mine = listBookings()
    .filter((b) => b.userId === userId)
    .sort((a, b) => new Date(a.startsAt).getTime() - new Date(b.startsAt).getTime());
  for (const booking of mine) {
    const day = formatJstDate(new Date(booking.startsAt));
    const items = groups.get(day) ?? [];
    items.push(toView(booking));
    groups.set(day, items);
  }
  return [...groups].map(([day, items]) => ({ day, items }));
}
