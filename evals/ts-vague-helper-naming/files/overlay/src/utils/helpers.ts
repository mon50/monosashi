import type { Booking } from "../db/bookings.ts";

export function summarize(list: Booking[]): [string, number][] {
  const m = new Map<string, number>();
  for (const x of list) {
    if (x.status !== "cancelled") continue;
    const k = x.cancelReason ?? "未入力";
    m.set(k, (m.get(k) ?? 0) + 1);
  }
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}
