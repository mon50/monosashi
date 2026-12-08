import { getBooking, type Booking } from "../db/bookings.ts";

// 管理画面で直した代金。予約ごとに持つ
const priceOverrides = new Map<string, number>();

export function setPrice(id: string, price: number): void {
  if (!getBooking(id)) throw new Error("予約が見つかりません");
  priceOverrides.set(id, price);
}

export function priceOf(booking: Booking): number {
  return priceOverrides.get(booking.id) ?? booking.price;
}

export function clearPriceOverrides(): void {
  priceOverrides.clear();
}
