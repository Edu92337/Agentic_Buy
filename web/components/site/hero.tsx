"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth/auth-provider";
import { Typewriter } from "@/components/ui/typewriter";
import { ParticleField } from "./particle-field";

const PROMPTS = [
  "bluetooth headphones under R$300",
  "lightweight running shoes, size 42",
  "an espresso machine by Friday",
  "the same keyboard I bought in December",
];

export function Hero() {
  const { status } = useAuth();
  const authed = status === "authed";

  return (
    <section className="relative isolate overflow-hidden">
      <div className="absolute inset-x-0 top-0 -z-10 h-[42svh] lg:inset-y-0 lg:left-1/2 lg:h-auto" aria-hidden>
        <ParticleField shape="bag" scale={0.37} />
      </div>

      <div className="wrap flex min-h-[calc(100svh-88px)] flex-col justify-center py-16 max-lg:pt-[42svh]">
        <div className="max-w-[640px]">
          <h1 className="display text-[clamp(2.75rem,5.6vw,5rem)]">Shop any store just by chatting.</h1>
          <p className="mt-6 max-w-[500px] text-pretty text-lg leading-relaxed text-soft">
            Your agent searches, compares and checks out without ever seeing your card. Each purchase gets its own virtual
            card, locked to the store and the amount you approve.
          </p>

          {/* Same shape as the Shop composer: what you see here is how you use it */}
          <div className="mt-10 flex max-w-[580px] items-center gap-3 rounded-[28px] border border-line-strong bg-sunken p-2 max-sm:flex-col max-sm:items-stretch">
            <span className="min-w-0 flex-1 truncate px-4 text-base text-copy max-sm:py-2">
              <span className="sr-only">Example request: </span>
              <Typewriter delay={0.6} texts={PROMPTS} baseText="I want " />
            </span>
            <Link href={authed ? "/app" : "/register"} className="btn btn-lg btn-primary">
              {authed ? "Start shopping" : "Create account"}
            </Link>
          </div>
          <a href="#como-funciona" className="mt-6 inline-block text-base text-copy underline decoration-line-strong underline-offset-4 hover:text-strong hover:decoration-strong">
            See how a purchase works
          </a>
        </div>
      </div>
    </section>
  );
}
