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

/* ───────────── Como funciona — seção full-bleed Plasma Blue com acordeão 01–04 ───────────── */

const STEPS = [
  {
    title: "Você conversa",
    text: "Diga o que quer, o orçamento e o prazo. O orquestrador (Claude) entende o pedido e as preferências que você mesmo salvou — nada que uma loja escreva vira instrução ou memória.",
    meta: "orquestrador · claude-opus-5-5",
  },
  {
    title: "O agente navega",
    text: "Um browser efêmero e isolado abre lojas reais (só leitura) e lojas sandbox. Cada página é lida por um modelo em quarentena, sem ferramentas, que devolve apenas JSON validado.",
    meta: "leitor em quarentena · sem tools",
  },
  {
    title: "Você aprova",
    text: "Um policy engine determinístico — não o LLM — monta o resumo: loja, valor, endereço por referência. Você assina o hash desse intent com sua passkey.",
    meta: "WebAuthn · challenge = SHA-256(intent)",
  },
  {
    title: "O cofre paga",
    text: "Só então o cofre emite um cartão virtual de uso único, travado à loja e ao valor. O injector preenche o checkout direto no browser; o cartão é revogado logo após o pedido.",
    meta: "AES-256-GCM · cartão single_use",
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
          <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-white/70">[ 02 ] Como funciona</p>
          <h2 className="title mt-6 text-[clamp(2.25rem,4.6vw,4rem)]">Do pedido ao pacote, sem formulário.</h2>
          <p className="mt-6 max-w-md text-[16px] leading-relaxed text-white/75">
            Quatro etapas, cada uma num ambiente separado. Nenhuma delas dá ao modelo de linguagem acesso ao seu dinheiro.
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

/* ───────────── Arquitetura de segurança ───────────── */

const ZONES = [
  {
    name: "Zona do agente",
    tag: "sem segredos",
    items: ["Orquestrador · claude-opus-5-5", "Leitor em quarentena · sem tools", "Policy engine determinístico", "Memória por usuário (RLS)"],
  },
  {
    name: "Zona de navegação",
    tag: "egress controlado",
    items: ["Playwright efêmero por sessão", "Sites reais só leitura", "Bloqueio de IPs privados / SSRF", "Screenshots redigidos"],
  },
  {
    name: "Zona do cofre",
    tag: "sem internet · chamadas assinadas",
    items: ["AES-256-GCM · DEK por usuário", "KEK isolada (interface KMS)", "Blind index HMAC-SHA256", "Emissor de cartão virtual"],
  },
];

const GUARANTEES = [
  {
    title: "Prompt injection contida",
    text: "Páginas são lidas por um modelo sem ferramentas que só devolve JSON validado. Instrução escondida vira, no máximo, um dado errado — e o policy engine confere.",
  },
  {
    title: "Hash onde é hash, cifra onde é cifra",
    text: "Senhas com Argon2id. Endereço e CPF cifrados com envelope encryption. Buscas por blind index. O cartão real nunca é armazenado aqui.",
  },
  {
    title: "Isolamento entre usuários",
    text: "Contexto montado do zero por sessão, Row-Level Security no banco e nenhuma memória compartilhada entre contas.",
  },
];

export function SecurityArchitecture() {
  const reveal = useReveal();
  return (
    <section className="border-b border-hairline">
      <div className="wrap py-20 md:py-28">
        <motion.div {...reveal} className="grid gap-8 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <p className="eyebrow">[ 03 ] Arquitetura de segurança</p>
            <h2 className="title mt-6 text-[clamp(2.25rem,4.6vw,4rem)]">Três zonas. Nenhuma confia na outra.</h2>
          </div>
          <p className="max-w-md self-end text-[16px] leading-relaxed text-smoke lg:col-span-5 lg:col-start-8">
            O modelo que decide não vê o cartão. O processo que vê o cartão não decide. E o conteúdo das lojas nunca vira
            instrução.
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

/* ───────────── CTA final + rodapé ───────────── */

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
              <h2 className="title mt-6 max-w-xl text-[clamp(2rem,4vw,3.5rem)]">Veja o agente bloquear um golpe ao vivo.</h2>
              <p className="mt-6 max-w-lg text-[16px] leading-relaxed text-smoke">
                Entre as lojas sandbox há uma maliciosa, com instruções escondidas. Assista o guardrail agir e conclua a
                compra com segurança.
              </p>
            </div>
            <div className="mt-12 flex flex-wrap gap-3">
              <Link href={status === "authed" ? "/app" : "/register"} className="btn btn-lg btn-frost">
                {status === "authed" ? "Abrir console" : "Criar conta"} <ArrowRight className="size-4" aria-hidden />
              </Link>
              <Link href="/security" className="btn btn-lg btn-ghost">
                Ver audit log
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
          <span>agentic/buy · MVP{MOCK ? " · demo offline" : ""}</span>
          <span>Nenhum dado real de pagamento é coletado: cartões de teste do emissor simulado.</span>
        </div>
      </footer>
    </>
  );
}
