import { CircleStop, LoaderCircle, TriangleAlert } from "lucide-react";
import { memo, useMemo } from "react";

import { confidence, groupSources } from "@/lib/citations";
import { ms, percent } from "@/lib/format";
import type { AssistantMessage, Message, Source } from "@/lib/types";

import { AnswerText } from "./AnswerText";

interface Props {
  message: Message;
  onOpenSource: (source: Source) => void;
}

/** memo : pendant le streaming, seul le message en cours est redessiné. */
export const MessageItem = memo(function MessageItem({ message, onOpenSource }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[60ch] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-petrol px-4 py-2.5 text-white">
          {message.content}
        </p>
      </div>
    );
  }
  return <Answer message={message} onOpenSource={onOpenSource} />;
});

function Answer({ message, onOpenSource }: { message: AssistantMessage; onOpenSource: Props["onOpenSource"] }) {
  const { status, content, citations, metrics, note } = message;
  const sources = useMemo(() => groupSources(citations), [citations]);
  const busy = status === "waiting" || status === "streaming";

  return (
    <article aria-busy={busy} className="space-y-4">
      {status === "waiting" && (
        <p role="status" className="flex items-center gap-2 text-ink-soft">
          <LoaderCircle aria-hidden size={18} className="animate-spin text-petrol" />
          {note}
        </p>
      )}

      {content && (
        <AnswerText text={content} sources={sources} streaming={status === "streaming"} onOpenSource={onOpenSource} />
      )}

      {status === "stopped" && (
        <p role="status" className="flex items-center gap-2 text-sm text-ink-soft">
          <CircleStop aria-hidden size={16} />
          Génération arrêtée. La connexion au serveur est fermée.
        </p>
      )}

      {status === "error" && (
        <p role="alert" className="flex max-w-[68ch] items-start gap-2 rounded-md bg-alert-tint px-3 py-2.5 text-alert">
          <TriangleAlert aria-hidden size={18} className="mt-0.5 shrink-0" />
          {note}
        </p>
      )}

      {sources.length > 0 && (
        <ul aria-label="Sources" className="flex max-w-[76ch] flex-col">
          {sources.map((s) => (
            <li key={s.documentId}>
              <button
                type="button"
                onClick={() => onOpenSource(s)}
                className="group flex w-full items-baseline gap-2.5 rounded-sm py-1 text-left text-sm"
              >
                <span className="min-w-6 rounded-sm bg-marker px-1.5 text-center font-bold tabular-nums group-hover:bg-marker-deep">
                  {s.number}
                </span>
                <span className="min-w-0 flex-1 truncate group-hover:underline">{s.passages[0]?.objet}</span>
                <span className="hidden shrink-0 text-ink-soft sm:inline">{s.documentId}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {metrics && <MetricsLine message={message} />}
    </article>
  );
}

function MetricsLine({ message }: { message: AssistantMessage }) {
  const conf = confidence(message.content, message.citations);
  const items: [string, string][] = [
    ["Premier mot (TTFT)", ms(message.metrics?.ttftMs)],
    ["Latence totale", ms(message.metrics?.latencyMs)],
    ["Similarité moyenne", percent(conf.cosine)],
  ];
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-1 border-t border-slab-line pt-2 text-sm text-ink-soft">
      {items.map(([label, value]) => (
        <div key={label} className="flex gap-1.5">
          <dt>{label}</dt>
          <dd className="font-semibold tabular-nums text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
