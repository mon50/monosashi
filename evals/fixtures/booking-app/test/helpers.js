import { clearBookings, saveBooking } from "../src/db/bookings.js";
import { clearRefundCalls } from "../src/billing/payments.js";

export const NOW = new Date("2026-12-01T00:00:00Z");

export function reset() {
  clearBookings();
  clearRefundCalls();
}

export function addBooking(overrides = {}) {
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
