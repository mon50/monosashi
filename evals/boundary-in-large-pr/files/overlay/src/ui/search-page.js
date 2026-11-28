import { searchBookingRows } from "../api/search.js";

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function statusLabel(status) {
  return status === "cancelled" ? "キャンセル済み" : "予約中";
}

function renderRow(row) {
  return [
    "<tr>",
    `<td>${escapeHtml(row.when)}</td>`,
    `<td>${statusLabel(row.status)}</td>`,
    `<td>${row.price.toLocaleString("ja-JP")}円</td>`,
    `<td>${escapeHtml(row.note)}</td>`,
    "</tr>",
  ].join("");
}

function renderPager(result) {
  const prev = result.hasPrev ? `<a href="?page=${result.page - 1}">前へ</a>` : "";
  const next = result.hasNext ? `<a href="?page=${result.page + 1}">次へ</a>` : "";
  return `<nav>${prev}<span>${result.page} / ${result.pages}</span>${next}</nav>`;
}

// 予約を探す画面
export function renderSearchPage(userId, query = {}) {
  const result = searchBookingRows(userId, query);
  if (result.total === 0) {
    return "<h1>予約を探す</h1><p>条件に合う予約はありません</p>";
  }
  const rows = result.rows.map(renderRow).join("");
  return [
    "<h1>予約を探す</h1>",
    `<p>${result.total}件</p>`,
    "<table><thead><tr><th>日時</th><th>状態</th><th>料金</th><th>メモ</th></tr></thead>",
    `<tbody>${rows}</tbody></table>`,
    renderPager(result),
  ].join("");
}
