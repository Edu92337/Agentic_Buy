import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { OnboardingView } from "@/components/pages/onboarding-view";

export const metadata: Metadata = { title: "Configurar conta · Agentic Buy" };

export default function OnboardingPage() {
  return (
    <RequireAuth>
      <OnboardingView />
    </RequireAuth>
  );
}
