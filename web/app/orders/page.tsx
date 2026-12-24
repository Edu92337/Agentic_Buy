import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/auth-provider";
import { OrdersView } from "@/components/pages/orders-view";

export const metadata: Metadata = { title: "Pedidos · Agentic Buy" };

export default function OrdersPage() {
  return (
    <RequireAuth>
      <OrdersView />
    </RequireAuth>
  );
}
