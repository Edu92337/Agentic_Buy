import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { AgentConsole } from "@/components/agent/agent-console";

export const metadata: Metadata = { title: "Shop · Agentic Buy" };

export default function ShopPage() {
  return (
    <RequireAuth>
      <AgentConsole />
    </RequireAuth>
  );
}
