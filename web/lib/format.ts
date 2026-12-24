export const brl = (cents: number) =>
  (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

export const shortHash = (h: string, n = 8) => `${h.slice(0, n)}…${h.slice(-4)}`;
