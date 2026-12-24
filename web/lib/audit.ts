/**
 * Verificação da cadeia do audit log no próprio navegador (SubtleCrypto).
 *
 * Esquema (backend/common/canonical.py · api/repo.py::audit):
 *   body_n  = canonical_json({user_id, ts, type, payload})
 *   hash_n  = hex(SHA-256(utf8(prev_hash_n + body_n)))        prev_hash_0 = "0" * 64
 *   prev_hash_n == hash_{n-1}
 * canonical_json = Python `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
 * (chaves ordenadas por code point, sem espaços, só inteiros — sem floats).
 */
import type { AuditEvent } from "@/lib/contracts";

export const GENESIS = "0".repeat(64);

export function canonicalJson(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value) ?? "null";
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  const keys = Object.keys(value as Record<string, unknown>)
    .filter((k) => (value as Record<string, unknown>)[k] !== undefined)
    .sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson((value as Record<string, unknown>)[k])}`).join(",")}}`;
}

export async function sha256Hex(input: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function auditBody(userId: string, e: Pick<AuditEvent, "ts" | "type" | "payload">): string {
  return canonicalJson({ user_id: userId, ts: e.ts, type: e.type, payload: e.payload });
}

export async function computeHash(prevHash: string, userId: string, e: Pick<AuditEvent, "ts" | "type" | "payload">): Promise<string> {
  return sha256Hex(prevHash + auditBody(userId, e));
}

export type LinkStatus = "ok" | "hash_mismatch" | "broken_link";

export type ChainReport = {
  ok: boolean;
  /** primeiro índice (ordem crescente de seq) que falhou, se houver */
  failedAt: number | null;
  statuses: LinkStatus[];
  /** a cadeia começa no gênesis ou num prev_hash anterior (página parcial) */
  anchoredAtGenesis: boolean;
};

/** Recalcula cada hash. `onStep` permite animar a verificação. */
export async function verifyChain(
  userId: string,
  events: AuditEvent[],
  onStep?: (index: number, status: LinkStatus) => void | Promise<void>,
): Promise<ChainReport> {
  const sorted = [...events].sort((a, b) => a.seq - b.seq);
  const statuses: LinkStatus[] = [];
  let failedAt: number | null = null;
  let expectedPrev = sorted[0]?.prev_hash ?? GENESIS;
  for (let i = 0; i < sorted.length; i++) {
    const e = sorted[i];
    let status: LinkStatus = "ok";
    if (e.prev_hash !== expectedPrev) status = "broken_link";
    else if ((await computeHash(e.prev_hash, userId, e)) !== e.hash) status = "hash_mismatch";
    statuses.push(status);
    if (status !== "ok" && failedAt === null) failedAt = i;
    await onStep?.(i, status);
    expectedPrev = e.hash;
  }
  return { ok: failedAt === null, failedAt, statuses, anchoredAtGenesis: (sorted[0]?.prev_hash ?? GENESIS) === GENESIS };
}
