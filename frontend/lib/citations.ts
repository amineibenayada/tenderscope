import type { Citation, Source } from "./types";

/** Regroupe les passages par avis : [1], [2]… désignent des avis, dans l'ordre du classement. */
export function groupSources(citations: Citation[]): Source[] {
  const byDoc = new Map<string, Source>();
  for (const c of citations) {
    const known = byDoc.get(c.document_id);
    if (known) known.passages.push(c);
    else byDoc.set(c.document_id, { number: byDoc.size + 1, documentId: c.document_id, passages: [c] });
  }
  return [...byDoc.values()];
}

export type Segment =
  | { kind: "text"; text: string }
  | { kind: "source"; source: Source }
  /** Référence écrite par le LLM mais absente des sources : signalée, jamais masquée. */
  | { kind: "unverified"; reference: string };

const BRACKET = /\[([^\][]{1,200})\]/g;
const NOTICE_ID = /\b\d{2}-\d{3,7}\b/g;
const NUMBERS = /^\s*\d{1,2}(\s*[,;]\s*\d{1,2})*\s*$/;

/** Découpe le texte et remplace « [Avis BOAMP 26-116311] » ou « [1] » par des références typées. */
export function parseAnswer(text: string, sources: Source[], streaming: boolean): Segment[] {
  // Pendant le streaming, un crochet encore ouvert est retenu jusqu'à sa fermeture.
  const safe = streaming ? text.replace(/\s*\[[^\]]*$/, "") : text;
  const out: Segment[] = [];
  let last = 0;
  for (const m of safe.matchAll(BRACKET)) {
    const inside = m[1] ?? "";
    let refs: Segment[] = [];
    const ids = inside.match(NOTICE_ID);
    if (ids) {
      refs = [...new Set(ids)].map((id) => {
        const source = sources.find((s) => s.documentId === id);
        return source ? { kind: "source", source } : { kind: "unverified", reference: id };
      });
    } else if (NUMBERS.test(inside)) {
      refs = inside.split(/[,;]/).map((n) => {
        const source = sources.find((s) => s.passages.some((p) => p.rank === Number(n)));
        return source ? { kind: "source", source } : { kind: "unverified", reference: n.trim() };
      });
    }
    if (refs.length === 0) continue; // crochets ordinaires : laissés tels quels
    out.push({ kind: "text", text: safe.slice(last, m.index) }, ...refs);
    last = m.index + m[0].length;
  }
  out.push({ kind: "text", text: safe.slice(last) });
  return out.filter((s) => s.kind !== "text" || s.text !== "");
}

export interface Confidence {
  /** Moyenne des similarités cosinus question / passage, sur toutes les sources retrouvées. */
  cosine: number | null;
  /**
   * Même moyenne, limitée aux avis réellement cités ; null si la réponse n'en cite aucun.
   * Le cosinus E5 reste élevé (≈ 0,84) même pour des avis hors sujet : pris seul, il ne prouve rien.
   */
  grounded: number | null;
  /** Moyenne des scores Cross-Encoder. */
  rerank: number | null;
  /** Références de la réponse présentes dans les sources, sur le total. */
  verified: number;
  references: number;
}

const mean = (xs: number[]): number | null => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const isNumber = (x: number | null | undefined): x is number => typeof x === "number";

export function confidence(text: string, citations: Citation[]): Confidence {
  const refs = parseAnswer(text, groupSources(citations), false).filter((s) => s.kind !== "text");
  const cited = new Set(refs.map((r) => (r.kind === "source" ? r.source.documentId : "")));
  return {
    grounded: mean(citations.filter((c) => cited.has(c.document_id)).map((c) => c.score_cosine).filter(isNumber)),
    cosine: mean(citations.map((c) => c.score_cosine).filter(isNumber)),
    rerank: mean(citations.map((c) => c.score_rerank).filter(isNumber)),
    verified: refs.filter((r) => r.kind === "source").length,
    references: refs.length,
  };
}
