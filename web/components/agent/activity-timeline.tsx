"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Ban, Check, Loader2 } from "lucide-react";
import type { Actor } from "@/lib/contracts";
import { cn } from "@/lib/utils";
import type { ToolCall } from "./use-agent";

/** Actors in a neutral scale; vault/injector (sensitive zone) use the vault color. */
export const ACTOR: Record<Actor | "user", { label: string; color: string }> = {
  user: { label: "you", color: "var(--strong)" },
  orchestrator: { label: "agent", color: "var(--strong)" },
  quarantine: { label: "quarantine", color: "var(--copy)" },
  policy: { label: "policy", color: "var(--soft)" },
  vault: { label: "vault", color: "var(--vault)" },
  injector: { label: "injector", color: "var(--vault)" },
};

export function actorOf(a: string) {
  return ACTOR[a as keyof typeof ACTOR] ?? { label: a, color: "var(--quiet)" };
}

export function ActivityTimeline({ calls }: { calls: ToolCall[] }) {
  const recent = calls.slice(-14).reverse();
  const reduce = useReducedMotion();
  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden" aria-label="Agent activity">
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <h2 className="meta">Steps</h2>
        <span className="font-mono text-xs text-quiet">{calls.length} steps</span>
      </div>
      <ol className="min-h-0 flex-1 divide-y divide-line overflow-y-auto">
        {recent.length === 0 && <li className="p-4 text-sm text-quiet">Nothing yet.</li>}
        <AnimatePresence initial={false}>
          {recent.map((c) => {
            const actor = actorOf(c.actor);
            return (
              <motion.li
                key={c.call_id}
                initial={reduce ? false : { opacity: 0 }}
                animate={{ opacity: 1 }}
                className={cn("flex items-center gap-3 px-4 py-2 text-sm", c.status === "blocked" && "bg-danger/[0.06]")}
              >
                <span className="grid size-4 shrink-0 place-items-center">
                  {c.status === "running" && <Loader2 className="size-3.5 animate-spin text-strong" aria-label="in progress" />}
                  {c.status === "done" && <Check className="size-3.5 text-soft" aria-label="done" />}
                  {c.status === "blocked" && <Ban className="size-3.5 text-danger" aria-label="blocked" />}
                </span>
                <span className={cn("min-w-0 flex-1 truncate", c.status === "blocked" ? "text-danger" : "text-copy")} title={c.label}>
                  {c.label}
                </span>
                <span className="shrink-0 text-xs" style={{ color: actor.color }}>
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
