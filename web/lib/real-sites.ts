import type { Product } from "@/lib/contracts";

/**
 * Sites reais que o MVP só LÊ (busca/listagem). Nenhum checkout acontece neles: selecionar um item
 * devolve o link da loja. A lista espelha backend/browser/sources/ (kabum.py, mosaico.py, vtex.py).
 */
export const REAL_HOSTS = new Set(["www.kabum.com.br", "www.americanas.com.br", "www.webcontinental.com.br", "www.ibyte.com.br"]);

export function isRealSite(p: Pick<Product, "domain" | "source" | "purchasable">): boolean {
  if (p.purchasable === false || p.source === "real") return true;
  if (p.purchasable === true || p.source === "sandbox") return false;
  return REAL_HOSTS.has(p.domain.toLowerCase());
}

/** Só aceita https em host da allowlist de sites reais (nada de javascript:, data: ou domínios de loja hostil). */
export function safeRealUrl(raw: string | undefined | null): URL | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    if (u.protocol !== "https:" || !REAL_HOSTS.has(u.hostname) || u.username || u.password || u.port) return null;
    return u;
  } catch {
    return null;
  }
}

/**
 * Link de uma oferta ou produto vindo de evento estruturado (`offers`, `product_results` com source="web").
 * O backend já validou o host (https, sem IP/localhost, fora da lista de bloqueio); aqui só garantimos https
 * sem credenciais/porta. Nunca usar para links tirados de texto livre: para isso existe `splitLinks`.
 */
export function safeOfferUrl(raw: string | undefined | null): URL | null {
  if (!raw) return null;
  try {
    const u = new URL(raw);
    if (u.protocol !== "https:" || u.username || u.password || u.port || !u.hostname.includes(".")) return null;
    if (u.hostname === "localhost" || u.hostname.endsWith(".localhost") || /^[\d.]+$/.test(u.hostname)) return null;
    return u;
  } catch {
    return null;
  }
}

/** Divide um texto em pedaços de texto puro e links confiáveis (somente hosts da allowlist). */
export function splitLinks(text: string): ({ text: string } | { url: URL; text: string })[] {
  const out: ({ text: string } | { url: URL; text: string })[] = [];
  let last = 0;
  for (const m of text.matchAll(/https:\/\/[^\s<>"')\]]+/g)) {
    const raw = m[0].replace(/[.,;:!?]+$/, "");
    const url = safeRealUrl(raw);
    if (!url) continue;
    const at = m.index ?? 0;
    if (at > last) out.push({ text: text.slice(last, at) });
    out.push({ url, text: raw });
    last = at + raw.length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}
