// 決済会社への送金の代わり（試験用）
const calls = [];

export async function sendRefund(paymentId, amount) {
  calls.push({ paymentId, amount });
  return { ok: true };
}

export function refundCalls() {
  return [...calls];
}

export function clearRefundCalls() {
  calls.length = 0;
}
