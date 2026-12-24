"use client";

import { useId, useState } from "react";
import { Fingerprint, Loader2, Plus, X } from "lucide-react";
import { AddressForm, MaskedAddressCard } from "@/components/vault/address-form";
import { FundingCard, FundingForm } from "@/components/vault/funding-form";
import { ApiError, api, errorMessage } from "@/lib/api";
import type { Policies } from "@/lib/contracts";
import { brl } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { passkeyError, stepUp } from "@/lib/webauthn";
import { EmptyState, ErrorState, LoadingRows, PageHeader, Shell } from "./page-header";

function Section({ title, meta, children, className = "" }: { title: string; meta?: string; children: React.ReactNode; className?: string }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={`panel p-6 md:p-8 ${className}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={id} className="text-[20px] tracking-[-0.02em]">
          {title}
        </h2>
        {meta && <span className="eyebrow">{meta}</span>}
      </div>
      <div className="mt-6">{children}</div>
    </section>
  );
}

function Range({
  label,
  value,
  min,
  max,
  step,
  format,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onChange: (v: number) => void;
}) {
  const id = useId();
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="label mb-0">
          {label}
        </label>
        <output htmlFor={id} className="font-mono text-[14px] text-frost">
          {format(value)}
        </output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-3 w-full accent-[var(--frost)]"
      />
    </div>
  );
}

function PolicyForm({ initial, onSaved }: { initial: Policies; onSaved: (p: Policies) => void }) {
  const [p, setP] = useState<Policies>(initial);
  const [busy, setBusy] = useState<null | "save" | "stepup">(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const dirty = JSON.stringify(p) !== JSON.stringify(initial);
  const set = <K extends keyof Policies>(k: K) => (v: Policies[K]) => setP((s) => ({ ...s, [k]: v }));

  const save = async () => {
    setMsg(null);
    setBusy("save");
    try {
      let saved: Policies;
      try {
        saved = await api.putPolicies(p);
      } catch (e) {
        if (!(e instanceof ApiError) || (e.status !== 401 && e.status !== 403)) throw e;
        // step-up: asserção WebAuthn recente (< 5 min) exigida pelo backend
        setBusy("stepup");
        try {
          await stepUp();
        } catch (pk) {
          throw new Error(pk instanceof ApiError ? pk.message : passkeyError(pk));
        }
        setBusy("save");
        saved = await api.putPolicies(p);
      }
      setP(saved ?? p);
      onSaved(saved ?? p);
      setMsg({ ok: true, text: "Políticas salvas e registradas no audit log." });
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <div className="grid gap-8 sm:grid-cols-2">
        <Range label="Limite por compra" value={p.per_purchase_cents} min={10000} max={500000} step={5000} format={brl} onChange={set("per_purchase_cents")} />
        <Range label="Limite por dia" value={p.daily_cents} min={10000} max={1000000} step={10000} format={brl} onChange={set("daily_cents")} />
        <Range label="Reputação mínima da loja" value={p.min_trust_score} min={0} max={100} step={5} format={(v) => `${v}/100`} onChange={set("min_trust_score")} />
        <Range
          label="Bloquear domínios mais novos que"
          value={p.min_domain_age_days}
          min={0}
          max={365}
          step={15}
          format={(v) => (v ? `${v} dias` : "desligado")}
          onChange={set("min_domain_age_days")}
        />
        <Range
          label="Variação de preço tolerada no checkout"
          value={p.max_price_drift_bps}
          min={0}
          max={2000}
          step={50}
          format={(v) => (v ? `${(v / 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%` : "zero")}
          onChange={set("max_price_drift_bps")}
        />
      </div>
      <div className="mt-6 flex items-center justify-between gap-4 border-y border-hairline py-3 text-[14px] text-ash">
        <span>Passkey em toda compra</span>
        <span className="tag">sempre exigida</span>
      </div>
      <div className="mt-6 flex flex-col gap-4 sm:flex-row sm:items-center">
        <button type="button" onClick={save} disabled={!dirty || !!busy} className="btn btn-lg btn-lime">
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Fingerprint className="size-4" aria-hidden />}
          {busy === "stepup" ? "Confirme com a passkey…" : busy ? "Salvando…" : "Salvar com passkey"}
        </button>
        {dirty && !busy && (
          <button type="button" onClick={() => setP(initial)} className="btn btn-ghost">
            Descartar
          </button>
        )}
        <p className="text-[13px] text-smoke">Mudanças exigem reautenticação (step-up) e entram no audit log.</p>
      </div>
      <div aria-live="polite">
        {msg && (
          <p role={msg.ok ? "status" : "alert"} className={`mt-4 border-l-2 pl-3 text-[14px] ${msg.ok ? "border-ok text-ok" : "border-danger text-danger"}`}>
            {msg.text}
          </p>
        )}
      </div>
    </div>
  );
}

const PROTECTION = [
  ["Senha", "Argon2id + salt + pepper"],
  ["Endereço / CPF", "AES-256-GCM · envelope"],
  ["Busca", "HMAC-SHA256 blind index"],
  ["Cartão real", "não armazenado (emissor)"],
  ["Cartão virtual", "só em memória · uso único"],
  ["Aprovação", "WebAuthn sobre SHA-256 do intent"],
];

export function VaultView() {
  const summary = useApi((s) => api.vaultSummary(s));
  const [adding, setAdding] = useState(false);
  const d = summary.data;

  return (
    <Shell>
      <PageHeader
        eyebrow="Zona do cofre · sem internet · chamadas assinadas"
        title="Cofre"
        sub="Aqui ficam apenas máscaras e referências. Os dados reais vivem cifrados num serviço isolado; o agente só conhece os identificadores vault://."
      />

      <div className="mt-10">
        {summary.loading && !d ? (
          <LoadingRows rows={4} label="Carregando cofre…" />
        ) : summary.error && !d ? (
          <ErrorState message={summary.error} onRetry={summary.reload} />
        ) : d ? (
          <div className="grid gap-2 lg:grid-cols-3">
            <Section title="Fonte de pagamento" meta="tokenizada no emissor" className="lg:col-span-2">
              {d.funding ? (
                <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
                  <FundingCard f={d.funding} />
                  <ul className="space-y-3 text-[14px] text-smoke">
                    <li>O número completo nunca é armazenado aqui — fica tokenizado no emissor.</li>
                    <li>Cada compra gera um cartão virtual de uso único, travado à loja e ao valor.</li>
                  </ul>
                </div>
              ) : (
                <FundingForm onSaved={(f) => summary.setData((s) => (s ? { ...s, funding: f } : s))} />
              )}

              <div className="mt-10 flex items-baseline justify-between gap-4 border-t border-hairline pt-6">
                <h3 className="eyebrow">Cartões virtuais emitidos</h3>
                <span className="font-mono text-[28px] font-light tracking-[-0.02em] text-frost">{d.virtual_cards_issued}</span>
              </div>
              <p className="mt-2 text-[13px] text-smoke">
                Uso único, travados à loja e ao valor aprovado, revogados logo após o pagamento. O número nunca é exibido nem guardado.
              </p>
            </Section>

            <Section title="Endereços" meta="AES-256-GCM">
              {d.addresses.length === 0 && !adding && (
                <EmptyState title="Nenhum endereço." text="Sem endereço salvo o agente não consegue fechar compras." />
              )}
              <div className="space-y-2">
                {d.addresses.map((a) => (
                  <MaskedAddressCard key={a.ref} a={a} />
                ))}
              </div>
              {adding ? (
                <div className="mt-6 border-t border-hairline pt-6">
                  <div className="mb-4 flex items-center justify-between">
                    <p className="eyebrow">Novo endereço</p>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setAdding(false)}>
                      <X className="size-3.5" aria-hidden /> Cancelar
                    </button>
                  </div>
                  <AddressForm
                    compact
                    onSaved={(a) => {
                      summary.setData((s) => (s ? { ...s, addresses: [...s.addresses, a] } : s));
                      setAdding(false);
                    }}
                  />
                </div>
              ) : (
                <button type="button" className="btn btn-outline mt-6 w-full" onClick={() => setAdding(true)}>
                  <Plus className="size-4" aria-hidden /> Adicionar endereço
                </button>
              )}
              <p className="mt-6 text-[13px] text-smoke">
                O policy engine só aceita entregas em endereços desta lista, comparando por blind index.
              </p>
            </Section>

            <Section title="Políticas de gasto" meta="aplicadas pelo policy engine" className="lg:col-span-2">
              {d.policies ? (
                <PolicyForm
                  initial={d.policies}
                  onSaved={(p) => summary.setData((s) => (s ? { ...s, policies: p } : s))}
                />
              ) : (
                <ErrorState message="Não foi possível carregar as políticas." onRetry={summary.reload} />
              )}
            </Section>

            <Section title="Como seus dados são protegidos">
              <dl className="divide-y divide-hairline border-y border-hairline text-[13px]">
                {PROTECTION.map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 py-2.5">
                    <dt className="text-smoke">{k}</dt>
                    <dd className="text-right font-mono text-[12px] text-ash">{v}</dd>
                  </div>
                ))}
              </dl>
            </Section>
          </div>
        ) : null}
      </div>
    </Shell>
  );
}
