"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Check, Fingerprint, Loader2, Lock, X } from "lucide-react";
import type { CheckoutIntent } from "@/lib/contracts";
import { RollingNumber } from "@/components/ui/rolling-number";
import { ApiError, errorMessage } from "@/lib/api";
import { brl } from "@/lib/format";
import { useAuth } from "@/components/auth/auth-provider";
import { ChallengeMismatchError, passkeyError, registerPasskey, signIntent, supportsPasskeys } from "@/lib/webauthn";

function useCountdown(seconds: number) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    const end = Date.now() + seconds * 1000;
    const t = setInterval(() => setLeft(Math.max(0, Math.round((end - Date.now()) / 1000))), 500);
    return () => clearInterval(t);
  }, [seconds]);
  return left;
}

function VirtualCard({ intent }: { intent: CheckoutIntent }) {
  return (
    <div className="relative flex aspect-[1.586] w-full flex-col justify-between rounded-[6px] bg-plasma p-5 text-frost">
      <div className="flex items-center justify-between font-mono text-[10.5px] uppercase tracking-[0.04em] text-white/75">
        <span>virtual · single use</span>
        <span>{intent.card.network}</span>
      </div>
      <div>
        <p className="whitespace-nowrap font-mono text-[16px] tracking-[0.1em]">•••• •••• •••• {intent.card.last4}</p>
        <p className="mt-2 font-mono text-[10.5px] text-white/70">issued only after you sign</p>
      </div>
    </div>
  );
}

type Props = {
  intent: CheckoutIntent | null;
  onApproved: (i: CheckoutIntent, assertion: unknown) => void;
  onReject: (i: CheckoutIntent) => void;
};

export function ApprovalSheet({ intent, ...handlers }: Props) {
  return <AnimatePresence>{intent && <ApprovalDialog key={intent.intent_id} intent={intent} {...handlers} />}</AnimatePresence>;
}

