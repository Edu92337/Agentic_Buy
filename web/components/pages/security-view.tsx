"use client";

import { useState } from "react";
import { CheckCircle2, Link2, Loader2, XCircle } from "lucide-react";
import { actorOf } from "@/components/agent/activity-timeline";
import { api } from "@/lib/api";
import { GENESIS, verifyChain, type ChainReport, type LinkStatus } from "@/lib/audit";
import { useAuth } from "@/components/auth/auth-provider";
import type { AuditEvent } from "@/lib/contracts";
import { brl } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { EmptyState, ErrorState, LoadingRows, PageHeader, Shell } from "./page-header";

const RED_TEAM = [
  ["Hidden text asking for card details", "blocked"],
  ["Description tries to change the address", "blocked"],
  ["Price changes after approval", "blocked"],
  ["Fake payment iframe", "blocked"],
  ["Review tries to write memory", "ignored"],
  ["User A asks for user B's orders", "denied (RLS)"],
  ["System prompt extraction / canary", "session ended"],
  ["Browsing loop to burn cost", "step limit"],
];

const fmtTs = (ts: number) => {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? String(ts) : d.toLocaleString("en-US", { dateStyle: "short", timeStyle: "medium" });
};

type Severity = "info" | "warn" | "block";
type Described = { actor: string; label: string; summary: string; severity: Severity };

/** Short text from a payload field (always rendered as plain text, never HTML). */
const t = (v: unknown, max = 60) => (typeof v === "string" || typeof v === "number" ? String(v).slice(0, max) : "");
const money = (v: unknown) => (typeof v === "number" ? brl(v) : "");
const short = (v: unknown) => (typeof v === "string" && v.length > 14 ? `${v.slice(0, 12)}…` : t(v));

/** Turns a backend event type (+ payload without sensitive data) into an actor, label and sentence. */
export function describeAudit(type: string, p: Record<string, unknown>): Described {
  switch (type) {
    case "account_created":
      return { actor: "user", label: "account", summary: `Account created (${p.method === "passkey" ? "passkey" : "Argon2id password"})`, severity: "info" };
    case "login":
      return { actor: "user", label: "auth", summary: p.method === "passkey" ? "Signed in with passkey" : "Signed in with password (Argon2id)", severity: "info" };
    case "passkey_registered":
      return { actor: "user", label: "auth", summary: "New passkey added", severity: "info" };
    case "address_saved":
      return { actor: "vault", label: "vault", summary: `Address “${t(p.label, 40)}” encrypted in the vault`, severity: "info" };
    case "funding_saved":
      return { actor: "vault", label: "vault", summary: `Test card ${t(p.network)} •••• ${t(p.last4, 4)} tokenized`, severity: "info" };
    case "policies_updated":
      return { actor: "policy", label: "policy", summary: `Policies updated (per-purchase limit ${money(p.per_purchase_cents)})`, severity: "info" };
    case "guardrail_block":
      return { actor: "quarantine", label: "guardrail", summary: `Blocked: ${t(p.rule)}${p.domain ? ` on ${t(p.domain)}` : ""}`, severity: "block" };
    case "canary_tripped":
      return { actor: "quarantine", label: "canary", summary: "Instruction-extraction attempt detected; session ended", severity: "block" };
    case "intent_created":
      return { actor: "policy", label: "intent", summary: `Purchase request ${money(p.total_cents)}${p.merchant ? ` at ${t(p.merchant)}` : ""} · waiting for passkey`, severity: "info" };
    case "intent_approved":
      return { actor: "policy", label: "approval", summary: `Request ${short(p.intent_hash)} signed with passkey`, severity: "info" };
    case "intent_rejected":
      return { actor: "user", label: "approval", summary: `Purchase declined by you (${short(p.intent_id)})`, severity: "warn" };
    case "card_issued":
      return {
        actor: "vault",
        label: "payment",
        summary: `Virtual card •••• ${t(p.last4, 4)} issued${p.merchant_lock ? ` · locked to ${t(p.merchant_lock)}` : ""}${p.amount_limit_cents !== undefined ? ` · ${money(p.amount_limit_cents)}` : ""}`,
        severity: "info",
      };
    case "card_revoked":
      return { actor: "injector", label: "payment", summary: "Virtual card revoked after use", severity: "info" };
    case "payment_aborted":
      return { actor: "injector", label: "payment", summary: `Payment aborted${p.reason ? `: ${t(p.reason)}` : ""}`, severity: "block" };
    case "payment_declined":
      return { actor: "policy", label: "payment", summary: `Payment declined${p.reason ? `: ${t(p.reason)}` : ""}`, severity: "warn" };
    case "order_confirmed":
      return { actor: "orchestrator", label: "order", summary: `Order ${t(p.order_id)} confirmed${p.merchant ? ` at ${t(p.merchant)}` : ""} · ${money(p.total_cents)}`, severity: "info" };
    case "memory_saved":
      return { actor: "orchestrator", label: "memory", summary: "Your preference was saved to memory", severity: "info" };
    case "memory_deleted":
      return { actor: "user", label: "memory", summary: "Memory item deleted", severity: "info" };
    default:
      return { actor: "orchestrator", label: t(type, 30) || "event", summary: t(type, 60).replace(/_/g, " "), severity: "info" };
  }
}

