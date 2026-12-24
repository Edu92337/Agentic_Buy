"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { ArrowRight, Minus, Plus } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { MOCK } from "@/lib/api";
import { ParticleField } from "./particle-field";

function useReveal() {
  const reduce = useReducedMotion();
  return reduce
    ? {}
    : {
        initial: { opacity: 0, y: 24 },
        whileInView: { opacity: 1, y: 0 },
        viewport: { once: true, margin: "-80px" },
        transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1] as const },
      };
}

/* ───────────── How it works — full-bleed Plasma Blue section with a 01–04 accordion ───────────── */

const STEPS = [
  {
    title: "You chat",
    text: "Say what you want, your budget and when you need it. The orchestrator (Claude) understands the request and the preferences you saved yourself. Nothing a store writes becomes an instruction or a memory.",
    meta: "orchestrator · claude-opus-5-5",
  },
  {
    title: "The agent browses",
    text: "A disposable, isolated browser opens real stores (read only) and sandbox stores. Each page is read by a quarantined model with no tools, which returns only validated JSON.",
    meta: "quarantined reader · no tools",
  },
  {
    title: "You approve",
    text: "A deterministic policy engine, not the LLM, writes the summary: store, amount, address by reference. You sign the hash of that intent with your passkey.",
    meta: "WebAuthn · challenge = SHA-256(intent)",
  },
  {
    title: "The vault pays",
    text: "Only then does the vault issue a single-use virtual card, locked to the store and the amount. The injector fills the checkout directly in the browser; the card is revoked right after the order.",
    meta: "AES-256-GCM · single_use card",
  },
];

