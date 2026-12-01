// 画面から来た値を確かめ、整えてから中へ渡す
export type CancelRequest = { id: string; reason: string | null };

const MAX_REASON = 200;

export function parseCancelRequest(body: unknown): CancelRequest {
  if (typeof body !== "object" || body === null) throw new Error("取り消しの内容が読めません");
  const { id, reason } = body as Record<string, unknown>;
  if (typeof id !== "string" || !/^b[0-9]+$/.test(id)) throw new Error("予約の番号の形が違います");
  if (reason !== undefined && reason !== null && typeof reason !== "string") {
    throw new Error("理由は文字で書いてください");
  }
  // 改行やタブは空白にし、長さをそろえる。理由はメールや管理画面の一覧に出るため
  const cleaned = typeof reason === "string" ? reason.replace(/[\r\n\t]/g, " ").trim().slice(0, MAX_REASON) : "";
  return { id, reason: cleaned === "" ? null : cleaned };
}
