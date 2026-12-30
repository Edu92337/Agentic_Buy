"use client";

import { motion, useReducedMotion } from "motion/react";
import { CircleAlert, RotateCw } from "lucide-react";

export function PageHeader({
  title,
  sub,
  children,
}: {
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
      className="grid gap-8 pb-10 lg:grid-cols-12 lg:items-end"
    >
      <div className="lg:col-span-8">
        <h1 className="title text-[clamp(2.25rem,4.2vw,3.5rem)]">{title}</h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-soft">{sub}</p>
      </div>
      {children && <div className="flex flex-wrap gap-3 lg:col-span-4 lg:justify-end">{children}</div>}
    </motion.header>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  return <main className="wrap flex-1 py-10 md:py-16">{children}</main>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="panel flex flex-col gap-4 border-danger/40 p-6 sm:flex-row sm:items-center">
      <CircleAlert className="size-5 shrink-0 text-danger" aria-hidden />
      <div className="flex-1">
        <p className="text-base text-strong">{message}</p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-outline">
          <RotateCw className="size-3.5" aria-hidden /> Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="panel-flat p-8 md:p-12">
      <h2 className="title text-xl">{title}</h2>
      <p className="mt-3 max-w-lg text-base text-soft">{text}</p>
      {children && <div className="mt-8 flex flex-wrap gap-3">{children}</div>}
    </div>
  );
}

export function LoadingRows({ rows = 4, label = "Loading…" }: { rows?: number; label?: string }) {
  return (
    <div aria-busy="true">
      <p role="status" className="sr-only">
        {label}
      </p>
      <div className="space-y-2">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="h-20 animate-pulse rounded-lg bg-surface" style={{ opacity: 1 - i * 0.18 }} />
        ))}
      </div>
    </div>
  );
}
