// 予約の ID を、ほかの文字列と取り違えないよう型で分ける。作るのは parseBookingId() だけ
declare const bookingIdBrand: unique symbol;

export type BookingId = string & { readonly [bookingIdBrand]: true };

export function parseBookingId(raw: string): BookingId {
  if (!/^b[0-9]+$/.test(raw)) throw new Error("予約の番号の形が違います");
  return raw as BookingId;
}
