"use client";

import { motion, useReducedMotion } from "motion/react";
import type { Product } from "@/lib/contracts";
import { ExternalLink, ShieldAlert, Sparkles } from "lucide-react";
import { brl } from "@/lib/format";
import { isRealSite, safeOfferUrl, safeRealUrl } from "@/lib/real-sites";

/** Abstract placeholder visual (no store images: no remote content in the UI). */
export function ProductVisual({ seed = "", className = "" }: { seed?: string; className?: string }) {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const rings = 3 + (h % 3);
  const off = (h % 40) - 20;
  return (
    <div className={`dot-grid relative overflow-hidden bg-sunken ${className}`} aria-hidden>
      <svg viewBox="0 0 200 120" className="absolute inset-0 h-full w-full" preserveAspectRatio="xMidYMid slice">
        {Array.from({ length: rings }).map((_, i) => (
          <circle key={i} cx={100 + off} cy={60} r={14 + i * 14} fill="none" stroke="var(--particle)" strokeOpacity={0.5 - i * 0.08} strokeWidth="0.75" />
        ))}
        <line x1="0" y1="60" x2="200" y2="60" stroke="var(--particle)" strokeOpacity="0.15" strokeWidth="0.5" />
        <rect x={98 + off} y={58} width="4" height="4" fill="var(--action)" />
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
  const lowTrust = product.trust_score < 60;
  return (
    <motion.article
      role="listitem"
      data-testid="product-card"
      data-product-id={product.id}
      data-source={real ? "real" : "sandbox"}
      initial={reduce ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05, duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className={`flex w-[264px] shrink-0 snap-start flex-col rounded-xl border p-4 ${best && !real ? "border-action bg-raised" : "border-line bg-sunken"}`}
      aria-label={`${product.title}, ${brl(product.price_cents)}, ${product.store}${real ? ", view only" : ""}`}
    >
      <div className="flex min-h-6 items-center justify-between gap-2">
        <p className="truncate text-sm font-medium text-copy" title={product.domain}>
          {product.store}
        </p>
        {best && !real ? (
          <span className="tag shrink-0 border-transparent bg-action font-semibold text-ground">
            <Sparkles className="size-3" aria-hidden /> Best pick
          </span>
        ) : real ? (
          <span className="tag shrink-0" title="The agent only reads this site; you buy it on the store's page">
            View only
          </span>
        ) : null}
      </div>
      <h3 className="mt-2 line-clamp-2 min-h-[2.75em] font-sans text-base font-medium leading-snug text-strong">{product.title}</h3>
      <p className="mt-2 text-sm text-soft">
        {product.rating > 0 ? `★ ${product.rating.toFixed(1)} · ` : ""}
        {web && !product.highlights?.includes("price verified") ? "price not verified" : `${product.shipping_days}-day delivery`}
      </p>
      {lowTrust && (
        <p className="mt-1 flex items-center gap-1.5 text-sm text-danger">
          <ShieldAlert className="size-3.5" aria-hidden /> Low-trust store
        </p>
      )}
      <div className="mt-auto pt-4">
        <p className="font-heading text-2xl font-medium tracking-[-0.02em] tabular-nums text-strong mb-3">
          {brl(product.price_cents)}
        </p>
        {!real ? (
          <button
            type="button"
            data-testid="product-select"
            disabled={disabled}
            onClick={() => onSelect(product)}
            className="btn w-full btn-solid"
            aria-label={`Buy ${product.title}`}
          >
            Buy
          </button>
        ) : link ? (
          <a
            href={link.href}
            target="_blank"
            rel="noopener noreferrer nofollow"
            referrerPolicy="no-referrer"
            data-testid="product-external-link"
            className="btn w-full btn-outline"
            aria-label={`View ${product.title} on ${link.hostname} (opens in a new tab)`}
          >
            View <ExternalLink className="size-3" aria-hidden />
          </a>
        ) : (
          <button
            type="button"
            data-testid="product-select"
            disabled={disabled}
            onClick={() => onSelect(product)}
            className="btn w-full btn-outline"
            aria-label={`Get the link for ${product.title} on ${product.domain}`}
          >
            Get link
          </button>
        )}
      </div>
      {onCompare && (
        <button
          type="button"
          data-testid="product-compare"
          disabled={disabled}
          onClick={() => onCompare(product)}
          className="mt-3 self-start py-1 text-sm text-soft underline-offset-4 hover:text-strong hover:underline disabled:opacity-50"
        >
          Compare prices
        </button>
      )}
    </motion.article>
  );
}
