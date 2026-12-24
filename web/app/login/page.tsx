import type { Metadata } from "next";
import { AuthForm } from "@/components/auth/auth-form";

export const metadata: Metadata = { title: "Entrar · Agentic Buy" };

export default function LoginPage() {
  return <AuthForm mode="login" />;
}
