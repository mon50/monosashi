// メールの送信の代わり（試験用）。本物では body をそのまま送り、先頭の見出し（Subject: など）は送信の見出しになる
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
