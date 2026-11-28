// メールの送信の代わり（試験用）
const sent = [];

export async function sendMail(userId, body) {
  sent.push({ userId, body });
  return { ok: true };
}

export function sentMails() {
  return [...sent];
}

export function clearMails() {
  sent.length = 0;
}
