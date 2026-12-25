import { Check, Copy, ExternalLink, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { deadline, percent, score } from "@/lib/format";
import type { Citation, Source } from "@/lib/types";

interface Props {
  source: Source | null;
  onClose: () => void;
}

/** Volet latéral : l'avis cité, et le texte exact des passages transmis au LLM. */
export function SourceDrawer({ source, onClose }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  // <dialog> natif : focus piégé, touche Échap et retour du focus sont gérés par le navigateur.
  useEffect(() => {
    const dialog = dialogRef.current;
    if (source && dialog && !dialog.open) dialog.showModal();
    if (!source && dialog?.open) dialog.close();
  }, [source]);

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      aria-labelledby="drawer-title"
      className="m-0 ml-auto h-dvh max-h-none w-full max-w-xl bg-white text-ink shadow-2xl backdrop:bg-ink/30 drawer-in"
    >
      {source && <DrawerContent key={source.documentId} source={source} onClose={onClose} />}
    </dialog>
  );
}

function DrawerContent({ source, onClose }: { source: Source; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const notice = source.passages[0];
  if (!notice) return null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(
        `Avis BOAMP ${source.documentId}, ${notice.objet}, ${notice.acheteur}. ${notice.url}`,
      );
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const facts: [string, string][] = [
    ["Acheteur", notice.acheteur || "non précisé"],
    ["Date limite", deadline(notice.date_limite)],
    ["Département", notice.departements.join(", ") || "non précisé"],
    ["Catégorie", notice.category ? notice.category.charAt(0) + notice.category.slice(1).toLowerCase() : "non précisée"],
  ];

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-start gap-3 border-b border-slab-line px-6 py-5">
        <span className="mt-0.5 rounded-sm bg-marker px-2 text-lg font-bold tabular-nums">{source.number}</span>
        <div className="min-w-0 flex-1">
          <p className="text-sm text-ink-soft">Avis BOAMP {source.documentId}</p>
          <h2 id="drawer-title" className="font-display text-xl font-semibold leading-snug">
            {notice.objet}
          </h2>
        </div>
        <button type="button" onClick={onClose} aria-label="Fermer le volet" className="-mr-2 rounded-md p-2 hover:bg-slab">
          <X aria-hidden size={20} />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          {facts.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-ink-soft">{label}</dt>
              <dd className="font-medium">{value}</dd>
            </div>
          ))}
        </dl>

        <p className="mt-3 text-sm text-ink-soft">Avant de répondre au marché, confirmez la date limite sur l&apos;avis officiel.</p>

        <h3 className="mt-7 font-display text-lg font-semibold">
          {source.passages.length > 1 ? `${source.passages.length} passages utilisés` : "Passage utilisé"}
        </h3>
        <ol className="mt-3 space-y-6">
          {source.passages.map((p) => (
            <Passage key={p.chunk_id} passage={p} />
          ))}
        </ol>
      </div>

      <footer className="flex flex-wrap gap-2 border-t border-slab-line px-6 py-4">
        <button
          type="button"
          onClick={copy}
          className="flex h-10 items-center gap-2 rounded-lg bg-petrol px-4 text-sm font-semibold text-white hover:bg-petrol-dark"
        >
          {copied ? <Check aria-hidden size={16} /> : <Copy aria-hidden size={16} />}
          <span aria-live="polite">{copied ? "Référence copiée" : "Copier la référence"}</span>
        </button>
        {notice.url.startsWith("https://") && (
          <a
            href={notice.url}
            target="_blank"
            rel="noreferrer"
            className="flex h-10 items-center gap-2 rounded-lg border border-slab-line px-4 text-sm font-semibold hover:bg-slab"
          >
            <ExternalLink aria-hidden size={16} />
            Voir l&apos;avis officiel
          </a>
        )}
      </footer>
    </div>
  );
}

function Passage({ passage: p }: { passage: Citation }) {
  const rerank = p.score_rerank ?? null;
  return (
    <li>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
        <span className="font-semibold">{p.section || "Extrait"}</span>
        <span className="text-ink-soft">{p.chunk_id}</span>
      </div>
      {rerank === null ? (
        <p className="mt-1 text-sm text-ink-soft">Non classé par le Cross-Encoder. Similarité : {percent(p.score_cosine ?? null)}</p>
      ) : (
        <div className="mt-1.5 flex items-center gap-3 text-sm">
          <span className="text-ink-soft">Score Cross-Encoder</span>
          <span className="h-2 flex-1 overflow-hidden rounded-full bg-slab" aria-hidden>
            <span className="block h-full rounded-full bg-petrol" style={{ width: `${Math.max(1, rerank * 100)}%` }} />
          </span>
          <span className="font-semibold tabular-nums">{score(rerank)}</span>
          <span className="text-ink-soft">Similarité {percent(p.score_cosine ?? null)}</span>
        </div>
      )}
      <blockquote className="mt-2 whitespace-pre-wrap break-words border-l-4 border-marker bg-slab px-4 py-3 text-sm leading-relaxed">
        {p.content}
      </blockquote>
    </li>
  );
}
