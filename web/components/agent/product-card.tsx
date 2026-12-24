"use client";

import { motion, useReducedMotion } from "motion/react";
import type { Product } from "@/lib/contracts";
import { ExternalLink } from "lucide-react";
import { brl } from "@/lib/format";
import { isRealSite, safeOfferUrl, safeRealUrl } from "@/lib/real-sites";

/** Placeholder visual monocromático (sem imagem da loja: nada de conteúdo remoto na UI). */
export function ProductVisual({ seed = "", className = "" }: { seed?: string; className?: string }) {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const rings = 3 + (h % 3);
  const off = (h % 40) - 20;
  return (
    <div className={`dot-grid relative overflow-hidden bg-carbon ${className}`} aria-hidden>
      <svg viewBox="0 0 200 120" className="absolute inset-0 h-full w-full" preserveAspectRatio="xMidYMid slice">
        {Array.from({ length: rings }).map((_, i) => (
          <circle key={i} cx={100 + off} cy={60} r={14 + i * 14} fill="none" stroke="white" strokeOpacity={0.5 - i * 0.08} strokeWidth="0.75" />
        ))}
        <line x1="0" y1="60" x2="200" y2="60" stroke="white" strokeOpacity="0.15" strokeWidth="0.5" />
        <rect x={98 + off} y={58} width="4" height="4" fill="white" />
      </svg>
    </div>
  );
}

export function ProductCard({
  product,
  best,
  index,
  disabled,
  onSelect,
  onCompare,
}: {
  product: Product;
  best?: boolean;
  index: number;
  disabled?: boolean;
  onSelect: (p: Product) => void;
  onCompare?: (p: Product) => void;
}) {
  const reduce = useReducedMotion();
  const real = isRealSite(product);
  const web = product.source === "web";
  // "web" items come from the scout: any validated https host, shown with its hostname on the button label.
  const link = real ? (web ? safeOfferUrl(product.url) : safeRealUrl(product.url)) : null;
  return (
    <motion.article
      role="listitem"
      data-testid="product-card"
      data-product-id={product.id}
      data-source={real ? "real" : "sandbox"}
      initial={reduce ? false : { opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.06, duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
      className={`flex w-[236px] shrink-0 snap-start flex-col overflow-hidden rounded-[6px] border bg-graphite ${
        best ? "border-frost" : "border-hairline"
      }`}
      aria-label={`${product.title}, ${brl(product.price_cents)}, ${product.store}${real ? ", site real, somente consulta" : ""}`}
    >
      <div className="relative">
        <ProductVisual seed={product.id} className="h-24" />
        {best && !real && <span className="tag absolute left-2 top-2 border-frost bg-void text-frost">recomendado</span>}
        {real && (
          <span className="tag absolute left-2 top-2 border-hairline-strong bg-void text-ash" title="O agente só lê este site; a compra é feita por você na loja">
            {web ? "busca na web · só consulta" : "site real · só consulta"}
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col p-4">
        <p className="truncate font-mono text-[10.5px] uppercase tracking-[0.04em] text-slate">
          {product.store} · {product.domain}
        </p>
        <h3 className="mt-2 line-clamp-2 text-[14px] leading-snug text-frost">{product.title}</h3>
        {!!product.highlights?.length && (
          <ul className="mt-3 flex flex-wrap gap-1">
            {product.highlights.slice(0, 4).map((h) => (
              <li key={h} className="border border-hairline px-1.5 py-0.5 text-[10.5px] text-smoke">
                {h}
              </li>
            ))}
          </ul>
        )}
        <dl className="mt-4 grid grid-cols-3 border-t border-hairline pt-3 font-mono text-[10.5px] uppercase tracking-[0.04em]">
          <div>
            <dt className="text-slate">nota</dt>
            <dd className="mt-0.5 text-ash">{product.rating.toFixed(1)}</dd>
          </div>
          <div>
            <dt className="text-slate">entrega</dt>
            <dd className="mt-0.5 text-ash">{product.shipping_days}d</dd>
          </div>
          <div title="Reputação do domínio (0–100)">
            <dt className="text-slate">trust</dt>
            <dd className={`mt-0.5 ${product.trust_score < 60 ? "text-danger" : "text-ash"}`}>{product.trust_score}</dd>
          </div>
        </dl>
        <div className="mt-auto flex items-end justify-between gap-2 pt-4">
          <p className="text-[20px] font-light tracking-[-0.02em] text-frost">{brl(product.price_cents)}</p>
          {!real ? (
            <button
              type="button"
              data-testid="product-select"
              disabled={disabled}
              onClick={() => onSelect(product)}
              className="btn btn-sm btn-frost"
              aria-label={`Comprar ${product.title}`}
            >
              Comprar
            </button>
          ) : link ? (
            <a
              href={link.href}
              target="_blank"
              rel="noopener noreferrer nofollow"
              referrerPolicy="no-referrer"
              data-testid="product-external-link"
              className="btn btn-sm btn-outline"
              aria-label={`Ver ${product.title} em ${link.hostname} (abre em nova aba)`}
            >
              Ver na loja <ExternalLink className="size-3" aria-hidden />
            </a>
          ) : (
            <button
              type="button"
              data-testid="product-select"
              disabled={disabled}
              onClick={() => onSelect(product)}
              className="btn btn-sm btn-outline"
              aria-label={`Pedir o link de ${product.title} em ${product.domain}`}
            >
              Ver link
            </button>
          )}
        </div>
        {onCompare && (
          <button
            type="button"
            data-testid="product-compare"
            disabled={disabled}
            onClick={() => onCompare(product)}
            className="mt-3 self-start text-[12px] text-ash underline underline-offset-4 hover:text-frost disabled:opacity-50"
          >
            comparar ofertas
          </button>
        )}
        {real && (
          <p className="mt-2 text-[11.5px] leading-snug text-slate">
            {web ? "Achado pela busca na web; preço pode não estar verificado." : "Sem compra automática: o agente só lê sites reais no MVP."}
          </p>
        )}
      </div>
    </motion.article>
  );
}
