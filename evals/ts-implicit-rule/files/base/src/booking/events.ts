import type { Booking } from "../db/bookings.ts";

export type BookingEvent = { bookingId: string; type: string; at: string };

const events: BookingEvent[] = [];

export function recordEvent(booking: Booking, type: string, now: Date = new Date()): void {
  events.push({ bookingId: booking.id, type, at: now.toISOString() });
}

export function bookingEvents(id: string): BookingEvent[] {
  return events.filter((e) => e.bookingId === id);
}

export function clearEvents(): void {
  events.length = 0;
}
