import { useEffect, useRef } from "react";

import type { Message, Source } from "@/lib/types";

import { MessageItem } from "./MessageItem";

const EXAMPLES = [
  "À quoi correspond la référence 27SRP03 et quelle est sa date limite ?",
  "Quelle surface de bureaux la CCI des Landes fait-elle nettoyer à Mont-de-Marsan et à Dax ?",
  "Quel département lance des études sur les chutes de blocs et les talus instables ?",
  "Quelle ville du Pays basque commande des repas en liaison froide pour ses restaurants scolaires ?",
];

interface Props {
  messages: Message[];
  onAsk: (question: string) => void;
  onOpenSource: (source: Source) => void;
}

export function ChatWindow({ messages, onAsk, onOpenSource }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickRef = useRef(true);

  // Suit la réponse, sauf si l'utilisateur est remonté pour relire.
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current) el.scrollTop = el.scrollHeight;
  }, [messages]);

  return (
    <div
      ref={scrollRef}
      onScroll={(e) => {
        const el = e.currentTarget;
        stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
      }}
      className="min-h-0 flex-1 overflow-y-auto px-4 sm:px-8"
    >
      {messages.length === 0 ? (
        <div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center py-10">
          <h1 className="font-display text-4xl font-bold leading-[1.08] tracking-tight sm:text-5xl">
            Quel marché public
            <br />
            cherchez-vous ?
          </h1>
          <p className="mt-4 max-w-[56ch] text-lg text-ink-soft">
            Posez la question avec vos mots. Chaque réponse renvoie à l&apos;avis officiel du BOAMP, <span className="marker text-ink">surligné en jaune</span>.
          </p>
          <ul className="mt-8 border-t border-slab-line">
            {EXAMPLES.map((q) => (
              <li key={q} className="border-b border-slab-line">
                <button
                  type="button"
                  onClick={() => onAsk(q)}
                  className="w-full py-3 text-left font-medium text-petrol hover:bg-petrol-tint hover:text-petrol-dark"
                >
                  {q}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="mx-auto max-w-3xl space-y-8 py-8">
          {messages.map((m) => (
            <MessageItem key={m.id} message={m} onOpenSource={onOpenSource} />
          ))}
        </div>
      )}
    </div>
  );
}
