"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { ArrowUp, CheckCircle2, ExternalLink, Loader2, ShieldAlert, Square } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import type { Product } from "@/lib/contracts";
import { brl, shortHash } from "@/lib/format";
import { splitLinks } from "@/lib/real-sites";
import { OffersList } from "./offers-list";
import { ProductCard } from "./product-card";
import type { AgentState, ChatItem } from "./use-agent";

/**
 * Renders **bold** and https links to allow-listed real stores, never HTML: agent and store text is always text.
 * Any other URL stays plain (not clickable).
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
                <ExternalLink className="size-3 shrink-0 self-center" aria-label="opens in a new tab" />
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

const SUGGESTIONS = ["Noise-cancelling bluetooth headphones under R$300", "Lightweight running shoes under R$500", "An espresso machine"];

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
  const enter = reduce ? {} : { initial: { opacity: 0, y: 6 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.25 } };
  switch (item.kind) {
    case "user":
      return (
        <motion.div {...enter} className="flex justify-end">
          <p className="max-w-[80%] whitespace-pre-wrap break-words rounded-[6px] bg-graphite px-4 py-2.5 text-[15px] text-frost">{item.text}</p>
        </motion.div>
      );
    case "thought":
      return null; // internal reasoning: not shown in the chat
    case "agent":
      return (
        <motion.div {...enter}>
          <p className="max-w-[92%] whitespace-pre-wrap break-words text-[15px] leading-relaxed text-ash">
            <Rich text={item.text} />
          </p>
        </motion.div>
      );
    case "error":
      return (
        <motion.div {...enter} role="alert">
          <p className="break-words text-[14px] text-danger">{item.text}</p>
        </motion.div>
      );
    case "products":
      return (
        <motion.div {...enter}>
          <div className="-mx-1 flex snap-x gap-2 overflow-x-auto px-1 pb-2 [scrollbar-width:thin]" role="list" aria-label="Products found">
            {item.products.map((p, i) => (
              <ProductCard key={p.id} product={p} index={i} best={i === 0} disabled={busy} onSelect={onSelect} onCompare={onCompare} />
            ))}
          </div>
        </motion.div>
      );
    case "offers":
      return (
        <motion.div {...enter}>
          <OffersList offers={item.offers} />
        </motion.div>
      );
    case "guardrail":
      return (
        <motion.div {...enter}>
          <details data-testid="guardrail-card" data-rule={item.event.rule} className="group text-[13px]">
            <summary className="flex cursor-pointer list-none items-center gap-2 text-danger/90 marker:hidden">
              <ShieldAlert className="size-3.5 shrink-0" aria-hidden />
              <span>
                Skipped <span className="font-mono text-[12px]">{item.event.source_domain}</span>: the page tried to give the agent
                instructions.
              </span>
              <span className="text-[12px] text-slate underline-offset-4 group-open:hidden hover:underline">details</span>
            </summary>
            {/* excerpt already neutralized by the backend; rendered as text, never as HTML */}
            <div className="mt-2 border-l border-danger/40 pl-3">
              <p className="font-mono text-[11px] text-slate">
                {item.event.rule} · {item.event.severity}
              </p>
              <p className="mt-1 break-all font-mono text-[11px] text-smoke">{item.event.excerpt.slice(0, 200)}</p>
              <p className="mt-1 text-[12px] text-ash">{item.event.action}</p>
            </div>
          </details>
        </motion.div>
      );
    case "order":
      return (
        <motion.div {...enter}>
          <div
            data-testid="order-confirmation"
            data-order-id={item.order.order_id}
            className="rounded-[6px] border border-ok/40 bg-carbon px-4 py-3"
          >
            <p className="flex items-center gap-2 text-[15px] text-ok">
              <CheckCircle2 className="size-4" aria-hidden /> Order {item.order.order_id} confirmed
            </p>
            <p className="mt-1 text-[13px] text-ash">
              {item.order.merchant} · {brl(item.order.total_cents)} · arrives {item.order.eta}
            </p>
            <p className="mt-2 font-mono text-[10.5px] text-slate" title="Entry in your tamper-evident audit log">
              receipt {shortHash(item.order.audit_hash, 12)}
            </p>
          </div>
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
  activityToggle,
}: {
  state: AgentState;
  onSend: (t: string) => void;
  onSelect: (p: Product) => void;
  onCompare: (p: Product) => void;
  onStop: () => void;
  activityToggle?: React.ReactNode;
}) {
  const { me } = useAuth();
  const [text, setText] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const id = useId();
  const running = [...state.calls].reverse().find((c) => c.status === "running");

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [state.items.length, state.busy, reduce]);

  const submit = () => {
    if (state.busy || !text.trim()) return;
    onSend(text);
    setText("");
  };

  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden" aria-label="Conversation with your shopping agent">
      <header className="flex items-center justify-between gap-4 border-b border-hairline px-5 py-3">
        <h1 className="text-[15px] text-frost">Shop</h1>
        {activityToggle}
      </header>

      {me && me.has_passkey === false && (
        <p className="flex flex-wrap items-center gap-x-2 border-b border-hairline bg-carbon px-5 py-2 text-[12.5px] text-smoke">
          You can browse now; approving a purchase needs a passkey.
          <Link href="/onboarding" className="text-ash underline underline-offset-4 hover:text-frost">
            Add one
          </Link>
        </p>
      )}

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto" role="log" aria-live="polite" aria-relevant="additions" aria-busy={state.busy}>
        <div className="mx-auto flex min-h-full max-w-[880px] flex-col gap-5 px-5 py-6 sm:px-8">
          {state.items.length === 0 ? (
            <div className="flex flex-1 flex-col justify-center gap-8 py-6">
              <div>
                <h2 className="title max-w-lg text-[clamp(2rem,3.6vw,3rem)]">What are we buying today?</h2>
                <p className="mt-3 max-w-md text-[15px] text-smoke">I search several stores, compare them and only pay after you approve.</p>
              </div>
              <ul className="flex flex-wrap gap-2">
                {SUGGESTIONS.map((s) => (
                  <li key={s}>
                    <button
                      type="button"
                      onClick={() => onSend(s)}
                      className="rounded-full border border-hairline px-3.5 py-1.5 text-[13px] text-ash transition-colors hover:border-hairline-strong hover:text-frost"
                    >
                      {s}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            state.items.map((it) => <Item key={it.id} item={it} busy={state.busy} onSelect={onSelect} onCompare={onCompare} />)
          )}
          {state.busy && (
            <p className="flex items-center gap-2 text-[13px] text-slate" data-testid="agent-status">
              <Loader2 className="size-3.5 animate-spin" aria-hidden />
              <span className="truncate">{running?.label ?? "Working…"}</span>
            </p>
          )}
        </div>
      </div>

      <form
        className="border-t border-hairline bg-carbon px-3 py-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <div className="mx-auto flex max-w-[880px] items-end gap-2">
          <label htmlFor={`${id}-msg`} className="sr-only">
            Message to the agent
          </label>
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
            placeholder={state.busy ? "The agent is working…" : "Tell me what you want to buy…"}
            maxLength={2000}
            rows={1}
            autoComplete="off"
            className="field h-auto min-h-[48px] flex-1 resize-none py-3 leading-snug"
            aria-describedby={`${id}-hint`}
          />
          {state.busy ? (
            <button type="button" data-testid="chat-stop" onClick={onStop} className="btn btn-lg btn-outline" aria-label="Stop the agent">
              <Square className="size-3.5" aria-hidden /> Stop
            </button>
          ) : (
            <button type="submit" data-testid="chat-send" disabled={!text.trim()} className="btn btn-lg btn-lime" aria-label="Send">
              <ArrowUp className="size-4" aria-hidden />
            </button>
          )}
        </div>
        <p id={`${id}-hint`} className="mx-auto mt-1.5 max-w-[880px] px-1 text-[11px] text-slate">
          Your card details never enter this chat.
        </p>
      </form>
    </section>
  );
}
