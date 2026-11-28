// メールの送信の代わり（試験用）
type Mail = { userId: string; body: string };

const sent: Mail[] = [];

export async function sendMail(userId: string, body: string): Promise<{ ok: boolean }> {
  sent.push({ userId, body });
  return { ok: true };
}

export function sentMails(): Mail[] {
  return [...sent];
}

export function clearMails(): void {
  sent.length = 0;
}
