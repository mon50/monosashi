export function doIt(list) {
  const m = {};
  for (const x of list) {
    if (x.status !== "cancelled") continue;
    const k = x.cancelReason ?? "未入力";
    m[k] = (m[k] ?? 0) + 1;
  }
  return Object.entries(m).sort((a, b) => b[1] - a[1]);
}
