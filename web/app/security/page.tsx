import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { SecurityView } from "@/components/pages/security-view";

export const metadata: Metadata = { title: "Segurança · Agentic Buy" };

export default function SecurityPage() {
  return (
    <RequireAuth>
      <SecurityView />
    </RequireAuth>
  );
}
