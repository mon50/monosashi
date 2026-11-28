const bookings = new Map();

export function saveBooking(booking) {
  bookings.set(booking.id, { ...booking });
  return { ...booking };
}

export function getBooking(id) {
  const booking = bookings.get(id);
  return booking ? { ...booking } : null;
}

export function listBookings() {
  return [...bookings.values()].map((b) => ({ ...b }));
}

export function clearBookings() {
  bookings.clear();
}
