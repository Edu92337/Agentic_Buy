"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Ban, Check, Loader2 } from "lucide-react";
import type { Actor } from "@/lib/contracts";
import { cn } from "@/lib/utils";
import type { ToolCall } from "./use-agent";

/** Atores em escala monocromática; cofre/injector (zona sensível) com o acento Plasma. */
export const ACTOR: Record<Actor | "user", { label: string; color: string }> = {
  user: { label: "usuário", color: "var(--frost)" },
  orchestrator: { label: "orquestrador", color: "var(--frost)" },
  quarantine: { label: "quarentena", color: "var(--ash)" },
  policy: { label: "policy", color: "var(--smoke)" },
  vault: { label: "cofre", color: "#6f76ff" },
  injector: { label: "injector", color: "#6f76ff" },
};

export function actorOf(a: string) {
  return ACTOR[a as keyof typeof ACTOR] ?? { label: a, color: "var(--slate)" };
}

export function ActivityTimeline({ calls }: { calls: ToolCall[] }) {
  const recent = calls.slice(-14).reverse();
  const reduce = useReducedMotion();
  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden" aria-label="Atividade do agente">
      <div className="flex items-center justify-between border-b border-hairline px-4 py-2.5">
        <h2 className="eyebrow">Atividade do agente</h2>
        <span className="font-mono text-[10.5px] text-slate">{calls.length} ações</span>
      </div>
      <ol className="min-h-0 flex-1 divide-y divide-hairline overflow-y-auto">
        {recent.length === 0 && <li className="p-4 text-[13px] text-slate">Nenhuma ação ainda.</li>}
        <AnimatePresence initial={false}>
          {recent.map((c) => {
            const actor = actorOf(c.actor);
            return (
              <motion.li
                key={c.call_id}
                initial={reduce ? false : { opacity: 0 }}
                animate={{ opacity: 1 }}
                className={cn("flex items-center gap-3 px-4 py-2 text-[12.5px]", c.status === "blocked" && "bg-danger/[0.06]")}
              >
                <span className="grid size-4 shrink-0 place-items-center">
                  {c.status === "running" && <Loader2 className="size-3.5 animate-spin text-frost" aria-label="em andamento" />}
                  {c.status === "done" && <Check className="size-3.5 text-smoke" aria-label="concluída" />}
                  {c.status === "blocked" && <Ban className="size-3.5 text-danger" aria-label="bloqueada" />}
                </span>
                <span className={cn("min-w-0 flex-1 truncate", c.status === "blocked" ? "text-danger" : "text-ash")} title={c.label}>
                  {c.label}
                </span>
                <span className="shrink-0 font-mono text-[10px] uppercase tracking-[0.04em]" style={{ color: actor.color }}>
                  {actor.label}
                </span>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
    </section>
  );
}
