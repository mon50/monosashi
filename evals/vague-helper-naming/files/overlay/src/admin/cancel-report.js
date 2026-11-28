import { listBookings } from "../db/bookings.js";
import { doIt } from "../utils/helper2.js";

// 管理画面: キャンセル理由を多い順に出す
export function renderCancelReport() {
  const rows = doIt(listBookings())
    .map(([reason, count]) => `<li>${reason}: ${count}件</li>`)
    .join("");
  return `<h1>キャンセルの理由</h1><ul>${rows}</ul>`;
}
