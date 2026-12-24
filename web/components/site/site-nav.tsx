"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, LogOut, Menu, X } from "lucide-react";
import { useAuth } from "@/components/auth/auth-provider";
import { MOCK } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Logo } from "./logo";

const LINKS = [
  { href: "/app", label: "Console" },
  { href: "/orders", label: "Pedidos" },
  { href: "/vault", label: "Cofre" },
  { href: "/security", label: "Segurança" },
];

function Announcement() {
  return (
    <div className="bg-lime text-void">
      <div className="wrap flex h-8 items-center gap-3 font-mono text-[11px] uppercase tracking-[0.04em]">
        <span className="truncate">
          {MOCK ? "Demo offline · backend simulado no navegador" : "MVP · checkout só em lojas sandbox · cartão virtual de uso único"}
        </span>
        <Link href="/security" className="ml-auto hidden shrink-0 items-center gap-1 underline-offset-4 hover:underline sm:flex">
          Como protegemos seus dados <ArrowUpRight className="size-3" aria-hidden />
        </Link>
      </div>
    </div>
  );
}

export function SiteNav() {
  const pathname = usePathname();
  const { status, me, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    setOpen(false);
  }

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const authed = status === "authed";

  return (
    <header className="sticky top-0 z-50">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-10 focus:z-[60] focus:bg-frost focus:px-3 focus:py-2 focus:text-void"
      >
        Pular para o conteúdo
      </a>
      <Announcement />
      <nav aria-label="Principal" className="border-b border-hairline bg-void">
        <div className="wrap flex h-14 items-center gap-8">
          <Link href="/" aria-label="Agentic Buy — início" className="shrink-0">
            <Logo />
          </Link>
          <ul className="hidden items-center gap-1 md:flex">
            {LINKS.map((l) => {
              const active = pathname.startsWith(l.href);
              return (
                <li key={l.href}>
                  <Link
                    href={l.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "relative flex h-14 items-center px-3 font-mono text-[11.5px] uppercase tracking-[0.04em] transition-colors",
                      active ? "text-frost" : "text-smoke hover:text-frost",
                    )}
                  >
                    {l.label}
                    {active && <span className="absolute inset-x-3 bottom-0 h-px bg-frost" aria-hidden />}
                  </Link>
                </li>
              );
            })}
          </ul>

          <div className="ml-auto hidden items-center gap-3 md:flex">
            {authed ? (
              <>
                <span className="max-w-[220px] truncate font-mono text-[11px] tracking-[0.04em] text-slate" title={me?.email}>
                  {me?.email}
                </span>
                <button type="button" onClick={() => void logout()} className="btn btn-sm btn-ghost">
                  <LogOut className="size-3.5" aria-hidden /> Sair
                </button>
              </>
            ) : status === "anon" || status === "offline" ? (
              <>
                <Link href="/login" className="btn btn-sm btn-ghost">
                  Entrar
                </Link>
                <Link href="/register" className="btn btn-sm btn-outline">
                  Criar conta
                </Link>
              </>
            ) : (
              <span className="h-8 w-32 animate-pulse bg-graphite" aria-hidden />
            )}
          </div>

          <button
            type="button"
            className="btn btn-sm btn-outline ml-auto md:hidden"
            aria-expanded={open}
            aria-controls="menu-mobile"
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X className="size-4" aria-hidden /> : <Menu className="size-4" aria-hidden />}
            Menu
          </button>
        </div>

        {open && (
          <div id="menu-mobile" className="border-t border-hairline bg-void md:hidden">
            <ul className="wrap divide-y divide-hairline">
              {LINKS.map((l) => (
                <li key={l.href}>
                  <Link
                    href={l.href}
                    aria-current={pathname.startsWith(l.href) ? "page" : undefined}
                    className="flex h-12 items-center justify-between font-mono text-[12px] uppercase tracking-[0.04em] text-ash aria-[current=page]:text-frost"
                  >
                    {l.label}
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </Link>
                </li>
              ))}
              <li className="flex items-center gap-3 py-4">
                {authed ? (
                  <>
                    <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-slate">{me?.email}</span>
                    <button type="button" onClick={() => void logout()} className="btn btn-sm btn-outline">
                      Sair
                    </button>
                  </>
                ) : (
                  <>
                    <Link href="/login" className="btn btn-sm btn-outline flex-1">
                      Entrar
                    </Link>
                    <Link href="/register" className="btn btn-sm btn-frost flex-1">
                      Criar conta
                    </Link>
                  </>
                )}
              </li>
            </ul>
          </div>
        )}
      </nav>
    </header>
  );
}