export function HowItWorks() {
  const [open, setOpen] = useState(0);
  const reveal = useReveal();
  const reduce = useReducedMotion();
  const base = useId();

  return (
    <section id="como-funciona" className="scroll-mt-24 bg-plasma text-frost">
      <div className="wrap grid gap-12 py-20 md:py-28 lg:grid-cols-12">
        <motion.div {...reveal} className="lg:col-span-5">
          <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-white/70">[ 02 ] How it works</p>
          <h2 className="title mt-6 text-[clamp(2.25rem,4.6vw,4rem)]">From request to parcel, no forms.</h2>
          <p className="mt-6 max-w-md text-[16px] leading-relaxed text-white/75">
            Four steps, each in a separate environment. None of them gives the language model access to your money.
          </p>
        </motion.div>

        <motion.ol {...reveal} className="border-t border-white/30 lg:col-span-7">
          {STEPS.map((s, i) => {
            const expanded = open === i;
            const btnId = `${base}-b${i}`;
            const panelId = `${base}-p${i}`;
            return (
              <li key={s.title} className="border-b border-white/30">
                <h3>
                  <button
                    id={btnId}
                    type="button"
                    aria-expanded={expanded}
                    aria-controls={panelId}
                    onClick={() => setOpen(expanded ? -1 : i)}
                    className="group flex w-full items-baseline gap-6 py-6 text-left focus-visible:outline-frost"
                  >
                    <span className="w-8 shrink-0 font-mono text-[12px] tracking-[0.04em] text-white/70">0{i + 1}</span>
                    <span className="flex-1 text-[clamp(1.5rem,2.6vw,2.25rem)] font-light tracking-[-0.03em]">{s.title}</span>
                    <span className="grid size-8 shrink-0 place-items-center border border-white/40 transition-colors group-hover:border-frost">
                      {expanded ? <Minus className="size-4" aria-hidden /> : <Plus className="size-4" aria-hidden />}
                    </span>
                  </button>
                </h3>
                <AnimatePresence initial={false}>
                  {expanded && (
                    <motion.div
                      id={panelId}
                      role="region"
                      aria-labelledby={btnId}
                      initial={reduce ? false : { height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={reduce ? undefined : { height: 0, opacity: 0 }}
                      transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                      className="overflow-hidden"
                    >
                      <div className="pb-8 pl-14 pr-14">
                        <p className="max-w-xl text-[16px] leading-relaxed text-white/85">{s.text}</p>
                        <p className="mt-4 font-mono text-[11px] uppercase tracking-[0.04em] text-white/60">{s.meta}</p>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </li>
            );
          })}
        </motion.ol>
      </div>
    </section>
  );
}

/* ───────────── Security architecture ───────────── */

const ZONES = [
  {
    name: "Agent zone",
    tag: "no secrets",
    items: ["Orchestrator · claude-opus-5-5", "Quarantined reader · no tools", "Deterministic policy engine", "Per-user memory (RLS)"],
  },
  {
    name: "Browsing zone",
    tag: "controlled egress",
    items: ["Disposable Playwright per session", "Real sites, read only", "Private IP / SSRF blocking", "Redacted screenshots"],
  },
  {
    name: "Vault zone",
    tag: "no internet · signed calls",
    items: ["AES-256-GCM · per-user DEK", "Isolated KEK (KMS interface)", "HMAC-SHA256 blind index", "Virtual card issuer"],
  },
];

const GUARANTEES = [
  {
    title: "Prompt injection contained",
    text: "Pages are read by a model with no tools that only returns validated JSON. A hidden instruction becomes, at worst, a wrong value, and the policy engine checks it.",
  },
  {
    title: "Hashing where it fits, encryption where it fits",
    text: "Passwords with Argon2id. Address and CPF encrypted with envelope encryption. Lookups by blind index. Your real card is never stored here.",
  },
  {
    title: "Isolation between users",
    text: "Context built from scratch per session, Row-Level Security in the database and no memory shared between accounts.",
  },
];

export function SecurityArchitecture() {
  const reveal = useReveal();
  return (
    <section className="border-b border-hairline">
      <div className="wrap py-20 md:py-28">
        <motion.div {...reveal} className="grid gap-8 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <p className="eyebrow">[ 03 ] Security architecture</p>
            <h2 className="title mt-6 text-[clamp(2.25rem,4.6vw,4rem)]">Three zones. None trusts the others.</h2>
          </div>
          <p className="max-w-md self-end text-[16px] leading-relaxed text-smoke lg:col-span-5 lg:col-start-8">
            The model that decides never sees the card. The process that sees the card doesn’t decide. And store content
            never becomes an instruction.
          </p>
        </motion.div>

        <div className="mt-16 grid gap-2 md:grid-cols-3">
          {ZONES.map((z, i) => (
            <motion.article key={z.name} {...reveal} className="panel flex flex-col p-6 md:p-8">
              <div className="flex items-baseline justify-between gap-4">
                <h3 className="text-[22px] tracking-[-0.02em]">{z.name}</h3>
                <span className="font-mono text-[11px] text-slate">0{i + 1}</span>
              </div>
              <p className="eyebrow mt-2">{z.tag}</p>
              <ul className="mt-10 divide-y divide-hairline border-t border-hairline">
                {z.items.map((it) => (
                  <li key={it} className="py-3 text-[14px] text-ash">
                    {it}
                  </li>
                ))}
              </ul>
            </motion.article>
          ))}
        </div>

        <div className="mt-20 grid gap-10 md:grid-cols-3">
          {GUARANTEES.map((g) => (
            <motion.div key={g.title} {...reveal} className="border-t border-frost pt-6">
              <h3 className="text-[18px] tracking-[-0.01em]">{g.title}</h3>
              <p className="mt-3 text-[15px] leading-relaxed text-smoke">{g.text}</p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ───────────── Final CTA + footer ───────────── */

export function FinalCta() {
  const reveal = useReveal();
  const { status } = useAuth();
  return (
    <>
      <section className="wrap py-20 md:py-28">
        <motion.div {...reveal} className="grid items-stretch gap-2 lg:grid-cols-12">
          <div className="panel flex flex-col justify-between p-8 md:p-12 lg:col-span-7">
            <div>
              <p className="eyebrow">[ 04 ] Demo</p>
              <h2 className="title mt-6 max-w-xl text-[clamp(2rem,4vw,3.5rem)]">Watch the agent stop a scam live.</h2>
              <p className="mt-6 max-w-lg text-[16px] leading-relaxed text-smoke">
                One of the sandbox stores is malicious, with hidden instructions. Watch the guardrail step in, then finish the
                purchase safely.
              </p>
            </div>
            <div className="mt-12 flex flex-wrap gap-3">
              <Link href={status === "authed" ? "/app" : "/register"} className="btn btn-lg btn-frost">
                {status === "authed" ? "Start shopping" : "Create account"} <ArrowRight className="size-4" aria-hidden />
              </Link>
              <Link href="/security" className="btn btn-lg btn-ghost">
                View audit log
              </Link>
            </div>
          </div>
          <div className="panel relative min-h-[320px] overflow-hidden lg:col-span-5" aria-hidden>
            <ParticleField count={520} centerX={0.5} scale={0.42} />
          </div>
        </motion.div>
      </section>

      <footer className="border-t border-hairline">
        <div className="wrap flex flex-col gap-3 py-8 font-mono text-[11px] uppercase tracking-[0.04em] text-slate md:flex-row md:items-center md:justify-between">
          <span>agentic/buy · MVP{MOCK ? " · offline demo" : ""}</span>
          <span>No real payment data is collected: test cards from a simulated issuer.</span>
        </div>
      </footer>
    </>
  );
}
