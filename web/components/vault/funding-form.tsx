"use client";

import { useId, useState } from "react";
import { Loader2 } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { FundingSource } from "@/lib/contracts";

/**
 * MVP: a fonte de pagamento é um cartão de teste do emissor simulado (issuer_sim).
 * O usuário escolhe um token — nenhum número de cartão é digitado nem trafega por esta UI.
 * (Em produção: tokenização no iframe do emissor, ex. Stripe Elements; o PAN nunca toca nossos servidores.)
 */
export const TEST_TOKENS = [
  { token: "tok_test_visa", network: "Visa", last4: "4242", note: "aprova sempre" },
  { token: "tok_test_mastercard", network: "Mastercard", last4: "4444", note: "aprova sempre" },
] as const;

export function FundingForm({ onSaved }: { onSaved: (f: FundingSource) => void }) {
  const id = useId();
  const [token, setToken] = useState<string>(TEST_TOKENS[0].token);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const saved = await api.addFunding(token);
      if (!saved) throw new Error("Resposta inesperada do cofre.");
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-6">
      <fieldset>
        <legend className="label">Cartão de teste do emissor simulado</legend>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {TEST_TOKENS.map((t) => (
            <label
              key={t.token}
              className="flex cursor-pointer flex-col gap-3 border border-hairline-strong p-4 transition-colors has-[:checked]:border-frost has-[:checked]:bg-graphite has-[:focus-visible]:outline has-[:focus-visible]:outline-1 has-[:focus-visible]:outline-frost"
            >
              <span className="flex items-center justify-between">
                <span className="text-[15px]">{t.network}</span>
                <input
                  type="radio"
                  name={`${id}-token`}
                  value={t.token}
                  checked={token === t.token}
                  onChange={() => setToken(t.token)}
                  className="size-4 accent-[var(--frost)]"
                />
              </span>
              <span className="font-mono text-[13px] text-ash">•••• {t.last4}</span>
              <span className="font-mono text-[10.5px] uppercase tracking-[0.04em] text-slate">{t.note}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
        <button type="submit" className="btn btn-lg btn-frost" disabled={busy}>
          {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {busy ? "Tokenizando…" : "Usar este cartão"}
        </button>
        <p className="text-[13px] text-smoke">Tokenizado no emissor. Guardamos só a referência e os 4 últimos dígitos.</p>
      </div>
      <div aria-live="assertive">
        {error && (
          <p role="alert" className="border-l-2 border-danger pl-3 text-[14px] text-danger">
            {error}
          </p>
        )}
      </div>
    </form>
  );
}

export function FundingCard({ f }: { f: FundingSource }) {
  return (
    <div className="relative flex aspect-[1.586] w-full max-w-[300px] flex-col justify-between rounded-[6px] bg-plasma p-5 text-frost">
      <div className="flex items-center justify-between font-mono text-[10.5px] uppercase tracking-[0.04em] text-white/75">
        <span>{f.label ?? "tokenizado"}</span>
        <span className="capitalize">{f.network}</span>
      </div>
      <div>
        <p className="whitespace-nowrap font-mono text-[16px] tracking-[0.1em]">•••• •••• •••• {f.last4}</p>
        <p className="mt-2 break-all font-mono text-[10.5px] text-white/70">{f.ref}</p>
      </div>
    </div>
  );
}
