"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { ArrowRight } from "lucide-react";
import { ProductVisual } from "@/components/agent/product-card";
import { api } from "@/lib/api";
import { brl, shortHash } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { EmptyState, ErrorState, LoadingRows, PageHeader, Shell } from "./page-header";

const STEPS = ["processando", "em trânsito", "entregue"];

function stepOf(status: string): number {
  const s = status.toLowerCase();
  if (s.includes("entreg") || s === "delivered") return 3;
  if (s.includes("trâns") || s.includes("trans") || s === "shipped") return 2;
  return 1;
}

const fmtDate = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "numeric" });
};

export function OrdersView() {
  const orders = useApi((s) => api.orders(s));
  const reduce = useReducedMotion();

  return (
    <Shell>
      <PageHeader
        eyebrow="Histórico"
        title="Pedidos"
        sub="Cada pedido foi pago com um cartão virtual próprio, já revogado. O hash de auditoria liga o pedido ao intent que você assinou."
      >
        <Link href="/app" className="btn btn-lg btn-lime">
          Nova compra <ArrowRight className="size-4" aria-hidden />
        </Link>
      </PageHeader>

      <div className="mt-10">
        {orders.loading && !orders.data ? (
          <LoadingRows label="Carregando pedidos…" />
        ) : orders.error ? (
          <ErrorState message={orders.error} onRetry={orders.reload} />
        ) : !orders.data?.length ? (
          <EmptyState title="Nenhum pedido ainda." text="Peça algo ao agente no console. Seus pedidos confirmados aparecem aqui com o hash de auditoria." />
        ) : (
          <ul className="divide-y divide-hairline border-y border-hairline">
            {orders.data.map((o, i) => {
              const step = stepOf(o.status);
              return (
                <motion.li
                  key={o.order_id}
                  initial={reduce ? false : { opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: Math.min(i, 8) * 0.04 }}
                  className="grid gap-4 py-5 sm:grid-cols-[112px_minmax(0,1fr)_auto] sm:items-center"
                >
                  <ProductVisual seed={o.order_id} className="h-16 w-full rounded-[6px] border border-hairline sm:w-28" />
                  <div className="min-w-0">
                    <p className="truncate font-mono text-[11px] uppercase tracking-[0.04em] text-slate">
                      {o.order_id} · {o.merchant}
                      {o.domain ? ` · ${o.domain}` : ""} · {fmtDate(o.created_at)}
                    </p>
                    <p className="mt-1.5 truncate text-[17px] text-frost">{o.item_title ?? "Pedido"}</p>
                    <div className="mt-3 flex items-center gap-1" aria-label={`Status: ${o.status}`}>
                      {STEPS.map((label, idx) => (
                        <span key={label} className={`h-[3px] w-12 ${idx < step ? "bg-frost" : "bg-white/10"}`} aria-hidden />
                      ))}
                      <span className="ml-3 font-mono text-[11px] uppercase tracking-[0.04em] text-ash">{o.status}</span>
                      {o.eta && <span className="ml-3 hidden text-[12px] text-slate sm:inline">previsão {o.eta}</span>}
                    </div>
                  </div>
                  <div className="sm:text-right">
                    <p className="text-[22px] font-light tracking-[-0.02em] text-frost">{brl(o.total_cents)}</p>
                    {o.audit_hash && (
                      <p className="mt-1 font-mono text-[10.5px] text-slate" title={o.audit_hash}>
                        audit {shortHash(o.audit_hash)}
                      </p>
                    )}
                  </div>
                </motion.li>
              );
            })}
          </ul>
        )}
      </div>
    </Shell>
  );
}
