"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth/auth-provider";
import { ActivityTimeline } from "./activity-timeline";
import { AgentIsland } from "./agent-island";
import { ApprovalSheet } from "./approval-sheet";
import { BrowserView } from "./browser-view";
import { Chat } from "./chat";
import { useAgent } from "./use-agent";

const PHASES = ["discover", "cart", "checkout", "pay", "done"] as const;
const PHASE_LABEL: Record<(typeof PHASES)[number], string> = {
  discover: "Busca",
  cart: "Carrinho",
  checkout: "Checkout",
  pay: "Pagamento",
  done: "Concluído",
};

export function AgentConsole() {
  const { state, send, select, compareOffers, approve, reject, stop } = useAgent();
  const { me } = useAuth();
  const phaseIdx = state.phase === "idle" ? -1 : PHASES.indexOf(state.phase);

  return (
    <main className="wrap flex flex-1 flex-col gap-4 py-6 lg:h-[calc(100svh-88px)] lg:min-h-[640px] lg:flex-none">
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4 border-b border-hairline pb-4">
        <div className="flex flex-wrap items-center gap-x-4">
          <h1 className="text-[22px] font-light tracking-[-0.02em]">Console</h1>
          <AgentIsland state={state} />
        </div>

        <ol className="-mx-2.5 flex max-w-[calc(100%+20px)] items-center overflow-x-auto [scrollbar-width:none]" aria-label="Fase da compra">
          {PHASES.map((p, i) => (
            <li
              key={p}
              aria-current={i === phaseIdx ? "step" : undefined}
              className={`shrink-0 border-b px-2.5 py-1.5 font-mono text-[10.5px] uppercase tracking-[0.04em] transition-colors ${
                i === phaseIdx ? "border-frost text-frost" : i < phaseIdx ? "border-transparent text-ash" : "border-transparent text-slate/70"
              }`}
            >
              <span className="mr-1.5 text-slate">0{i + 1}</span>
              {PHASE_LABEL[p]}
            </li>
          ))}
        </ol>

        <dl className="ml-auto flex items-center gap-6 font-mono text-[10.5px] uppercase tracking-[0.04em] text-smoke">
          <div className="flex gap-1.5">
            <dt>páginas</dt>
            <dd className="text-frost">{state.stats.pages}</dd>
          </div>
          <div className="flex gap-1.5">
            <dt>bloqueios</dt>
            <dd className={state.stats.blocks ? "text-danger" : "text-frost"}>{state.stats.blocks}</dd>
          </div>
          <div className="hidden gap-1.5 2xl:flex">
            <dt>dados sensíveis no contexto</dt>
            <dd className="text-frost">0</dd>
          </div>
        </dl>
      </div>

      {me && me.has_passkey === false && (
        <p className="panel-flat flex flex-wrap items-center gap-3 px-4 py-3 text-[13px] text-ash">
          Sua conta ainda não tem passkey — você pode buscar produtos, mas aprovar compras exige uma.
          <Link href="/onboarding" className="underline underline-offset-4 hover:text-frost">
            Registrar agora
          </Link>
        </p>
      )}

      <div className="grid min-h-0 flex-1 gap-2 lg:grid-cols-[minmax(0,1fr)_420px] lg:grid-rows-[minmax(0,1fr)]">
        <div className="flex min-h-[64svh] min-w-0 flex-col lg:min-h-0">
          <Chat state={state} onSend={send} onSelect={select} onCompare={compareOffers} onStop={stop} />
        </div>
        <aside className="flex min-h-0 min-w-0 flex-col gap-2" aria-label="O que o agente está fazendo">
          <BrowserView frame={state.frame} busy={state.busy} blockedDomains={state.blockedDomains} />
          <div className="flex min-h-[260px] flex-1 flex-col lg:min-h-0">
            <ActivityTimeline calls={state.calls} />
          </div>
        </aside>
      </div>

      <ApprovalSheet intent={state.intent} onApproved={approve} onReject={reject} />
    </main>
  );
}
