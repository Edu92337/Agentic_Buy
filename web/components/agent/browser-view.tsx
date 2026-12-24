"use client";

import { useState } from "react";
import Image from "next/image";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { CheckCircle2, EyeOff, Lock, ShieldAlert } from "lucide-react";
import { frameSrc } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Frame } from "./use-agent";

function Skeleton({ className }: { className?: string }) {
  return <div className={cn("bg-white/[0.06]", className)} />;
}

function Redacted({ label }: { label: string }) {
  return (
    <div className="space-y-1">
      <p className="font-mono text-[10px] uppercase tracking-[0.04em] text-slate">{label}</p>
      <div className="redacted flex h-8 items-center gap-1.5 border border-hairline px-2.5 font-mono text-[10px] text-smoke">
        <EyeOff className="size-3" aria-hidden /> REDIGIDO · fora do contexto do LLM
      </div>
    </div>
  );
}

/** Representação esquemática quando o backend não envia screenshot. */
function Schematic({ frame, quarantined }: { frame: Frame; quarantined: boolean }) {
  switch (frame.view) {
    case "search":
      return (
        <div className="grid grid-cols-3 gap-2 p-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="space-y-1.5">
              <Skeleton className={cn("aspect-square", quarantined && "bg-danger/10")} />
              <Skeleton className="h-2 w-4/5" />
              <Skeleton className="h-2 w-1/2" />
            </div>
          ))}
        </div>
      );
    case "product":
    case "cart":
      return (
        <div className="grid grid-cols-5 gap-3 p-4">
          <Skeleton className="col-span-2 aspect-square" />
          <div className="col-span-3 space-y-2">
            <p className="line-clamp-2 text-[12px] text-ash">{frame.title}</p>
            <Skeleton className="h-2 w-3/4" />
            <Skeleton className="h-2 w-1/2" />
            <div className="mt-3 h-7 w-28 bg-white/20" />
          </div>
        </div>
      );
    case "checkout":
    case "payment":
      return (
        <div className="space-y-2.5 p-4">
          {frame.view === "payment" && (
            <p className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.04em] text-ok">
              <Lock className="size-3" aria-hidden /> preenchido pelo injector do cofre
            </p>
          )}
          <div className={frame.view === "payment" ? "grid grid-cols-2 gap-2.5" : "space-y-2.5"}>
            {frame.redacted_fields.map((f) => (
              <Redacted key={f} label={f} />
            ))}
          </div>
          {frame.view === "checkout" && <Skeleton className="h-8" />}
        </div>
      );
    case "confirmation":
      return (
        <div className="flex flex-col gap-2 p-6">
          <CheckCircle2 className="size-7 text-ok" aria-hidden />
          <p className="text-[14px] text-frost">Pedido confirmado</p>
          <Skeleton className="h-2 w-40" />
        </div>
      );
  }
}

function Screenshot({ src, frame }: { src: string; frame: Frame }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <Schematic frame={frame} quarantined={false} />;
  return (
    <Image
      src={src}
      alt={`Captura redigida de ${frame.domain}: ${frame.title}`}
      fill
      unoptimized
      sizes="420px"
      className="object-cover object-top"
      onError={() => setFailed(true)}
    />
  );
}

export function BrowserView({ frame, busy, blockedDomains }: { frame: Frame | null; busy: boolean; blockedDomains: string[] }) {
  const quarantined = !!frame && blockedDomains.includes(frame.domain);
  const reduce = useReducedMotion();
  const src = frameSrc(frame?.screenshot_url);

  return (
    <section
      className={cn("panel relative overflow-hidden", quarantined && "border-danger/50")}
      aria-label="Browser isolado do agente"
    >
      <div className="flex items-center gap-2 border-b border-hairline px-3 py-2">
        <div className="flex min-w-0 flex-1 items-center gap-2 bg-void px-2.5 py-1.5 font-mono text-[11px]">
          {quarantined ? (
            <ShieldAlert className="size-3 shrink-0 text-danger" aria-label="Página em quarentena" />
          ) : (
            <Lock className="size-3 shrink-0 text-smoke" aria-hidden />
          )}
          <span className="truncate text-ash">{frame?.url ?? "about:blank"}</span>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.04em] text-slate">sandbox</span>
      </div>

      <div className="relative h-[230px] overflow-hidden bg-carbon">
        <AnimatePresence initial={false}>
          {frame ? (
            <motion.div
              key={frame.id}
              initial={reduce ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.25 }}
              className="absolute inset-0"
            >
              {src ? <Screenshot src={src} frame={frame} /> : <Schematic frame={frame} quarantined={quarantined} />}
            </motion.div>
          ) : (
            <motion.div key="empty" className="dot-grid absolute inset-0 flex items-end p-4" exit={{ opacity: 0 }}>
              <p className="max-w-[220px] font-mono text-[11px] uppercase tracking-[0.04em] text-slate">
                Browser efêmero aguardando a primeira tarefa
              </p>
            </motion.div>
          )}
        </AnimatePresence>
        {busy && <div className="scan-line pointer-events-none absolute inset-x-0 top-0 h-1/3" aria-hidden />}
        {quarantined && (
          <span className="tag absolute right-2 top-2 border-danger/50 bg-void text-danger">quarentena</span>
        )}
        {frame && frame.redacted_fields.length > 0 && (
          <span className="tag absolute bottom-2 left-2 bg-void">
            <EyeOff className="size-3" aria-hidden /> {frame.redacted_fields.length} campo(s) redigido(s)
          </span>
        )}
      </div>
    </section>
  );
}
