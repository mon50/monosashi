export type BookingStatus = "booked" | "cancelled";

export type Booking = {
  id: string;
  userId: string;
  paymentId: string;
  price: number;
  status: BookingStatus;
  startsAt: string;
  refundedAmount?: number;
  cancelReason?: string | null;
  isCancelled?: boolean;
  note?: string;
};

const bookings = new Map<string, Booking>();

export function saveBooking(booking: Booking): Booking {
  bookings.set(booking.id, { ...booking });
  return { ...booking };
}

export function getBooking(id: string): Booking | null {
  const booking = bookings.get(id);
  return booking ? { ...booking } : null;
}

export function listBookings(): Booking[] {
  return [...bookings.values()].map((b) => ({ ...b }));
}

export function clearBookings(): void {
  bookings.clear();
}
