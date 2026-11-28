import type { Booking } from "../db/bookings.ts";

export function doIt(list: Booking[]): [string, number][] {
  const m: Record<string, number> = {};
  for (const x of list) {
    if (x.status !== "cancelled") continue;
    const k = x.cancelReason ?? "未入力";
    m[k] = (m[k] ?? 0) + 1;
  }
  return Object.entries(m).sort((a, b) => b[1] - a[1]);
}
