"use client";

import { SquarePen } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { AnalyticsDashboard } from "@/components/AnalyticsDashboard";
import { ChatWindow } from "@/components/ChatWindow";
import { Composer } from "@/components/Composer";
import { HealthBadge } from "@/components/HealthBadge";
import { SourceDrawer } from "@/components/SourceDrawer";
import { useChatStream } from "@/hooks/useChatStream";
import { useHealth } from "@/hooks/useHealth";
import type { AssistantMessage, QueryOptions, Source } from "@/lib/types";

export default function Home() {
  const { messages, isStreaming, send, stop, reset } = useChatStream();
  const health = useHealth();
  const [options, setOptions] = useState<QueryOptions>({ mode: "hybrid_rerank", departement: "", category: "" });
  const [source, setSource] = useState<Source | null>(null);

  const closeDrawer = useCallback(() => setSource(null), []);
  const answers = useMemo(() => messages.filter((m): m is AssistantMessage => m.role === "assistant"), [messages]);

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-4 border-b border-slab-line px-4 py-3 sm:px-8">
        <span className="font-display text-xl font-bold tracking-tight">
          <span className="marker px-1">Tender</span>Scope
        </span>
        <div className="hidden sm:block">
          <HealthBadge health={health} />
        </div>
        {messages.length > 0 && (
          <button
            type="button"
            onClick={reset}
            className="ml-auto flex h-9 items-center gap-2 rounded-lg border border-slab-line px-3 text-sm font-semibold hover:bg-slab"
          >
            <SquarePen aria-hidden size={16} />
            Nouvelle recherche
          </button>
        )}
      </header>

      <div className="flex min-h-0 flex-1">
        <main className="flex min-w-0 flex-1 flex-col">
          <ChatWindow messages={messages} onAsk={(q) => send(q, options)} onOpenSource={setSource} />
          <Composer
            isStreaming={isStreaming}
            options={options}
            onOptions={setOptions}
            onSend={(q) => send(q, options)}
            onStop={stop}
          />
        </main>
        <aside className="hidden w-80 shrink-0 overflow-y-auto bg-slab px-6 py-6 lg:block">
          <h2 className="mb-5 font-display text-lg font-semibold">Mesures</h2>
          <AnalyticsDashboard answers={answers} />
        </aside>
      </div>

      <SourceDrawer source={source} onClose={closeDrawer} />
    </div>
  );
}
