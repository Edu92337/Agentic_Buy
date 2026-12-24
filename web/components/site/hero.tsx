"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { ArrowDownRight, ArrowRight } from "lucide-react";
import { Typewriter } from "@/components/ui/typewriter";
import { useAuth } from "@/components/auth/auth-provider";
import { ParticleField } from "./particle-field";

const LINES = [["Compre", "em"], ["qualquer", "loja."], ["Só", "conversando."]];

const PROMPTS = [
  "um fone bluetooth com ANC até R$300",
  "tênis de corrida leve, tamanho 42",
  "cafeteira espresso que chegue até sexta",
  "o mesmo teclado que comprei em dezembro",
];

const TELEMETRY = [
  ["dados de cartão no contexto do LLM", "0"],
  ["cartões por compra · uso único", "1"],
  ["zonas isoladas", "3"],
  ["aprovação", "passkey"],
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
      {/* véu chapado atrás do texto (sem blur) para manter contraste sobre as partículas */}
      <div className="pointer-events-none absolute inset-y-0 left-0 -z-10 hidden w-[52%] bg-gradient-to-r from-void via-void/85 to-transparent lg:block" />

      <div className="wrap flex min-h-[calc(100svh-88px)] flex-col pt-16 max-md:pt-[42svh] md:pt-20">
        <div className="max-w-[820px]">
          <p className="eyebrow flex items-center gap-3">
            <span className="whitespace-nowrap text-frost">[ 01 ]</span> Agente de compras · cartão virtual de uso único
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
            Um agente que busca, compara e finaliza a compra por você — sem nunca ver o seu cartão. Cada compra usa um
            cartão virtual travado à loja e ao valor que você aprovou com sua passkey.
          </p>

          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link href={status === "authed" ? "/app" : "/register"} className="btn btn-lg btn-lime">
              {status === "authed" ? "Abrir console" : "Começar agora"} <ArrowRight className="size-4" aria-hidden />
            </Link>
            <a href="#como-funciona" className="btn btn-lg btn-outline">
              Como funciona <ArrowDownRight className="size-4" aria-hidden />
            </a>
          </div>

          <div className="panel mb-12 mt-10 flex max-w-[560px] items-center gap-3 px-4 py-3.5">
            <span className="size-1.5 shrink-0 animate-[blink_1.4s_ease-in-out_infinite] bg-frost" aria-hidden />
            <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-ash">
              <span className="sr-only">Exemplo de pedido: </span>
              <Typewriter delay={1.2} texts={PROMPTS} baseText="Quero " />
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
