"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import type { AgentEvent, CheckoutIntent, Offer, Order, Phase, Product } from "@/lib/contracts";
import { api, errorMessage } from "@/lib/api";

export type ChatItem =
  | { kind: "user"; id: string; text: string }
  | { kind: "agent"; id: string; text: string }
  | { kind: "error"; id: string; text: string }
  | { kind: "thought"; id: string; text: string }
  | { kind: "products"; id: string; products: Product[] }
  | { kind: "offers"; id: string; productId: string; offers: Offer[] }
  | { kind: "guardrail"; id: string; event: Extract<AgentEvent, { type: "guardrail_block" }> }
  | { kind: "order"; id: string; order: Order };

export type ToolCall = Extract<AgentEvent, { type: "tool_call" }>;
export type Frame = Extract<AgentEvent, { type: "browser_frame" }>;

export type AgentState = {
  items: ChatItem[];
  calls: ToolCall[];
  frame: Frame | null;
  phase: Phase | "idle";
  busy: boolean;
  intent: CheckoutIntent | null;
  blockedDomains: string[];
  alert: { kind: "guardrail" | "order"; text: string; at: number } | null;
  stats: { pages: number; blocks: number };
};

const initial: AgentState = {
  items: [],
  calls: [],
  frame: null,
  phase: "idle",
  busy: false,
  intent: null,
  blockedDomains: [],
  alert: null,
  stats: { pages: 0, blocks: 0 },
};

type Action =
  | { type: "user"; text: string }
  | { type: "start" }
  | { type: "end" }
  | { type: "clear_intent" }
  | { type: "fail"; text: string }
  | { type: "event"; e: AgentEvent };

const MAX_ITEMS = 200;
const push = (items: ChatItem[], it: ChatItem) => [...items, it].slice(-MAX_ITEMS);
let localSeq = 0;
const localId = () => `local_${++localSeq}`;

function reducer(s: AgentState, a: Action): AgentState {
  switch (a.type) {
    case "user":
      return { ...s, items: push(s.items, { kind: "user", id: localId(), text: a.text }) };
    case "start":
      return { ...s, busy: true };
    case "end":
      return { ...s, busy: false };
    case "clear_intent":
      return { ...s, intent: null };
    case "fail":
      return { ...s, items: push(s.items, { kind: "error", id: localId(), text: a.text }) };
    case "event": {
      const e = a.e;
      const key = `${e.id}:${e.ts}`;
      switch (e.type) {
        case "session":
          return { ...s, phase: e.phase };
        case "thought":
          return { ...s, items: push(s.items, { kind: "thought", id: key, text: e.text.slice(0, 400) }) };
        case "message":
          return { ...s, items: push(s.items, { kind: "agent", id: key, text: e.text }) };
        case "tool_call": {
          const idx = s.calls.findIndex((c) => c.call_id === e.call_id);
          const calls = idx === -1 ? [...s.calls, e].slice(-100) : s.calls.map((c, i) => (i === idx ? e : c));
          return { ...s, calls };
        }
        case "browser_frame":
          return { ...s, frame: e, stats: { ...s.stats, pages: s.stats.pages + 1 } };
        case "product_results":
          return { ...s, items: push(s.items, { kind: "products", id: key, products: e.products }) };
        case "offers":
          return { ...s, items: push(s.items, { kind: "offers", id: key, productId: e.product_id, offers: e.offers.slice(0, 12) }) };
        case "guardrail_block":
          return {
            ...s,
            items: push(s.items, { kind: "guardrail", id: key, event: e }),
            blockedDomains: [...s.blockedDomains, e.source_domain],
            alert: { kind: "guardrail", text: e.source_domain, at: e.ts },
            stats: { ...s.stats, blocks: s.stats.blocks + 1 },
          };
        case "approval_required":
          return { ...s, intent: e.intent, phase: "checkout" };
        case "order_confirmed":
          return {
            ...s,
            phase: "done",
            items: push(s.items, { kind: "order", id: key, order: e.order }),
            alert: { kind: "order", text: e.order.order_id, at: e.ts },
          };
        case "error":
          return { ...s, items: push(s.items, { kind: "error", id: key, text: e.message }) };
        default:
          return s;
      }
    }
  }
}

/**
 * Estado do console + chamadas SSE reais (POST /chat/sessions/{sid}/messages|select,
 * /approvals/{id}/verify|reject). Nothing here is persisted outside the tab's memory.
 */
export function useAgent() {
  const [state, dispatch] = useReducer(reducer, initial);
  const abortRef = useRef<AbortController | null>(null);
  const sidRef = useRef<string | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const ensureSession = useCallback(async () => {
    if (!sidRef.current) sidRef.current = (await api.createSession()).session_id;
    return sidRef.current;
  }, []);

  const run = useCallback(
    async (call: (onEvent: (e: AgentEvent) => void, signal: AbortSignal) => Promise<void>) => {
      abortRef.current?.abort();
      const ac = new AbortController();
      abortRef.current = ac;
      dispatch({ type: "start" });
      try {
        await call((e) => {
          if (e.type === "session" && e.session_id) sidRef.current = e.session_id;
          dispatch({ type: "event", e });
        }, ac.signal);
      } catch (err) {
        if (!ac.signal.aborted) dispatch({ type: "fail", text: errorMessage(err) });
      } finally {
        if (abortRef.current === ac) dispatch({ type: "end" });
      }
    },
    [],
  );

  const send = useCallback(
    (text: string) => {
      const t = text.trim().slice(0, 2000);
      if (!t) return;
      dispatch({ type: "user", text: t });
      void run(async (onEvent, signal) => api.streamMessage(await ensureSession(), t, onEvent, signal));
    },
    [run, ensureSession],
  );

  const select = useCallback(
    (p: Product) => {
      dispatch({ type: "user", text: `I want the ${p.title} from ${p.store}.` });
      void run(async (onEvent, signal) => api.streamSelect(await ensureSession(), p.id, onEvent, signal));
    },
    [run, ensureSession],
  );

  const compareOffers = useCallback(
    (p: Product) => {
      dispatch({ type: "user", text: `Where is ${p.title} cheapest?` });
      void run(async (onEvent, signal) => api.streamOffers(await ensureSession(), p.id, onEvent, signal));
    },
    [run, ensureSession],
  );

  /** Chamado depois que a passkey assinou o intent: streama a fase de pagamento. */
  const approve = useCallback(
    (intent: CheckoutIntent, assertion: unknown) => {
      dispatch({ type: "clear_intent" });
      void run((onEvent, signal) => api.streamApprove(intent.intent_id, assertion, onEvent, signal));
    },
    [run],
  );

  const reject = useCallback(
    (intent: CheckoutIntent) => {
      dispatch({ type: "clear_intent" });
      dispatch({ type: "user", text: "Cancel this purchase." });
      void run((onEvent, signal) => api.streamReject(intent.intent_id, onEvent, signal));
    },
    [run],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  return { state, send, select, compareOffers, approve, reject, stop };
}
