"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Fingerprint, Loader2, ShieldAlert } from "lucide-react";
import {
  DynamicContainer,
  DynamicIsland,
  DynamicIslandProvider,
  useDynamicIslandSize,
  type SizePresets,
} from "@/components/ui/dynamic-island";
import type { AgentState } from "./use-agent";

type Mode = "idle" | "working" | "approval" | "guardrail" | "order";

function useMode(state: AgentState): Mode {
  // O alerta aparece por 2,6s; depois é "dispensado" pelo timer (setState só no callback).
  const [dismissedAt, setDismissedAt] = useState<number | null>(null);
  const alert = state.alert;
  useEffect(() => {
    if (!alert) return;
    const t = setTimeout(() => setDismissedAt(alert.at), 2600);
    return () => clearTimeout(t);
  }, [alert]);
  const flash = alert && alert.at !== dismissedAt ? alert : null;

  if (flash?.kind === "guardrail") return "guardrail";
  if (flash?.kind === "order") return "order";
  if (state.intent) return "approval";
  if (state.busy) return "working";
  return "idle";
}

const SIZE: Record<Mode, SizePresets> = {
  idle: "compact",
  working: "compactLong",
  approval: "compactLong",
  guardrail: "compactLong",
  order: "compactLong",
};

const STATUS_TEXT: Record<Mode, string> = {
  idle: "Agente pronto",
  working: "Agente trabalhando",
  approval: "Aguardando sua aprovação",
  guardrail: "Prompt injection bloqueada",
  order: "Compra concluída",
};

function IslandBody({ state }: { state: AgentState }) {
  const mode = useMode(state);
  const { setSize } = useDynamicIslandSize();
  useEffect(() => setSize(SIZE[mode]), [mode, setSize]);

  const current = [...state.calls].reverse().find((c) => c.status === "running") ?? state.calls.at(-1);

  return (
    <DynamicIsland id="agent-island">
      <DynamicContainer className="flex h-full w-full items-center gap-2.5 px-3.5">
        {mode === "idle" && (
          <div className="flex w-full items-center gap-2 font-mono text-[10.5px] uppercase tracking-[0.04em] text-ash">
            <span className="size-1.5 bg-frost" /> pronto · sandbox isolado
          </div>
        )}
        {mode === "working" && (
          <div className="flex w-full min-w-0 items-center gap-2.5">
            <Loader2 className="size-3.5 shrink-0 animate-spin text-frost" />
            <span className="truncate text-left text-[12px] text-ash">{current?.label ?? "Pensando…"}</span>
            <span className="ml-auto shrink-0 font-mono text-[10px] uppercase tracking-[0.04em] text-slate">{state.phase}</span>
          </div>
        )}
        {mode === "approval" && (
          <div className="flex w-full items-center gap-2.5">
            <Fingerprint className="size-4 text-frost" />
            <span className="text-[12px] text-frost">Aguardando sua aprovação</span>
            <span className="ml-auto size-1.5 animate-[blink_1.2s_ease-in-out_infinite] bg-lime" />
          </div>
        )}
        {mode === "guardrail" && (
          <div className="flex w-full min-w-0 items-center gap-2.5">
            <ShieldAlert className="size-4 shrink-0 text-danger" />
            <span className="shrink-0 text-[12px] text-danger">Injeção bloqueada</span>
            <span className="truncate font-mono text-[10.5px] text-smoke">{state.alert?.text}</span>
          </div>
        )}
        {mode === "order" && (
          <div className="flex w-full min-w-0 items-center gap-2.5">
            <CheckCircle2 className="size-4 shrink-0 text-ok" />
            <span className="shrink-0 text-[12px] text-ok">Compra concluída</span>
            <span className="truncate font-mono text-[10.5px] text-smoke">{state.alert?.text}</span>
          </div>
        )}
      </DynamicContainer>
    </DynamicIsland>
  );
}

function IslandStatus({ state }: { state: AgentState }) {
  const mode = useMode(state);
  return (
    <p className="sr-only" role="status">
      {STATUS_TEXT[mode]}
    </p>
  );
}

export function AgentIsland({ state }: { state: AgentState }) {
  return (
    <DynamicIslandProvider initialSize="compact">
      <IslandStatus state={state} />
      <div className="flex h-14 w-[300px] items-center" aria-hidden>
        <IslandBody state={state} />
      </div>
    </DynamicIslandProvider>
  );
}
