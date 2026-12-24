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
 * CSP com nonce por requisição (proxy.ts) exige renderização dinâmica: o shell estático do
 * Partial Prerendering não teria o nonce nos <script>. Por isso o layout raiz aguarda a
 * conexão e declara `instant = false` (rota bloqueante, sem shell pré-renderizado).
 */
export const instant = false;

export const metadata: Metadata = {
  title: "Agentic Buy — compre em qualquer loja conversando",
  description:
    "Um agente que encontra, compara e compra por você, com cartão virtual de uso único e dados sensíveis isolados num cofre.",
  referrer: "no-referrer",
};

export const viewport: Viewport = {
  themeColor: "#000000",
  colorScheme: "dark",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  await connection();
  return (
    <html lang="pt-BR" className={`dark ${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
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
