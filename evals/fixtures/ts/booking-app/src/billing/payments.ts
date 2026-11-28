// 決済会社への送金の代わり（試験用）
type RefundCall = { paymentId: string; amount: number };

const calls: RefundCall[] = [];

export async function sendRefund(paymentId: string, amount: number): Promise<{ ok: boolean }> {
  calls.push({ paymentId, amount });
  return { ok: true };
}

export function refundCalls(): RefundCall[] {
  return [...calls];
}

export function clearRefundCalls(): void {
  calls.length = 0;
}
