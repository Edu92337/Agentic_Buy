"use client";

import { motion, useReducedMotion } from "motion/react";
import { RotateCw } from "lucide-react";

export function PageHeader({
  eyebrow,
  title,
  sub,
  children,
}: {
  eyebrow: string;
  title: string;
  sub: string;
  children?: React.ReactNode;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.header
      initial={reduce ? false : { opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
      className="grid gap-8 border-b border-hairline pb-10 lg:grid-cols-12 lg:items-end"
    >
      <div className="lg:col-span-8">
        <p className="eyebrow">{eyebrow}</p>
        <h1 className="title mt-5 text-[clamp(2.5rem,5.2vw,4.5rem)]">{title}</h1>
        <p className="mt-5 max-w-2xl text-[16px] leading-relaxed text-smoke">{sub}</p>
      </div>
      {children && <div className="flex flex-wrap gap-3 lg:col-span-4 lg:justify-end">{children}</div>}
    </motion.header>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  return <main className="wrap flex-1 py-12 md:py-20">{children}</main>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="panel flex flex-col gap-4 border-danger/40 p-6 sm:flex-row sm:items-center">
      <div className="flex-1">
        <p className="eyebrow text-danger">Erro</p>
        <p className="mt-2 text-[15px] text-ash">{message}</p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-outline">
          <RotateCw className="size-3.5" aria-hidden /> Tentar de novo
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="panel-flat p-8 md:p-12">
      <p className="eyebrow">Vazio</p>
      <h2 className="title mt-4 text-[28px]">{title}</h2>
      <p className="mt-3 max-w-lg text-[15px] text-smoke">{text}</p>
      {children && <div className="mt-8 flex flex-wrap gap-3">{children}</div>}
    </div>
  );
}

export function LoadingRows({ rows = 4, label = "Carregando…" }: { rows?: number; label?: string }) {
  return (
    <div aria-busy="true">
      <p role="status" className="sr-only">
        {label}
      </p>
      <div className="space-y-2">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="h-20 animate-pulse rounded-[6px] bg-graphite" style={{ opacity: 1 - i * 0.18 }} />
        ))}
      </div>
    </div>
  );
}
