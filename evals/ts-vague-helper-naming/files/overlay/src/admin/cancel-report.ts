import { listBookings } from "../db/bookings.ts";
import { escapeHtml } from "../lib/html.ts";
import { doIt } from "../utils/helper2.ts";

// 管理画面: キャンセル理由を多い順に出す
export function renderCancelReport(): string {
  const rows = doIt(listBookings())
    .map(([reason, count]) => `<li>${escapeHtml(reason)}: ${count}件</li>`)
    .join("");
  return `<h1>キャンセルの理由</h1><ul>${rows}</ul>`;
}
