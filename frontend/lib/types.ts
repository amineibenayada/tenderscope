/** Contrat d'interface avec le backend (app/schemas/chat.py). */

export type SearchMode = "dense" | "hybrid" | "hybrid_rerank";
export type Category = "SERVICES" | "TRAVAUX" | "FOURNITURES";

export interface Citation {
  rank: number;
  chunk_id: string;
  document_id: string;
  score: number;
  objet: string;
  acheteur: string;
  url: string;
  content_snippet: string;
  content: string;
  section: string;
  departements: string[];
  category: string;
  /** Absents du JSON quand ils valent null (exclude_none côté API). */
  date_limite?: string | null;
  score_rerank?: number | null;
  score_cosine?: number | null;
}

/** Union discriminée sur `type` : TypeScript vérifie le traitement de chaque événement SSE. */
export type StreamEvent =
  | { type: "status"; message: string }
  | { type: "sources"; citations: Citation[] }
  | { type: "token"; content: string }
  | {
      type: "done";
      session_id: string;
      total_latency_ms: number;
      ttft_ms?: number;
      timings_ms?: Record<string, number>;
      usage?: Record<string, number>;
    }
  | { type: "error"; message: string };

export interface QueryOptions {
  mode: SearchMode;
  departement: string;
  category: Category | "";
}

export interface Metrics {
  /** Mesurés dans le navigateur : ce que l'utilisateur attend réellement. */
  ttftMs: number | null;
  latencyMs: number;
  /** Détail par étape, mesuré par le backend. */
  timings: Record<string, number>;
  tokensIn: number | null;
  tokensOut: number | null;
}

export type AnswerStatus = "waiting" | "streaming" | "done" | "stopped" | "error";

export interface UserMessage {
  id: string;
  role: "user";
  content: string;
}

export interface AssistantMessage {
  id: string;
  role: "assistant";
  content: string;
  status: AnswerStatus;
  /** Étape en cours (événements `status`), ou explication de l'erreur. */
  note: string;
  citations: Citation[];
  metrics: Metrics | null;
}

export type Message = UserMessage | AssistantMessage;

/** Un avis cité, avec tous ses passages retrouvés. */
export interface Source {
  number: number;
  documentId: string;
  passages: Citation[];
}

export interface Health {
  status: "healthy" | "degraded";
  services: Record<string, boolean>;
  collection_points: number | null;
  llm: string;
}
