import { Fragment, type ReactNode } from "react";

import { parseAnswer } from "@/lib/citations";
import type { Source } from "@/lib/types";

interface Props {
  text: string;
  sources: Source[];
  streaming: boolean;
  onOpenSource: (source: Source) => void;
}

/** Texte de la réponse : gras, listes, et pastilles de source cliquables. */
export function AnswerText({ text, sources, streaming, onOpenSource }: Props) {
  const inline = (line: string, last: boolean): ReactNode =>
    parseAnswer(line, sources, streaming && last).map((s, i) => {
      if (s.kind === "source") {
        return (
          <button
            key={i}
            type="button"
            onClick={() => onOpenSource(s.source)}
            aria-label={`Ouvrir la source ${s.source.number}, avis ${s.source.documentId}`}
            title={`Avis ${s.source.documentId}`}
            className="mx-0.5 rounded-sm bg-marker px-1.5 align-baseline text-[0.8em] font-bold tabular-nums hover:bg-marker-deep"
          >
            {s.source.number}
          </button>
        );
      }
      if (s.kind === "unverified") {
        return (
          <span key={i} className="mx-0.5 rounded-sm bg-alert-tint px-1.5 text-[0.8em] font-semibold text-alert">
            {s.reference} : absent des sources
          </span>
        );
      }
      return s.text
        .split(/\*\*(.+?)\*\*/g)
        .map((part, j) => (j % 2 ? <strong key={`${i}-${j}`}>{part}</strong> : <Fragment key={`${i}-${j}`}>{part}</Fragment>));
    });

  const lines = text.split("\n").filter((l) => l.trim());
  return (
    <div className="max-w-[68ch] space-y-3 text-[1.0625rem] leading-relaxed">
      {lines.map((line, i) => {
        const last = i === lines.length - 1;
        const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
        return (
          <p key={i} className={bullet ? "relative pl-5 before:absolute before:left-1 before:content-['•']" : undefined}>
            {inline(bullet?.[1] ?? line, last)}
            {streaming && last && (
              <span aria-hidden className="ml-0.5 inline-block h-[1.1em] w-[3px] animate-pulse bg-petrol align-text-bottom" />
            )}
          </p>
        );
      })}
    </div>
  );
}
