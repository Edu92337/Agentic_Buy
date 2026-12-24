"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, Fingerprint, Loader2 } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { AddressForm, MaskedAddressCard } from "@/components/vault/address-form";
import { FundingCard, FundingForm } from "@/components/vault/funding-form";
import { api, errorMessage } from "@/lib/api";
import type { FundingSource, MaskedAddress } from "@/lib/contracts";
import { useApi } from "@/lib/use-api";
import { passkeyError, registerPasskey } from "@/lib/webauthn";
import { ErrorState, LoadingRows, PageHeader, Shell } from "./page-header";

function Step({
  n,
  title,
  done,
  children,
}: {
  n: string;
  title: string;
  done: boolean;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={`step-${n}`} className="grid gap-6 border-b border-hairline py-10 lg:grid-cols-12">
      <div className="lg:col-span-4">
        <p className="font-mono text-[12px] text-slate">{n}</p>
        <h2 id={`step-${n}`} className="mt-3 flex items-center gap-3 text-[26px] tracking-[-0.02em]">
          {title}
          {done && (
            <span className="tag border-ok/50 text-ok">
              <Check className="size-3" aria-hidden /> feito
            </span>
          )}
        </h2>
      </div>
      <div className="lg:col-span-8">{children}</div>
    </section>
  );
}

function PasskeyStep() {
  const { me, refresh } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const has = !!me?.has_passkey;

  const add = async () => {
    if (!me) return;
    setBusy(true);
    setError(null);
    try {
      await registerPasskey(me.email);
      await refresh();
    } catch (e) {
      setError(e instanceof TypeError ? errorMessage(e) : passkeyError(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Step n="01" title="Passkey" done={has}>
      {has ? (
        <p className="text-[15px] text-smoke">Sua conta já tem uma passkey. É ela que assina cada compra.</p>
      ) : (
        <div className="space-y-4">
          <p className="max-w-xl text-[15px] text-smoke">
            Você entrou com senha. Para aprovar compras é obrigatório ter uma passkey: o pagamento só acontece com uma
            assinatura WebAuthn sobre o hash do pedido.
          </p>
          <button type="button" onClick={add} className="btn btn-lg btn-frost" disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Fingerprint className="size-4" aria-hidden />}
            Registrar passkey
          </button>
          {error && (
            <p role="alert" className="border-l-2 border-danger pl-3 text-[14px] text-danger">
              {error}
            </p>
          )}
        </div>
      )}
    </Step>
  );
}

export function OnboardingView() {
  const summary = useApi((s) => api.vaultSummary(s));
  const { me } = useAuth();
  const [justSavedAddr, setJustSavedAddr] = useState<MaskedAddress | null>(null);
  const [justSavedFunding, setJustSavedFunding] = useState<FundingSource | null>(null);

  const addresses = summary.data?.addresses ?? [];
  const funding = justSavedFunding ?? summary.data?.funding ?? null;
  const hasAddress = addresses.length > 0 || !!justSavedAddr;
  const ready = hasAddress && !!funding && !!me?.has_passkey;

  return (
    <Shell>
      <PageHeader
        eyebrow="Configuração · 3 passos"
        title="Prepare o cofre."
        sub="Endereço e fonte de pagamento ficam cifrados num serviço isolado. Depois de salvos, nem esta tela mostra os dados de novo — só máscaras e referências."
      />

      {summary.loading && !summary.data ? (
        <div className="mt-10">
          <LoadingRows rows={3} label="Carregando cofre…" />
        </div>
      ) : summary.error && !summary.data ? (
        <div className="mt-10">
          <ErrorState message={summary.error} onRetry={summary.reload} />
        </div>
      ) : (
        <>
          <PasskeyStep />

          <Step n="02" title="Endereço de entrega" done={hasAddress}>
            {justSavedAddr && (
              <div className="mb-8 space-y-3" aria-live="polite">
                <p className="eyebrow text-ok">Salvo no cofre</p>
                <MaskedAddressCard a={justSavedAddr} />
              </div>
            )}
            {addresses.length > 0 && !justSavedAddr && (
              <div className="mb-8 grid gap-2 sm:grid-cols-2">
                {addresses.map((a) => (
                  <MaskedAddressCard key={a.ref} a={a} />
                ))}
              </div>
            )}
            {!hasAddress && (
              <AddressForm
                onSaved={(a) => {
                  setJustSavedAddr(a);
                  summary.setData((d) => (d ? { ...d, addresses: [...d.addresses, a] } : d));
                }}
              />
            )}
            {hasAddress && <p className="text-[14px] text-smoke">Outros endereços podem ser adicionados no Cofre.</p>}
          </Step>

          <Step n="03" title="Fonte de pagamento" done={!!funding}>
            {funding ? (
              <div className="flex flex-col gap-6 sm:flex-row sm:items-center" aria-live="polite">
                <FundingCard f={funding} />
                <p className="max-w-sm text-[14px] text-smoke">
                  Cada compra gera um cartão virtual de uso único derivado desta fonte, travado à loja e ao valor aprovado.
                </p>
              </div>
            ) : (
              <FundingForm onSaved={setJustSavedFunding} />
            )}
          </Step>

          <div className="flex flex-col gap-4 pt-10 sm:flex-row sm:items-center">
            {ready ? (
              <Link href="/app" className="btn btn-lg btn-lime">
                Fazer a primeira compra <ArrowRight className="size-4" aria-hidden />
              </Link>
            ) : (
              <p className="text-[14px] text-smoke">Conclua os passos acima para liberar compras.</p>
            )}
          </div>
        </>
      )}
    </Shell>
  );
}
