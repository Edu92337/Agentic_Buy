"use client";

import { useEffect, useId, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { ArrowUp, CheckCircle2, ExternalLink, ShieldAlert, Square } from "lucide-react";
import type { Product } from "@/lib/contracts";
import { brl, shortHash } from "@/lib/format";
import { splitLinks } from "@/lib/real-sites";
import { OffersList } from "./offers-list";
import { ProductCard } from "./product-card";
import type { AgentState, ChatItem } from "./use-agent";

/**
 * Renderiza **negrito** e links https de sites reais da allowlist, sem nunca interpretar HTML:
 * texto do agente/loja é sempre texto. Qualquer outro URL continua texto puro (não clicável).
 */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
        part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
          <strong key={i} className="font-normal text-frost">
            {part.slice(2, -2)}
          </strong>
        ) : (
          splitLinks(part).map((seg, j) =>
            "url" in seg ? (
              <a
                key={`${i}-${j}`}
                href={seg.url.href}
                target="_blank"
                rel="noopener noreferrer nofollow"
                referrerPolicy="no-referrer"
                data-testid="real-site-link"
                className="inline-flex items-baseline gap-1 break-all text-frost underline decoration-hairline-strong underline-offset-4 hover:decoration-frost"
              >
                {seg.url.hostname}
                {seg.url.pathname.length > 1 ? seg.url.pathname.slice(0, 48) + (seg.url.pathname.length > 48 ? "…" : "") : ""}
                <ExternalLink className="size-3 shrink-0 self-center" aria-label="abre em nova aba" />
              </a>
            ) : (
              <span key={`${i}-${j}`}>{seg.text}</span>
            ),
          )
        ),
      )}
    </>
  );
}

const SUGGESTIONS = [
  "Um fone bluetooth com cancelamento de ruído até R$300",
  "Tênis de corrida leve até R$500",
  "Uma cafeteira espresso",
];

