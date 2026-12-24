"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { ArrowDownRight, ArrowRight } from "lucide-react";
import { Typewriter } from "@/components/ui/typewriter";
import { useAuth } from "@/components/auth/auth-provider";
import { ParticleField } from "./particle-field";

const LINES = [["Shop", "any"], ["store.", "Just"], ["by", "chatting."]];

const PROMPTS = [
  "bluetooth headphones with ANC under R$300",
  "lightweight running shoes, size 42",
  "an espresso machine that arrives by Friday",
  "the same keyboard I bought in December",
];

const TELEMETRY = [
  ["card data in the LLM's context", "0"],
  ["card per purchase · single use", "1"],
  ["isolated zones", "3"],
  ["approval", "passkey"],
];

export function Hero() {
  const { status } = useAuth();
  const reduce = useReducedMotion();
  const word = (i: number) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 28 },
          animate: { opacity: 1, y: 0 },
          transition: { delay: 0.1 + i * 0.07, duration: 0.7, ease: [0.22, 1, 0.36, 1] as const },
        };

  return (
    <section className="relative isolate overflow-hidden border-b border-hairline">
      <motion.div
        className="absolute inset-x-0 top-0 -z-10 h-[44svh] md:inset-0 md:h-auto"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 1.4, ease: "easeOut" }}
        aria-hidden
      >
        <ParticleField centerX={0.74} scale={0.4} />
      </motion.div>
      {/* flat veil behind the text (no blur) to keep contrast over the particles */}
      <div className="pointer-events-none absolute inset-y-0 left-0 -z-10 hidden w-[52%] bg-gradient-to-r from-void via-void/85 to-transparent lg:block" />

      <div className="wrap flex min-h-[calc(100svh-88px)] flex-col pt-16 max-md:pt-[42svh] md:pt-20">
        <div className="max-w-[820px]">
          <p className="eyebrow flex items-center gap-3">
            <span className="whitespace-nowrap text-frost">[ 01 ]</span> Shopping agent · single-use virtual card
          </p>

          <h1 className="display mt-8 text-[clamp(3rem,7vw,6.25rem)]">
            {LINES.map((line, li) => (
              <span key={li} className="block">
                {line.map((w, wi) => (
                  <motion.span
                    key={w}
                    className={`mr-[0.22em] inline-block ${li === LINES.length - 1 ? "text-slate" : "text-frost"}`}
                    {...word(li * 2 + wi)}
                  >
                    {w}
                  </motion.span>
                ))}
              </span>
            ))}
          </h1>

          <p className="mt-7 max-w-[480px] text-pretty text-[17px] leading-relaxed text-smoke">
            An agent that searches, compares and checks out for you, without ever seeing your card. Each purchase uses a
            virtual card locked to the store and to the amount you approved with your passkey.
          </p>

          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link href={status === "authed" ? "/app" : "/register"} className="btn btn-lg btn-lime">
              {status === "authed" ? "Start shopping" : "Get started"} <ArrowRight className="size-4" aria-hidden />
            </Link>
            <a href="#como-funciona" className="btn btn-lg btn-outline">
              How it works <ArrowDownRight className="size-4" aria-hidden />
            </a>
          </div>

          <div className="panel mb-12 mt-10 flex max-w-[560px] items-center gap-3 px-4 py-3.5">
            <span className="size-1.5 shrink-0 animate-[blink_1.4s_ease-in-out_infinite] bg-frost" aria-hidden />
            <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-ash">
              <span className="sr-only">Example request: </span>
              <Typewriter delay={1.2} texts={PROMPTS} baseText="I want " />
            </span>
          </div>
        </div>

        <dl className="mt-auto grid grid-cols-2 border-t border-hairline md:grid-cols-4">
          {TELEMETRY.map(([k, v], i) => (
            <div key={k} className={`flex flex-col-reverse py-6 pr-4 ${i > 0 ? "md:border-l md:border-hairline md:pl-6" : ""} ${i % 2 ? "max-md:border-l max-md:border-hairline max-md:pl-4" : ""}`}>
              <dt className="eyebrow mt-1">{k}</dt>
              <dd className="text-[32px] font-light tracking-[-0.03em] text-frost">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
