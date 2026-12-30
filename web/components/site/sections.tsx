"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Minus, Plus } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { MOCK } from "@/lib/api";
import { ParticleField, type Shape } from "./particle-field";

/* ───────────── How it works: the light section. The particle figure follows the open step ───────────── */

const STEPS: { title: string; text: string; shape: Shape }[] = [
  {
    title: "You chat",
    text: "Say what you want, your budget and when you need it. The agent uses the preferences you saved yourself. Nothing a store writes becomes an instruction or a memory.",
    shape: "chat",
  },
  {
    title: "The agent browses",
    text: "A disposable, isolated browser opens the stores. Each page is read by a quarantined model that has no tools and can only return validated data.",
    shape: "browser",
  },
  {
    title: "You approve",
    text: "Fixed rules, not the language model, write the summary: store, amount and address. You sign exactly that summary with your passkey.",
    shape: "passkey",
  },
  {
    title: "The vault pays",
    text: "Only then does the vault issue a single-use virtual card, locked to the store and the amount. It is revoked right after the order.",
    shape: "card",
  },
];

export function HowItWorks() {
  const [open, setOpen] = useState(0);
  const [figure, setFigure] = useState<Shape>(STEPS[0].shape);
  const reduce = useReducedMotion();
  const base = useId();

  return (
    <section id="como-funciona" className="day scroll-mt-[88px]">
      <div className="wrap grid items-center gap-x-16 gap-y-8 py-20 md:py-28 lg:grid-cols-2">
        <div className="h-[300px] lg:row-span-2 lg:h-[560px]" aria-hidden>
          <ParticleField shape={figure} scale={0.4} count={2600} />
        </div>
        <div className="lg:self-end">
          <h2 className="title text-[clamp(2rem,3.8vw,3.25rem)]">From request to parcel, no forms.</h2>
          <p className="mt-4 max-w-md text-lg leading-relaxed text-soft">
            Four steps in separate environments. None of them gives the language model access to your money.
          </p>
        </div>

        <ol className="border-t border-line lg:self-start">
          {STEPS.map((s, i) => {
            const expanded = open === i;
            const btnId = `${base}-b${i}`;
            const panelId = `${base}-p${i}`;
            return (
              <li key={s.title} className="border-b border-line">
                <h3>
                  <button
                    id={btnId}
                    type="button"
                    aria-expanded={expanded}
                    aria-controls={panelId}
                    onClick={() => {
                      setOpen(expanded ? -1 : i);
                      setFigure(s.shape);
                    }}
                    className="flex w-full items-center gap-5 py-4 text-left focus-visible:outline-strong"
                  >
                    <span className="w-4 shrink-0 text-lg text-quiet">{i + 1}</span>
                    <span className="flex-1 text-xl">{s.title}</span>
                    {expanded ? <Minus className="size-5" aria-hidden /> : <Plus className="size-5" aria-hidden />}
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
                      <p className="max-w-xl pb-6 pl-9 pr-8 text-base leading-relaxed text-copy">{s.text}</p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}

/* ───────────── Security architecture ───────────── */

const ZONES = [
  {
    name: "Agent",
    rule: "Decides, but holds no secrets",
    items: ["Orchestrator that talks to you", "Quarantined page reader without tools", "Fixed policy engine", "Memory separated per user"],
  },
  {
    name: "Browser",
    rule: "Sees stores, with controlled network access",
    items: ["Disposable browser per session", "Real sites are read only", "Private networks blocked", "Redacted screenshots"],
  },
  {
    name: "Vault",
    rule: "Holds your data, with no internet access",
    items: ["AES-256-GCM with one key per user", "Master key kept apart", "Lookups without decrypting", "Virtual card issuer"],
  },
];

const GUARANTEES = [
  {
    title: "Hidden instructions go nowhere",
    text: "A malicious page can, at worst, produce a wrong value, and the policy engine checks every value.",
  },
  {
    title: "Your real card is never stored",
    text: "Passwords use Argon2id. Address and CPF are encrypted. The card stays with the issuer.",
  },
  {
    title: "Accounts never mix",
    text: "Each session starts from scratch, and the database itself blocks access to another user’s rows.",
  },
];

export function SecurityArchitecture() {
  return (
    <section className="wrap py-20 md:py-28">
      <h2 className="title max-w-2xl text-[clamp(2rem,3.8vw,3.25rem)]">Three zones. None trusts the others.</h2>
      <p className="mt-4 max-w-xl text-lg leading-relaxed text-soft">
        The model that decides never sees the card. The process that sees the card never decides.
      </p>

      <div className="panel mt-12 grid divide-line max-md:divide-y md:grid-cols-3 md:divide-x">
        {ZONES.map((z) => {
          const vault = z.name === "Vault";
          return (
            <article key={z.name} className="p-6 md:p-8">
              <h3 className={`text-xl ${vault ? "text-vault" : "text-strong"}`}>{z.name}</h3>
              <p className="mt-1 text-base text-soft">{z.rule}</p>
              <ul className="mt-6 space-y-3">
                {z.items.map((it) => (
                  <li key={it} className="text-base text-copy">
                    {it}
                  </li>
                ))}
              </ul>
            </article>
          );
        })}
      </div>

      <div className="mt-14 grid gap-x-12 gap-y-8 md:grid-cols-3">
        {GUARANTEES.map((g) => (
          <div key={g.title}>
            <h3 className="text-lg">{g.title}</h3>
            <p className="mt-2 text-base leading-relaxed text-soft">{g.text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

/* ───────────── Final CTA + footer ───────────── */

export function FinalCta() {
  const { status } = useAuth();
  const authed = status === "authed";
  return (
    <>
      <section className="wrap pb-20 md:pb-28">
        <div className="panel grid items-center overflow-hidden lg:grid-cols-2">
          <div className="p-8 md:p-12">
            <h2 className="title text-[clamp(1.875rem,3.2vw,2.75rem)]">Watch the agent stop a scam live.</h2>
            <p className="mt-4 max-w-lg text-lg leading-relaxed text-soft">
              One of the demo stores hides instructions for the agent. See it get blocked, then finish the purchase safely.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href={authed ? "/app" : "/register"} className="btn btn-lg btn-primary">
                {authed ? "Start shopping" : "Create account"}
              </Link>
              <Link href="/security" className="btn btn-lg btn-outline">
                View audit log
              </Link>
            </div>
          </div>
          <div className="h-[300px] lg:h-[400px]" aria-hidden>
            <ParticleField shape="shield" count={1500} scale={0.38} />
          </div>
        </div>
      </section>

      <footer className="border-t border-line">
        <div className="wrap flex flex-col gap-2 py-8 text-sm text-quiet md:flex-row md:justify-between">
          <span>Agentic Buy{MOCK ? ", offline demo" : ""}</span>
          <span>No real payment data is collected. Test cards come from a simulated issuer.</span>
        </div>
      </footer>
    </>
  );
}