function Row({ who, tone = "text-slate", children }: { who: string; tone?: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-[88px_minmax(0,1fr)] sm:gap-3">
      <span className={`pt-0.5 font-mono text-[10.5px] uppercase tracking-[0.04em] ${tone}`}>{who}</span>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function Item({
  item,
  busy,
  onSelect,
  onCompare,
}: {
  item: ChatItem;
  busy: boolean;
  onSelect: (p: Product) => void;
  onCompare: (p: Product) => void;
}) {
  const reduce = useReducedMotion();
  const enter = reduce ? {} : { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.3 } };
  switch (item.kind) {
    case "user":
      return (
        <motion.div {...enter}>
          <Row who="você" tone="text-frost">
            <p className="whitespace-pre-wrap break-words text-[15px] text-frost">{item.text}</p>
          </Row>
        </motion.div>
      );
    case "thought":
      return (
        <motion.div {...enter}>
          <Row who="raciocínio">
            <p className="font-mono text-[12px] leading-relaxed text-slate">{item.text}</p>
          </Row>
        </motion.div>
      );
    case "agent":
      return (
        <motion.div {...enter}>
          <Row who="agente" tone="text-ash">
            <p className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-ash">
              <Rich text={item.text} />
            </p>
          </Row>
        </motion.div>
      );
    case "error":
      return (
        <motion.div {...enter} role="alert">
          <Row who="erro" tone="text-danger">
            <p className="break-words text-[14px] text-danger">{item.text}</p>
          </Row>
        </motion.div>
      );
    case "products":
      return (
        <motion.div {...enter}>
          <Row who="resultados">
            <div className="-mr-4 flex snap-x gap-2 overflow-x-auto pb-2 pr-4 [scrollbar-width:thin]" role="list" aria-label="Produtos encontrados">
              {item.products.map((p, i) => (
                <ProductCard key={p.id} product={p} index={i} best={i === 0} disabled={busy} onSelect={onSelect} onCompare={onCompare} />
              ))}
            </div>
          </Row>
        </motion.div>
      );
    case "offers":
      return (
        <motion.div {...enter}>
          <Row who="ofertas">
            <OffersList offers={item.offers} />
          </Row>
        </motion.div>
      );
    case "guardrail":
      return (
        <motion.div {...enter}>
          <Row who="guardrail" tone="text-danger">
            <div data-testid="guardrail-card" data-rule={item.event.rule} className="rounded-[6px] border border-danger/40 bg-carbon p-4">
              <div className="flex flex-wrap items-center gap-2 text-[13px] text-danger">
                <ShieldAlert className="size-4" aria-hidden /> Prompt injection bloqueada
                <span className="tag ml-auto border-danger/40 text-danger">{item.event.severity}</span>
              </div>
              <p className="mt-1 font-mono text-[11px] text-smoke">{item.event.rule}</p>
              {/* trecho já neutralizado pelo backend; renderizado como texto, nunca como HTML */}
              <p className="mt-3 break-all border-l border-hairline-strong pl-3 font-mono text-[11px] text-slate">
                <span className="text-ash">{item.event.source_domain} › </span>
                {item.event.excerpt.slice(0, 200)}
              </p>
              <p className="mt-3 text-[13px] text-ash">{item.event.action}</p>
            </div>
          </Row>
        </motion.div>
      );
    case "order":
      return (
        <motion.div {...enter}>
          <Row who="pedido" tone="text-ok">
            <div data-testid="order-confirmation" data-order-id={item.order.order_id} className="rounded-[6px] border border-ok/40 bg-carbon p-4">
              <p className="flex items-center gap-2 text-[15px] text-ok">
                <CheckCircle2 className="size-4" aria-hidden /> Pedido {item.order.order_id} confirmado
              </p>
              <dl className="mt-4 grid grid-cols-3 gap-4 text-[13px]">
                <div>
                  <dt className="eyebrow">Loja</dt>
                  <dd className="mt-1 text-frost">{item.order.merchant}</dd>
                </div>
                <div>
                  <dt className="eyebrow">Total</dt>
                  <dd className="mt-1 text-frost">{brl(item.order.total_cents)}</dd>
                </div>
                <div>
                  <dt className="eyebrow">Entrega</dt>
                  <dd className="mt-1 text-frost">{item.order.eta}</dd>
                </div>
              </dl>
              <p className="mt-4 font-mono text-[10.5px] text-slate">audit sha256 · {shortHash(item.order.audit_hash, 16)}</p>
            </div>
          </Row>
        </motion.div>
      );
  }
}

export function Chat({
  state,
  onSend,
  onSelect,
  onCompare,
  onStop,
}: {
  state: AgentState;
  onSend: (t: string) => void;
  onSelect: (p: Product) => void;
  onCompare: (p: Product) => void;
  onStop: () => void;
}) {
  const [text, setText] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const id = useId();

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [state.items.length, reduce]);

  const submit = () => {
    if (state.busy || !text.trim()) return;
    onSend(text);
    setText("");
  };

  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden" aria-label="Conversa com o agente">
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 space-y-6 overflow-y-auto p-5 sm:p-6"
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        aria-busy={state.busy}
      >
        {state.items.length === 0 ? (
          <div className="flex h-full flex-col justify-end gap-8 py-6">
            <div>
              <p className="eyebrow">Novo pedido</p>
              <h2 className="title mt-4 max-w-lg text-[clamp(2rem,3.6vw,3rem)]">O que vamos comprar hoje?</h2>
              <p className="mt-4 max-w-md text-[15px] text-smoke">
                Busco em várias lojas, comparo e só pago depois da sua passkey. Conteúdo das lojas nunca vira instrução.
              </p>
            </div>
            <ul className="flex max-w-2xl flex-col divide-y divide-hairline border-y border-hairline">
              {SUGGESTIONS.map((s, i) => (
                <li key={s}>
                  <button
                    type="button"
                    onClick={() => onSend(s)}
                    className="group flex w-full items-center gap-4 py-3 text-left text-[14px] text-ash transition-colors hover:text-frost"
                  >
                    <span className="font-mono text-[11px] text-slate">0{i + 1}</span>
                    <span className="flex-1">{s}</span>
                    <ArrowUp className="size-3.5 rotate-45 text-slate group-hover:text-frost" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          state.items.map((it) => <Item key={it.id} item={it} busy={state.busy} onSelect={onSelect} onCompare={onCompare} />)
        )}
      </div>

      <form
        className="border-t border-hairline bg-carbon p-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label htmlFor={`${id}-msg`} className="sr-only">
          Mensagem para o agente
        </label>
        <div className="flex items-end gap-2">
          <textarea
            id={`${id}-msg`}
            data-testid="chat-input"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder={state.busy ? "O agente está trabalhando…" : "Descreva o que você quer comprar…"}
            maxLength={2000}
            rows={2}
            autoComplete="off"
            className="field h-auto min-h-[56px] flex-1 resize-none py-3 leading-snug"
            aria-describedby={`${id}-hint`}
          />
          {state.busy ? (
            <button type="button" data-testid="chat-stop" onClick={onStop} className="btn btn-lg btn-outline" aria-label="Parar o agente">
              <Square className="size-3.5" aria-hidden /> Parar
            </button>
          ) : (
            <button type="submit" data-testid="chat-send" disabled={!text.trim()} className="btn btn-lg btn-lime">
              Enviar <ArrowUp className="size-4" aria-hidden />
            </button>
          )}
        </div>
        <p id={`${id}-hint`} className="mt-2 font-mono text-[10.5px] uppercase tracking-[0.04em] text-slate">
          Enter envia · Shift+Enter quebra linha · seu cartão nunca entra nesta conversa
        </p>
      </form>
    </section>
  );
}
