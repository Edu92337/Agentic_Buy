import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { AgentConsole } from "@/components/agent/agent-console";

export const metadata: Metadata = { title: "Console · Agentic Buy" };

export default function ConsolePage() {
  return (
    <RequireAuth>
      <AgentConsole />
    </RequireAuth>
  );
}
