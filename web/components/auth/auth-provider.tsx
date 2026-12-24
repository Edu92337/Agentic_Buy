"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import type { Me } from "@/lib/contracts";

type Status = "loading" | "authed" | "anon" | "offline";

type AuthCtx = {
  status: Status;
  me: Me | null;
  refresh: () => Promise<Me | null>;
  logout: () => Promise<void>;
};

const Ctx = createContext<AuthCtx | null>(null);

/**
 * Sessão do usuário. A fonte da verdade é o cookie HttpOnly `ab_session` (o JS não o lê);
 * aqui só guardamos em memória o resultado de GET /me (id e e-mail).
 */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const router = useRouter();

  const refresh = useCallback(async () => {
    try {
      const m = await api.me();
      setMe(m);
      setStatus("authed");
      return m;
    } catch (e) {
      setMe(null);
      setStatus(e instanceof ApiError && (e.status === 401 || e.status === 403) ? "anon" : "offline");
      return null;
    }
  }, []);

  useEffect(() => {
    let alive = true;
    api
      .me()
      .then((m) => {
        if (!alive) return;
        setMe(m);
        setStatus("authed");
      })
      .catch((e: unknown) => {
        if (!alive) return;
        setStatus(e instanceof ApiError && (e.status === 401 || e.status === 403) ? "anon" : "offline");
      });
    return () => {
      alive = false;
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setMe(null);
      setStatus("anon");
      router.replace("/login");
      router.refresh();
    }
  }, [router]);

  const value = useMemo(() => ({ status, me, refresh, logout }), [status, me, refresh, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth fora do AuthProvider");
  return v;
}

/** Protege páginas do app: sem sessão → /login?next=…; API fora do ar → estado de erro. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { status, refresh } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "anon") router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [status, router, pathname]);

  if (status === "authed") return <>{children}</>;

  if (status === "offline") {
    return (
      <main className="wrap flex flex-1 flex-col justify-center py-20" role="alert">
        <p className="eyebrow">API indisponível</p>
        <h1 className="title mt-3 max-w-xl text-4xl">Não consegui falar com o backend.</h1>
        <p className="mt-4 max-w-xl text-smoke">
          Verifique se a API está rodando em 127.0.0.1:8000 ou rode a demo offline com <code className="font-mono text-ash">NEXT_PUBLIC_MOCK=1</code>.
        </p>
        <div className="mt-8">
          <button type="button" className="btn btn-outline" onClick={() => void refresh()}>
            Tentar de novo
          </button>
        </div>
      </main>
    );
  }

  return (
    <main className="wrap flex flex-1 flex-col py-20" aria-busy="true">
      <p className="eyebrow" role="status">
        Verificando sessão…
      </p>
      <div className="mt-6 h-10 w-72 animate-pulse bg-graphite" />
      <div className="mt-4 h-4 w-96 max-w-full animate-pulse bg-graphite" />
    </main>
  );
}
