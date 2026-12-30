import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { connection } from "next/server";
import { AuthProvider } from "@/components/auth/auth-provider";
import { SiteNav } from "@/components/site/site-nav";
import "./globals.css";

// Self-hosted (OFL): no request to a font service at build time or at runtime.
const saira = localFont({ src: "./fonts/saira.woff2", variable: "--font-saira", weight: "100 900", declarations: [{ prop: "font-stretch", value: "50% 125%" }] });
const hanken = localFont({ src: "./fonts/hanken-grotesk.woff2", variable: "--font-hanken", weight: "100 900" });

/**
 * A per-request nonce CSP (proxy.ts) requires dynamic rendering: the static
 * Partial Prerendering shell would lack the nonce on <script>. So the root layout awaits the
 * connection and declares `instant = false` (blocking route, no prerendered shell).
 */
export const instant = false;

export const metadata: Metadata = {
  title: "Agentic Buy: shop any store by chatting",
  description:
    "An agent that finds, compares and buys for you, with a single-use virtual card and sensitive data sealed in a vault.",
  referrer: "no-referrer",
};

export const viewport: Viewport = {
  themeColor: "#07172b",
  colorScheme: "dark",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  await connection();
  return (
    // Browser extensions add attributes to <html> before React loads. This ignores them on this tag only.
    <html lang="en" suppressHydrationWarning className={`dark ${saira.variable} ${hanken.variable} h-full antialiased`}>
      <body className="relative flex min-h-full flex-col bg-ground">
        <AuthProvider>
          <SiteNav />
          <div id="conteudo" tabIndex={-1} className="flex flex-1 flex-col outline-none">
            {children}
          </div>
        </AuthProvider>
      </body>
    </html>
  );
}
