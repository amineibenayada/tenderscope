import type { Health, QueryOptions } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/** Erreur dont le message peut être affiché tel quel à l'utilisateur. */
export class ApiError extends Error {}

export function buildBody(prompt: string, sessionId: string, o: QueryOptions): string {
  const filters = {
    ...(o.departement ? { departement: o.departement } : {}),
    ...(o.category ? { category: o.category } : {}),
  };
  return JSON.stringify({
    prompt,
    session_id: sessionId,
    mode: o.mode,
    ...(Object.keys(filters).length ? { filters } : {}),
  });
}

/** Traduit une réponse HTTP en erreur lisible (422 : détail Pydantic renvoyé par l'API). */
export async function toApiError(res: Response): Promise<ApiError> {
  if (res.status === 422) {
    const body: unknown = await res.json().catch(() => null);
    const fields =
      body && typeof body === "object" && "detail" in body && Array.isArray(body.detail)
        ? body.detail
            .map((d: unknown) => (d && typeof d === "object" && "champ" in d ? String(d.champ) : ""))
            .filter(Boolean)
        : [];
    return new ApiError(
      `Question refusée par l'API (422)${fields.length ? `, champ à corriger : ${fields.join(", ")}` : ""}.`,
    );
  }
  return new ApiError(`L'API a répondu avec une erreur ${res.status}. Relancez la question.`);
}

export async function fetchHealth(signal: AbortSignal): Promise<Health> {
  const res = await fetch(`${API_URL}/health`, { signal, cache: "no-store" });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as Health;
}
