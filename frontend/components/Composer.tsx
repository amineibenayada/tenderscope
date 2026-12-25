import { ArrowUp, Square } from "lucide-react";
import { useState, type KeyboardEvent } from "react";

import type { Category, QueryOptions, SearchMode } from "@/lib/types";

const MODES: { value: SearchMode; label: string; hint: string }[] = [
  { value: "hybrid_rerank", label: "Hybride et reranker", hint: "Sens, mots exacts, puis relecture par le Cross-Encoder" },
  { value: "hybrid", label: "Hybride", hint: "Sens et mots exacts, sans relecture" },
  { value: "dense", label: "Par le sens", hint: "Recherche vectorielle seule" },
];

interface Props {
  isStreaming: boolean;
  options: QueryOptions;
  onOptions: (options: QueryOptions) => void;
  onSend: (prompt: string) => void;
  onStop: () => void;
}

export function Composer({ isStreaming, options, onOptions, onSend, onStop }: Props) {
  const [draft, setDraft] = useState("");
  const [departement, setDepartement] = useState(options.departement);
  const departementOk = /^(\d{2,3}|2A|2B)?$/.test(departement);
  const canSend = draft.trim().length >= 3 && departementOk && !isStreaming;

  const submit = () => {
    if (!canSend) return;
    onSend(draft);
    setDraft("");
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  const field = "h-9 rounded-md border bg-white px-2 text-sm text-ink";
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className="border-t border-slab-line bg-white px-4 pb-4 pt-3 sm:px-8"
    >
      <div className="mx-auto max-w-3xl">
        <div className="flex items-end gap-2 rounded-xl border-2 border-ink p-2 focus-within:border-petrol">
          <label htmlFor="question" className="sr-only">
            Votre question
          </label>
          <textarea
            id="question"
            rows={2}
            maxLength={2000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ex. : qui cherche une entreprise de nettoyage dans les Landes ?"
            className="max-h-40 min-h-12 flex-1 resize-none bg-transparent px-2 py-1 outline-none placeholder:text-ink-soft focus-visible:outline-none"
          />
          {isStreaming ? (
            <button
              type="button"
              onClick={onStop}
              className="flex h-11 items-center gap-2 rounded-lg bg-alert px-4 font-semibold text-white hover:brightness-90"
            >
              <Square aria-hidden size={14} fill="currentColor" />
              Arrêter
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSend}
              className="flex h-11 items-center gap-2 rounded-lg bg-petrol px-4 font-semibold text-white hover:bg-petrol-dark disabled:bg-slab disabled:text-ink-soft"
            >
              <ArrowUp aria-hidden size={18} />
              Envoyer
            </button>
          )}
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-ink-soft">
          <label className="flex items-center gap-2">
            Recherche
            <select
              value={options.mode}
              onChange={(e) => onOptions({ ...options, mode: e.target.value as SearchMode })}
              title={MODES.find((m) => m.value === options.mode)?.hint}
              className={`${field} border-slab-line`}
            >
              {MODES.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2">
            Département
            <input
              value={departement}
              onChange={(e) => {
                const value = e.target.value.toUpperCase().trim();
                setDepartement(value);
                if (/^(\d{2,3}|2A|2B)?$/.test(value)) onOptions({ ...options, departement: value });
              }}
              maxLength={3}
              placeholder="Tous"
              aria-invalid={!departementOk}
              className={`${field} w-16 ${departementOk ? "border-slab-line" : "border-alert"}`}
            />
          </label>
          <label className="flex items-center gap-2">
            Catégorie
            <select
              value={options.category}
              onChange={(e) => onOptions({ ...options, category: e.target.value as Category | "" })}
              className={`${field} border-slab-line`}
            >
              <option value="">Toutes</option>
              <option value="SERVICES">Services</option>
              <option value="TRAVAUX">Travaux</option>
              <option value="FOURNITURES">Fournitures</option>
            </select>
          </label>
          {!departementOk && <span className="text-alert">Numéro de département attendu, par exemple 75 ou 2A.</span>}
        </div>
      </div>
    </form>
  );
}
