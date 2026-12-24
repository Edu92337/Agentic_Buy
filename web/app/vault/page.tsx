import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { VaultView } from "@/components/pages/vault-view";

export const metadata: Metadata = { title: "Cofre · Agentic Buy" };

export default function VaultPage() {
  return (
    <RequireAuth>
      <VaultView />
    </RequireAuth>
  );
}