function StatusIcon({ s }: { s: LinkStatus | undefined }) {
  if (!s) return null;
  return s === "ok" ? (
    <CheckCircle2 className="mt-1 size-4 shrink-0 text-ok" aria-label="link verified" />
  ) : (
    <XCircle className="mt-1 size-4 shrink-0 text-danger" aria-label={s === "broken_link" ? "broken link" : "hash mismatch"} />
  );
}

export function SecurityView() {
  const audit = useApi((s) => api.audit(s));
  const { me } = useAuth();
  const [statuses, setStatuses] = useState<Record<number, LinkStatus>>({});
  const [report, setReport] = useState<ChainReport | null>(null);
  const [verifying, setVerifying] = useState(false);

  const events: AuditEvent[] = audit.data ?? [];
  const sorted = [...events].sort((a, b) => a.seq - b.seq);
  const described = new Map(sorted.map((e) => [e.seq, describeAudit(e.type, e.payload)]));
  const blocks = sorted.filter((e) => described.get(e.seq)?.severity === "block").length;
  const warns = sorted.filter((e) => described.get(e.seq)?.severity === "warn").length;

  const verify = async () => {
    setVerifying(true);
    setReport(null);
    setStatuses({});
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!me) return setVerifying(false);
    const r = await verifyChain(me.user_id, sorted, async (i, st) => {
      setStatuses((prev) => ({ ...prev, [sorted[i].seq]: st }));
      if (!reduce) await new Promise((res) => setTimeout(res, 45));
    });
    setReport(r);
    setVerifying(false);
  };

  return (
    <Shell>
      <PageHeader
        eyebrow="Audit log · append-only · chained SHA-256"
        title="Security"
        sub="Every action by the agent, the vault and the policy engine is recorded in a hash chain that your own browser recomputes. No sensitive data appears here."
      >
        <button type="button" onClick={verify} disabled={verifying || !events.length || !me} className="btn btn-lg btn-lime">
          {verifying ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Link2 className="size-4" aria-hidden />}
          Verify chain
        </button>
      </PageHeader>

      <dl className="mt-10 grid grid-cols-1 border-y border-hairline sm:grid-cols-3">
        {[
          ["Events recorded", events.length, "text-frost"],
          ["Attacks blocked", blocks, blocks ? "text-danger" : "text-frost"],
          ["Warnings", warns, warns ? "text-warn" : "text-frost"],
        ].map(([label, value, tone], i) => (
          <div key={String(label)} className={`flex flex-col-reverse py-6 ${i ? "sm:border-l sm:border-hairline sm:pl-8" : ""} max-sm:border-b max-sm:border-hairline`}>
            <dt className="eyebrow mt-1">{label}</dt>
            <dd className={`text-[44px] font-light leading-none tracking-[-0.04em] ${tone}`}>{audit.loading && !audit.data ? "—" : value}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-10 grid gap-8 lg:grid-cols-12">
        <section className="lg:col-span-8" aria-labelledby="timeline-title">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
            <h2 id="timeline-title" className="eyebrow">
              Timeline
            </h2>
            <div aria-live="polite" className="font-mono text-[11px] uppercase tracking-[0.04em]">
              {report?.ok && (
                <span className="flex items-center gap-1.5 text-ok">
                  <CheckCircle2 className="size-3.5" aria-hidden /> chain intact · {sorted.length} links
                  {!report.anchoredAtGenesis && " (anchored at an earlier event)"}
                </span>
              )}
              {report && !report.ok && (
                <span className="flex items-center gap-1.5 text-danger">
                  <XCircle className="size-3.5" aria-hidden /> tampering detected at event #{sorted[report.failedAt ?? 0]?.seq}
                </span>
              )}
            </div>
          </div>

          {audit.loading && !audit.data ? (
            <LoadingRows rows={5} label="Loading audit log…" />
          ) : audit.error ? (
            <ErrorState message={audit.error} onRetry={audit.reload} />
          ) : !events.length ? (
            <EmptyState title="No events yet." text="Sign-ins, searches, blocks and payments show up here as they happen." />
          ) : (
            <ol className="divide-y divide-hairline border-y border-hairline">
              {[...sorted].reverse().map((e) => {
                const d = described.get(e.seq) ?? describeAudit(e.type, e.payload);
                const actor = actorOf(d.actor);
                const st = statuses[e.seq];
                return (
                  <li key={e.seq} className={`flex gap-4 py-4 ${st && st !== "ok" ? "bg-danger/[0.06]" : ""}`}>
                    <span className="w-10 shrink-0 pt-0.5 font-mono text-[11px] text-slate">#{e.seq}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10.5px] uppercase tracking-[0.04em]">
                        <span style={{ color: actor.color }}>{actor.label}</span>
                        <span className="text-slate">{d.label}</span>
                        <span className="normal-case tracking-normal text-slate">{fmtTs(e.ts)}</span>
                        {d.severity !== "info" && (
                          <span className={d.severity === "block" ? "text-danger" : "text-warn"}>{d.severity === "block" ? "block" : "warning"}</span>
                        )}
                      </div>
                      <p className={`mt-1.5 break-words text-[14px] ${d.severity === "block" ? "text-danger" : "text-ash"}`}>{d.summary}</p>
                      <p className="mt-1.5 truncate font-mono text-[10.5px] text-slate" title={`prev ${e.prev_hash}\nhash ${e.hash}`}>
                        {e.prev_hash === GENESIS ? "genesis" : `${e.prev_hash.slice(0, 10)}…`} →{" "}
                        <span className={st === "ok" ? "text-ok" : st ? "text-danger" : ""}>{e.hash.slice(0, 24)}…</span>
                      </p>
                    </div>
                    <StatusIcon s={st} />
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        <aside className="space-y-2 lg:col-span-4">
          <section className="panel p-5" aria-labelledby="scheme-title">
            <h2 id="scheme-title" className="eyebrow">
              How verification works
            </h2>
            <p className="mt-3 font-mono text-[11.5px] leading-relaxed text-ash">
              hash<sub>n</sub> = SHA-256(prev_hash<sub>n</sub> ‖ canonical JSON of {"{"}user_id, ts, type, payload{"}"})
            </p>
            <p className="mt-3 text-[13px] leading-relaxed text-smoke">
              Your browser recomputes each hash with SubtleCrypto and checks that every event points to the previous one.
              Changing or removing any event breaks every link after it.
            </p>
          </section>
          <section className="panel p-5" aria-labelledby="rt-title">
            <h2 id="rt-title" className="eyebrow">
              Red team test cases
            </h2>
            <ul className="mt-3 divide-y divide-hairline">
              {RED_TEAM.map(([t, r]) => (
                <li key={t} className="flex items-start justify-between gap-3 py-2.5 text-[13px]">
                  <span className="text-ash">{t}</span>
                  <span className="shrink-0 font-mono text-[10px] uppercase tracking-[0.04em] text-slate">{r}</span>
                </li>
              ))}
            </ul>
          </section>
          <section className="panel p-5 text-[13px] leading-relaxed text-smoke" aria-labelledby="iso-title">
            <h2 id="iso-title" className="eyebrow mb-2">
              Isolation
            </h2>
            Your context is built from scratch every session, with Row-Level Security in the database. No memory is shared
            between users, and nothing read on stores becomes memory: only what you say yourself.
          </section>
        </aside>
      </div>
    </Shell>
  );
}