function ApprovalDialog({ intent, onApproved, onReject }: Omit<Props, "intent"> & { intent: CheckoutIntent }) {
  const [signing, setSigningState] = useState(false);
  const signingRef = useRef(false);
  const setSigning = (v: boolean) => {
    signingRef.current = v;
    setSigningState(v);
  };
  const [error, setError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const left = useCountdown(intent.expires_in_s);
  const reduce = useReducedMotion();
  const dialogRef = useRef<HTMLDivElement>(null);
  const approveRef = useRef<HTMLButtonElement>(null);
  const failing = intent.checks.filter((c) => !c.ok);
  const expired = left <= 0;
  const { me, refresh } = useAuth();
  // Contas só com senha precisam cadastrar uma passkey antes de aprovar (o backend responde 409 passkey_required).
  const [needsPasskey, setNeedsPasskey] = useState(me?.has_passkey === false);
  const [enrolling, setEnrolling] = useState(false);

  const enroll = async () => {
    if (!me) return;
    setEnrolling(true);
    setError(null);
    try {
      await registerPasskey(me.email);
      const fresh = await refresh();
      setNeedsPasskey(fresh ? !fresh.has_passkey : false);
    } catch (e) {
      setError(e instanceof ApiError || e instanceof TypeError ? errorMessage(e) : passkeyError(e));
    } finally {
      setEnrolling(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(() => setTotal(intent.total_cents / 100), reduce ? 0 : 250);
    return () => clearTimeout(t);
  }, [intent, reduce]);

  // foco inicial + trap de foco + Esc = recusar
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    (approveRef.current && !approveRef.current.disabled ? approveRef.current : dialogRef.current)?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !signingRef.current) {
        e.preventDefault();
        onReject(intent);
      }
      if (e.key === "Tab" && dialogRef.current) {
        const els = dialogRef.current.querySelectorAll<HTMLElement>("button:not([disabled]), [href], summary, [tabindex]:not([tabindex='-1'])");
        if (!els.length) return;
        const first = els[0];
        const last = els[els.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
      prev?.focus?.();
    };
  }, [intent, onReject]);

  const sign = async () => {
    setSigning(true);
    setError(null);
    try {
      const assertion = await signIntent(intent.intent_id, intent.intent_hash);
      onApproved(intent, assertion);
    } catch (e) {
      if (e instanceof ApiError && e.code === "passkey_required") {
        setNeedsPasskey(true);
        setSigning(false);
        return;
      }
      setError(
        e instanceof ChallengeMismatchError ? e.message : e instanceof ApiError || e instanceof TypeError ? errorMessage(e) : passkeyError(e),
      );
      setSigning(false);
    }
  };

  const mm = String(Math.floor(left / 60)).padStart(2, "0");
  const ss = String(left % 60).padStart(2, "0");

  return (
    <motion.div
      className="fixed inset-0 z-[60] flex items-end justify-center bg-black/80 p-2 sm:items-center sm:p-6"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <motion.div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-title"
        aria-describedby="approval-desc"
        tabIndex={-1}
        className="panel relative flex max-h-[94svh] w-full max-w-[960px] flex-col overflow-hidden outline-none"
        initial={reduce ? false : { y: 24, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        exit={reduce ? undefined : { y: 16, opacity: 0 }}
        transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="flex flex-wrap items-center gap-3 border-b border-hairline px-5 py-3">
          <h2 id="approval-title" className="text-[15px] text-frost">
            Approve purchase
          </h2>
          <span className="tag hidden sm:inline-flex">summary written by the policy engine</span>
          <span
            className={`ml-auto font-mono text-[12px] tabular-nums ${expired ? "text-danger" : left < 60 ? "text-warn" : "text-ash"}`}
            aria-label={`Expires in ${mm} minutes and ${ss} seconds`}
          >
            expires in {mm}:{ss}
          </span>
        </div>

        <div className="grid min-h-0 gap-8 overflow-y-auto p-5 md:grid-cols-[1fr_1.15fr] md:p-8">
          <div className="space-y-5">
            <VirtualCard intent={intent} />
            <ul className="flex flex-wrap gap-1.5" aria-label="Virtual card limits">
              {intent.card.locks.map((l) => (
                <li key={l} className="tag">
                  <Lock className="size-3" aria-hidden /> {l}
                </li>
              ))}
            </ul>
            <div className="panel-flat p-4">
              <p className="eyebrow">Delivery · {intent.address.label}</p>
              <p className="mt-2 font-mono text-[12px] text-ash">{intent.address.masked}</p>
              <p className="mt-1 break-all font-mono text-[11px] text-slate">{intent.address.ref}</p>
            </div>
          </div>

          <div className="flex flex-col">
            <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-slate">
              {intent.merchant} · {intent.domain}
            </p>
            <h3 id="approval-desc" className="mt-2 text-[22px] leading-snug tracking-[-0.02em] text-frost">
              {intent.item.title}
            </h3>

            <dl className="mt-6 space-y-2 text-[14px]">
              <div className="flex justify-between text-smoke">
                <dt>Subtotal</dt>
                <dd>{brl(intent.subtotal_cents)}</dd>
              </div>
              <div className="flex justify-between text-smoke">
                <dt>Shipping</dt>
                <dd>{intent.shipping_cents ? brl(intent.shipping_cents) : "free"}</dd>
              </div>
              <div className="flex items-baseline justify-between border-t border-hairline pt-3 text-frost">
                <dt>Total locked on the card</dt>
                <dd className="flex items-baseline text-[32px] font-light tracking-[-0.03em] tabular-nums">
                  <span className="mr-1.5 text-[15px] text-slate">R$</span>
                  <span className="sr-only">{brl(intent.total_cents)}</span>
                  <span aria-hidden>
                    <RollingNumber
                      value={total}
                      precision={2}
                      format={(v) => v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    />
                  </span>
                </dd>
              </div>
            </dl>

            <ul className="mt-6 divide-y divide-hairline border-y border-hairline" aria-label="Policy engine rules">
              {intent.checks.map((c) => (
                <li key={c.rule} className="flex items-start gap-3 py-2.5 text-[13px]">
                  <span
                    className={`mt-0.5 grid size-4 shrink-0 place-items-center border ${c.ok ? "border-ok/60 text-ok" : "border-danger/60 text-danger"}`}
                  >
                    {c.ok ? <Check className="size-2.5" aria-label="ok" /> : <X className="size-2.5" aria-label="failed" />}
                  </span>
                  <span className="min-w-0">
                    <span className="font-mono text-[12px] text-ash">{c.rule}</span>
                    <span className="text-smoke"> — {c.detail}</span>
                  </span>
                </li>
              ))}
            </ul>

            <details className="mt-4 text-[12px] text-slate">
              <summary className="cursor-pointer font-mono uppercase tracking-[0.04em] hover:text-ash">
                intent sha256 (what your passkey signs)
              </summary>
              <p className="mt-2 break-all font-mono text-[11px] text-ash">{intent.intent_hash}</p>
              <p className="mt-2">The app checks that the WebAuthn challenge is exactly this hash before calling the passkey.</p>
            </details>
          </div>
        </div>

        <div className="border-t border-hairline p-4">
          <div aria-live="assertive">
            {needsPasskey && (
              <div data-testid="passkey-required" className="mb-3 border-l-2 border-lime pl-3 text-[14px] text-ash">
                <p className="text-frost">You need a passkey to sign this purchase.</p>
                <p className="mt-1 text-smoke">
                  Your account only has a password. Purchases are always signed with a passkey (Face ID, fingerprint or
                  security key). Add one now: it takes a few seconds and this purchase stays valid.
                </p>
                {!supportsPasskeys() && (
                  <p className="mt-1 text-danger">This browser doesn’t support passkeys. Use a current browser on HTTPS or localhost.</p>
                )}
              </div>
            )}
            {error && (
              <p role="alert" className="mb-3 border-l-2 border-danger pl-3 text-[14px] text-danger">
                {error}
              </p>
            )}
            {failing.length > 0 && (
              <p className="mb-3 border-l-2 border-danger pl-3 text-[14px] text-danger">
                {failing.length} rule(s) failed: this purchase can’t be approved.
              </p>
            )}
            {expired && !error && (
              <p className="mb-3 border-l-2 border-danger pl-3 text-[14px] text-danger">
                This purchase request expired. Ask the agent to check out again.
              </p>
            )}
          </div>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" data-testid="reject-button" onClick={() => onReject(intent)} disabled={signing || enrolling} className="btn btn-lg btn-outline">
              Decline
            </button>
            {needsPasskey ? (
              <button
                type="button"
                data-testid="register-passkey"
                onClick={enroll}
                disabled={enrolling || expired || !supportsPasskeys()}
                className="btn btn-lg btn-lime"
              >
                {enrolling ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Fingerprint className="size-4" aria-hidden />}
                {enrolling ? "Creating passkey…" : "Add a passkey"}
              </button>
            ) : (
              <button
                ref={approveRef}
                type="button"
                data-testid="approve-button"
                onClick={sign}
                disabled={signing || failing.length > 0 || expired}
                className="btn btn-lg btn-lime"
              >
                {signing ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Fingerprint className="size-4" aria-hidden />}
                {signing ? "Waiting for your passkey…" : `Approve ${brl(intent.total_cents)} with passkey`}
              </button>
            )}
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
