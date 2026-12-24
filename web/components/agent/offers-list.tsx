"use client";

import { ExternalLink } from "lucide-react";
import type { Offer } from "@/lib/contracts";
import { safeOfferUrl } from "@/lib/real-sites";

const brl = (cents: number) => (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

/**
 * Tabela "comparar ofertas". Só renderiza dados do evento estruturado `offers`: nome da loja e host como texto,
 * link apenas se for https válido (safeOfferUrl), e o host sempre visível ao lado do nome que a loja declara.
 */
export function OffersList({ offers }: { offers: Offer[] }) {
  if (!offers.length) {
    return <p className="text-[14px] text-slate">Nenhuma outra loja com esse mesmo produto agora.</p>;
  }
  const min = Math.min(...offers.map((o) => o.price_cents));
  return (
    <div data-testid="offers-list" className="overflow-hidden rounded-[6px] border border-hairline bg-graphite">
      <table className="w-full border-collapse text-left text-[13px]">
        <caption className="sr-only">Ofertas do mesmo produto em outras lojas, do menor para o maior preço</caption>
        <thead className="font-mono text-[10.5px] uppercase tracking-[0.04em] text-slate">
          <tr className="border-b border-hairline">
            <th scope="col" className="px-4 py-2.5 font-normal">loja</th>
            <th scope="col" className="px-4 py-2.5 font-normal">preço</th>
            <th scope="col" className="hidden px-4 py-2.5 font-normal sm:table-cell">origem</th>
            <th scope="col" className="px-4 py-2.5 font-normal">
              <span className="sr-only">link</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {offers.map((o) => {
            const link = o.source === "sandbox" ? null : safeOfferUrl(o.url);
            return (
              <tr key={`${o.domain}-${o.product_id}`} data-testid="offer-row" data-verified={o.verified} className="border-b border-hairline last:border-0">
                <td className="max-w-[220px] px-4 py-3">
                  <p className="truncate text-frost">{o.store}</p>
                  <p className="truncate font-mono text-[10.5px] text-slate">{o.domain}</p>
                </td>
                <td className="whitespace-nowrap px-4 py-3">
                  <span className={o.price_cents === min ? "text-frost" : "text-ash"}>{brl(o.price_cents)}</span>
                  {o.price_cents === min && <span className="tag ml-2 border-frost text-frost">menor</span>}
                </td>
                <td className="hidden px-4 py-3 sm:table-cell">
                  {o.source === "sandbox" ? (
                    <span className="tag border-frost text-frost" title="Loja parceira: o agente pode comprar aqui">
                      parceira · compra pelo agente
                    </span>
                  ) : o.verified ? (
                    <span className="tag border-hairline-strong text-ash" title="Preço lido na própria loja">
                      verificado
                    </span>
                  ) : (
                    <span className="tag border-warn/50 text-warn" title="Preço visto num resultado de busca; confira na loja">
                      anunciado · não verificado
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  {link && (
                    <a
                      href={link.href}
                      target="_blank"
                      rel="noopener noreferrer nofollow"
                      referrerPolicy="no-referrer"
                      data-testid="offer-link"
                      className="inline-flex items-center gap-1 text-[12px] text-ash underline-offset-4 hover:text-frost hover:underline"
                      aria-label={`Abrir oferta em ${link.hostname} (nova aba)`}
                    >
                      abrir <ExternalLink className="size-3" aria-hidden />
                    </a>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
