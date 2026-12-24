"use client";

import { useState } from "react";
import { Activity, X } from "lucide-react";
import { ActivityTimeline } from "./activity-timeline";
import { ApprovalSheet } from "./approval-sheet";
import { BrowserView } from "./browser-view";
import { Chat } from "./chat";
import { useAgent } from "./use-agent";

/**
 * The Shop page: one large conversation. What the agent is doing behind the scenes (isolated browser, step log)
 * stays one click away in the Activity panel instead of competing with the chat.
 */
export function AgentConsole() {
  const { state, send, select, compareOffers, approve, reject, stop } = useAgent();
  const [showActivity, setShowActivity] = useState(false);

  return (
    <main className="wrap flex flex-1 flex-col py-4 lg:h-[calc(100svh-88px)] lg:min-h-[560px] lg:flex-none">
      <div
        className={`grid min-h-0 flex-1 gap-2 lg:grid-rows-[minmax(0,1fr)] ${
          showActivity ? "lg:grid-cols-[minmax(0,1fr)_380px]" : "lg:grid-cols-[minmax(0,1fr)]"
        }`}
      >
        <div className="flex min-h-[78svh] min-w-0 flex-col lg:min-h-0">
          <Chat
            state={state}
            onSend={send}
            onSelect={select}
            onCompare={compareOffers}
            onStop={stop}
            activityToggle={
              <button
                type="button"
                data-testid="activity-toggle"
                onClick={() => setShowActivity((v) => !v)}
                aria-expanded={showActivity}
                aria-controls="agent-activity"
                className="inline-flex items-center gap-2 text-[12px] text-smoke transition-colors hover:text-frost"
              >
                <Activity className={`size-3.5 ${state.busy ? "animate-pulse text-frost" : ""}`} aria-hidden />
                {showActivity ? "Hide activity" : "Activity"}
                {state.stats.blocks > 0 && (
                  <span className="rounded-full bg-danger/15 px-1.5 font-mono text-[10px] text-danger" title="Stores blocked for safety">
                    {state.stats.blocks}
                  </span>
                )}
              </button>
            }
          />
        </div>
        {showActivity && (
          <aside id="agent-activity" className="flex min-h-0 min-w-0 flex-col gap-2" aria-label="What the agent is doing">
            <div className="flex items-center justify-between px-1 lg:hidden">
              <span className="eyebrow">Activity</span>
              <button type="button" onClick={() => setShowActivity(false)} aria-label="Close activity" className="text-slate hover:text-frost">
                <X className="size-4" />
              </button>
            </div>
            <BrowserView frame={state.frame} busy={state.busy} blockedDomains={state.blockedDomains} />
            <div className="flex min-h-[260px] flex-1 flex-col lg:min-h-0">
              <ActivityTimeline calls={state.calls} />
            </div>
          </aside>
        )}
      </div>

      <ApprovalSheet intent={state.intent} onApproved={approve} onReject={reject} />
    </main>
  );
}
