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
  { href: "/app", label: "Shop" },
  { href: "/orders", label: "Orders" },
  { href: "/vault", label: "Vault" },
  { href: "/security", label: "Security" },
];

function Announcement() {
  return (
    <div className="bg-sunken text-soft">
      <div className="wrap flex h-8 items-center gap-3 text-xs">
        <span className="truncate">
          {MOCK ? "Offline demo: the backend is simulated in your browser" : "Demo: checkout works only in sandbox stores"}
        </span>
        <Link href="/security" className="ml-auto hidden shrink-0 items-center gap-1 underline-offset-4 hover:underline sm:flex">
          How we protect your data <ArrowUpRight className="size-3" aria-hidden />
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
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-10 focus:z-[60] focus:bg-strong focus:px-3 focus:py-2 focus:text-ground"
      >
        Skip to content
      </a>
      <Announcement />
      <nav aria-label="Main" className="border-b border-line bg-ground">
        <div className="wrap flex h-14 items-center gap-8">
          <Link href="/" aria-label="Agentic Buy — home" className="shrink-0">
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
                      "relative flex h-14 items-center px-3 text-sm font-medium transition-colors",
                      active ? "text-strong" : "text-soft hover:text-strong",
                    )}
                  >
                    {l.label}
                    {active && <span className="absolute inset-x-3 bottom-0 h-0.5 rounded-full bg-action" aria-hidden />}
                  </Link>
                </li>
              );
            })}
          </ul>

          <div className="ml-auto hidden items-center gap-3 md:flex">
            {authed ? (
              <>
                <span className="max-w-[220px] truncate text-sm text-quiet" title={me?.email}>
                  {me?.email}
                </span>
                <button type="button" onClick={() => void logout()} className="btn btn-sm btn-ghost">
                  <LogOut className="size-3.5" aria-hidden /> Sign out
                </button>
              </>
            ) : status === "anon" || status === "offline" ? (
              <>
                <Link href="/login" className="btn btn-sm btn-ghost">
                  Sign in
                </Link>
                <Link href="/register" className="btn btn-sm btn-outline">
                  Create account
                </Link>
              </>
            ) : (
              <span className="h-8 w-32 animate-pulse bg-surface" aria-hidden />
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
          <div id="menu-mobile" className="border-t border-line bg-ground md:hidden">
            <ul className="wrap divide-y divide-line">
              {LINKS.map((l) => (
                <li key={l.href}>
                  <Link
                    href={l.href}
                    aria-current={pathname.startsWith(l.href) ? "page" : undefined}
                    className="flex h-12 items-center justify-between text-base text-copy aria-[current=page]:text-strong"
                  >
                    {l.label}
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </Link>
                </li>
              ))}
              <li className="flex items-center gap-3 py-4">
                {authed ? (
                  <>
                    <span className="min-w-0 flex-1 truncate font-mono text-xs text-quiet">{me?.email}</span>
                    <button type="button" onClick={() => void logout()} className="btn btn-sm btn-outline">
                      Sign out
                    </button>
                  </>
                ) : (
                  <>
                    <Link href="/login" className="btn btn-sm btn-outline flex-1">
                      Sign in
                    </Link>
                    <Link href="/register" className="btn btn-sm btn-solid flex-1">
                      Create account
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
