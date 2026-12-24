import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { connection } from "next/server";
import { AuthProvider } from "@/components/auth/auth-provider";
import { SiteNav } from "@/components/site/site-nav";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

/**
 * A per-request nonce CSP (proxy.ts) requires dynamic rendering: the static
 * Partial Prerendering shell would lack the nonce on <script>. So the root layout awaits the
 * connection and declares `instant = false` (blocking route, no prerendered shell).
 */
export const instant = false;

export const metadata: Metadata = {
  title: "Agentic Buy — shop any store by chatting",
  description:
    "An agent that finds, compares and buys for you, with a single-use virtual card and sensitive data sealed in a vault.",
  referrer: "no-referrer",
};

export const viewport: Viewport = {
  themeColor: "#000000",
  colorScheme: "dark",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  await connection();
  return (
    <html lang="en" className={`dark ${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="relative flex min-h-full flex-col bg-void">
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
