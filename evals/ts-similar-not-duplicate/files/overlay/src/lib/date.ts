// 日本時間の「2026/12/01 14:00」の形にする
export function formatJst(date: Date): string {
  const d = new Date(date.getTime() + 9 * 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}/${pad(d.getUTCMonth() + 1)}/${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

// date まで何時間あるか
export function hoursUntil(date: Date, now: Date = new Date()): number {
  return (date.getTime() - now.getTime()) / (60 * 60 * 1000);
}

// 日本時間の日付だけを「2026/12/01」の形にする。日付ごとにまとめるときの見出しに使う
export function formatJstDate(date: Date): string {
  return formatJst(date).slice(0, 10);
}
