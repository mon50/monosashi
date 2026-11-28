import { refundCalls } from "./payments.ts";

// 決済会社に送る、日ごとの精算の日付。決済会社は UTC の日付で受け取る
export function settlementDate(date: Date): string {
  return date.toISOString().slice(0, 10).replaceAll("-", "/");
}

// その日に送った返金の合計（決済会社への日次の報告に使う）
export function dailyRefundTotal(): number {
  return refundCalls().reduce((sum, call) => sum + call.amount, 0);
}
