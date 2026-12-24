"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Fingerprint, KeyRound, Loader2 } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { ApiError, MOCK, api, errorMessage, safeNext } from "@/lib/api";
import { loginWithPasskey, passkeyError, registerPasskey, supportsPasskeys } from "@/lib/webauthn";

type Mode = "login" | "register";

const COPY = {
  login: {
    eyebrow: "Sign in",
    title: "Welcome back.",
    sub: "Use your passkey: the private key never leaves your device and there is no password to leak.",
    passkey: "Sign in with passkey",
    password: "Sign in with password",
    swap: ["No account yet?", "Create account", "/register"],
  },
  register: {
    eyebrow: "Create account",
    title: "Your account, protected by a passkey.",
    sub: "Your passkey also signs every purchase. Without it, no virtual card is issued.",
    passkey: "Create with passkey",
    password: "Create with password",
    swap: ["Already have an account?", "Sign in", "/login"],
  },
} as const;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function AuthForm({ mode }: { mode: Mode }) {
  const c = COPY[mode];
  const router = useRouter();
  const { status, refresh } = useAuth();
  const id = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [usePassword, setUsePassword] = useState(false);
  const [busy, setBusy] = useState<null | "passkey" | "password">(null);
  const [error, setError] = useState<string | null>(null);
  const [canPasskey, setCanPasskey] = useState(true);

  useEffect(() => {
    // capacidade do navegador só é conhecida no cliente
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCanPasskey(supportsPasskeys());
  }, []);

  useEffect(() => {
    if (status === "authed") router.replace(nextPath(mode));
  }, [status, router, mode]);

  const done = async () => {
    const me = await refresh();
    if (me) router.replace(nextPath(mode));
  };

  const onPasskey = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === "register" && !EMAIL_RE.test(email)) return setError("Enter a valid email.");
    setBusy("passkey");
    try {
      if (mode === "register") await registerPasskey(email.trim());
      else await loginWithPasskey(email.trim() || undefined);
      await done();
    } catch (err) {
      setError(err instanceof ApiError || err instanceof TypeError ? errorMessage(err) : passkeyError(err));
    } finally {
      setBusy(null);
    }
  };

  const onPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!EMAIL_RE.test(email)) return setError("Enter a valid email.");
    if (mode === "register") {
      if (password.length < 12) return setError("Use at least 12 characters for your password.");
      if (password !== confirm) return setError("The passwords don't match.");
    }
    setBusy("password");
    try {
      if (mode === "register") await api.passwordRegister(email.trim(), password);
      else await api.passwordLogin(email.trim(), password);
      setPassword("");
      setConfirm("");
      await done();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const errId = `${id}-err`;

  return (
    <main className="wrap grid flex-1 gap-12 py-16 md:py-24 lg:grid-cols-12">
      <div className="lg:col-span-5">
        <p className="eyebrow">{c.eyebrow}</p>
        <h1 className="title mt-6 text-[clamp(2.5rem,5vw,4.25rem)]">{c.title}</h1>
        <p className="mt-6 max-w-md text-[16px] leading-relaxed text-smoke">{c.sub}</p>
        <ul className="mt-10 max-w-md divide-y divide-hairline border-y border-hairline text-[14px] text-ash">
          <li className="flex gap-4 py-3">
            <span className="font-mono text-[11px] text-slate">01</span> Passkey (WebAuthn), the default
          </li>
          <li className="flex gap-4 py-3">
            <span className="font-mono text-[11px] text-slate">02</span> Password as a fallback, stored with Argon2id
          </li>
          <li className="flex gap-4 py-3">
            <span className="font-mono text-[11px] text-slate">03</span> Session in an HttpOnly cookie · SameSite=Strict
          </li>
        </ul>
        {MOCK && <p className="mt-6 font-mono text-[11px] uppercase tracking-[0.04em] text-slate">Offline demo: simulated passkey.</p>}
      </div>

      <div className="lg:col-span-6 lg:col-start-7">
        <div className="panel p-6 md:p-10">
          <form onSubmit={onPasskey} noValidate aria-describedby={error ? errId : undefined}>
            <label htmlFor={`${id}-email`} className="label">
              Email {mode === "login" && <span className="text-slate normal-case tracking-normal">(optional with a passkey)</span>}
            </label>
            <input
              id={`${id}-email`}
              type="email"
              inputMode="email"
              autoComplete={mode === "login" ? "username webauthn" : "email"}
              className="field"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              maxLength={254}
              aria-invalid={!!error && !EMAIL_RE.test(email) && (mode === "register" || usePassword)}
              required={mode === "register"}
            />
            {!usePassword && (
              <button type="submit" className="btn btn-lg btn-lime mt-6 w-full" disabled={!!busy || !canPasskey}>
                {busy === "passkey" ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Fingerprint className="size-4" aria-hidden />}
                {busy === "passkey" ? "Waiting for your authenticator…" : c.passkey}
              </button>
            )}
            {!canPasskey && !usePassword && (
              <p className="mt-3 text-[13px] text-smoke">This browser doesn’t support passkeys. Use a password below.</p>
            )}
          </form>

          <div className="my-8 flex items-center gap-4" aria-hidden>
            <span className="h-px flex-1 bg-hairline" />
            <span className="eyebrow">or</span>
            <span className="h-px flex-1 bg-hairline" />
          </div>

          {!usePassword ? (
            <button type="button" className="btn btn-outline w-full" onClick={() => setUsePassword(true)}>
              <KeyRound className="size-4" aria-hidden /> {c.password}
            </button>
          ) : (
            <form onSubmit={onPassword} noValidate className="space-y-5">
              <div>
                <label htmlFor={`${id}-pw`} className="label">
                  Password
                </label>
                <input
                  id={`${id}-pw`}
                  type="password"
                  autoComplete={mode === "register" ? "new-password" : "current-password"}
                  className="field"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={mode === "register" ? 12 : undefined}
                  maxLength={256}
                  required
                />
                {mode === "register" && <p className="mt-2 text-[12px] text-slate">At least 12 characters.</p>}
              </div>
              {mode === "register" && (
                <div>
                  <label htmlFor={`${id}-pw2`} className="label">
                    Confirm password
                  </label>
                  <input
                    id={`${id}-pw2`}
                    type="password"
                    autoComplete="new-password"
                    className="field"
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    maxLength={256}
                    required
                  />
                </div>
              )}
              <div className="flex flex-wrap gap-3">
                <button type="submit" className="btn btn-lg btn-frost flex-1" disabled={!!busy}>
                  {busy === "password" ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ArrowRight className="size-4" aria-hidden />}
                  {c.password}
                </button>
                <button type="button" className="btn btn-lg btn-ghost" onClick={() => setUsePassword(false)}>
                  Back to passkey
                </button>
              </div>
              {mode === "register" && (
                <p className="text-[13px] text-smoke">
                  With a password you’ll still need to add a passkey to approve purchases.
                </p>
              )}
            </form>
          )}

          <div aria-live="assertive">
            {error && (
              <p id={errId} role="alert" className="mt-6 border-l-2 border-danger pl-3 text-[14px] text-danger">
                {error}
              </p>
            )}
          </div>
        </div>

        <p className="mt-6 text-[14px] text-smoke">
          {c.swap[0]}{" "}
          <Link href={c.swap[2]} className="text-frost underline underline-offset-4 hover:text-ash">
            {c.swap[1]}
          </Link>
        </p>
      </div>
    </main>
  );
}

function nextPath(mode: Mode): string {
  const raw = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("next");
  return safeNext(raw, mode === "register" ? "/onboarding" : "/app");
}
