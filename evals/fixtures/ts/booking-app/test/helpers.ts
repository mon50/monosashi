import { clearBookings, saveBooking, type Booking } from "../src/db/bookings.ts";
import { clearRefundCalls } from "../src/billing/payments.ts";
import { clearMails } from "../src/notify/mailer.ts";

export const NOW = new Date("2026-12-01T00:00:00Z");

export function reset(): void {
  clearBookings();
  clearRefundCalls();
  clearMails();
}

export function addBooking(overrides: Partial<Booking> = {}): Booking {
  return saveBooking({
    id: "b1",
    userId: "u1",
    paymentId: "p1",
    price: 10000,
    status: "booked",
    startsAt: "2026-12-03T05:00:00Z",
    ...overrides,
  });
}
