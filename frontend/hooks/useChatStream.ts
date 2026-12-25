"use client";

import { EventStreamContentType, fetchEventSource } from "@microsoft/fetch-event-source";
import { useCallback, useEffect, useRef, useState } from "react";

import { API_URL, ApiError, buildBody, toApiError } from "@/lib/api";
import type { AssistantMessage, Message, QueryOptions, StreamEvent } from "@/lib/types";

/** Constante de temps de l'affichage : 95 % du texte en attente est visible après trois fois cette durée. */
const REVEAL_MS = 120;

interface ChatStream {
  messages: Message[];
  isStreaming: boolean;
  send: (prompt: string, options: QueryOptions) => void;
  stop: () => void;
  reset: () => void;
}

/**
 * Client SSE du chat.
 *
 * - POST + SSE : `EventSource` natif ne sait faire que des GET, d'où fetch-event-source.
 * - Buffer : les tokens s'accumulent dans une ref (aucun rendu) et sont affichés une fois par image
 *   (requestAnimationFrame). Le nombre de rendus ne dépend donc pas du nombre de tokens. La part
 *   affichée dépend du temps écoulé, pas du nombre d'images : Chrome les espace dans une fenêtre masquée.
 * - Annulation : `stop()` déclenche l'AbortController, qui ferme la connexion TCP. Le backend le
 *   détecte (request.is_disconnected) et arrête la génération.
 */
export function useChatStream(): ChatStream {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);

  const controllerRef = useRef<AbortController | null>(null);
  const bufferRef = useRef("");
  const frameRef = useRef<number | null>(null);
  const sessionRef = useRef<string | null>(null);

  const cancelFrame = useCallback(() => {
    if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
    frameRef.current = null;
  }, []);

  // Ne remplace que le message concerné : les autres gardent leur référence, donc React.memo les ignore.
  const patch = useCallback((id: string, change: (m: AssistantMessage) => Partial<AssistantMessage>) => {
    setMessages((all) => all.map((m) => (m.id === id && m.role === "assistant" ? { ...m, ...change(m) } : m)));
  }, []);

  const stop = useCallback(() => controllerRef.current?.abort(), []);

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      cancelFrame();
    },
    [cancelFrame],
  );

  const send = useCallback(
    (rawPrompt: string, options: QueryOptions) => {
      const prompt = rawPrompt.trim();
      if (!prompt || controllerRef.current) return;

      const controller = new AbortController();
      controllerRef.current = controller;
      sessionRef.current ??= crypto.randomUUID();
      bufferRef.current = "";

      const id = crypto.randomUUID();
      const startedAt = performance.now();
      let ttftMs: number | null = null;
      let lastFrame = 0;
      let ending: Partial<AssistantMessage> | null = null;

      setIsStreaming(true);
      setMessages((all) => [
        ...all,
        { id: crypto.randomUUID(), role: "user", content: prompt },
        { id, role: "assistant", content: "", status: "waiting", note: "Envoi de la question…", citations: [], metrics: null },
      ]);

      const finish = (change: Partial<AssistantMessage>) => {
        cancelFrame();
        bufferRef.current = "";
        controllerRef.current = null;
        patch(id, () => change);
        setIsStreaming(false);
      };

      /** Une image : affiche une part du buffer, puis se replanifie tant qu'il en reste. */
      const flush = () => {
        frameRef.current = null;
        const pending = bufferRef.current;
        if (pending) {
          const now = performance.now();
          const elapsed = lastFrame ? now - lastFrame : 16;
          lastFrame = now;
          const share = document.hidden ? 1 : 1 - Math.exp(-elapsed / REVEAL_MS);
          const size = Math.max(2, Math.ceil(pending.length * share));
          bufferRef.current = pending.slice(size);
          patch(id, (m) => ({ content: m.content + pending.slice(0, size), status: "streaming" }));
        }
        if (!bufferRef.current) lastFrame = 0;
        if (bufferRef.current) schedule();
        else if (ending) finish(ending);
      };
      const schedule = () => {
        if (frameRef.current !== null) return;
        // requestAnimationFrame est suspendu dans un onglet masqué : on affiche alors directement.
        if (document.hidden) flush();
        else frameRef.current = requestAnimationFrame(flush);
      };

      const onEvent = (event: StreamEvent) => {
        switch (event.type) {
          case "status":
            patch(id, () => ({ note: event.message }));
            break;
          case "sources":
            patch(id, () => ({ citations: event.citations }));
            break;
          case "token":
            ttftMs ??= performance.now() - startedAt;
            bufferRef.current += event.content;
            schedule();
            break;
          case "done":
            ending = {
              status: "done",
              note: "",
              metrics: {
                ttftMs,
                latencyMs: performance.now() - startedAt,
                timings: event.timings_ms ?? {},
                tokensIn: event.usage?.prompt_tokens ?? null,
                tokensOut: event.usage?.completion_tokens ?? null,
              },
            };
            schedule();
            break;
          case "error":
            throw new ApiError(
              /429|quota/i.test(event.message)
                ? "Le quota gratuit du modèle est atteint. Attendez une minute, puis relancez la question."
                : `La génération a échoué : ${event.message}`,
            );
        }
      };

      controller.signal.addEventListener("abort", () => finish({ status: "stopped", note: "" }), { once: true });

      fetchEventSource(`${API_URL}/api/v1/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: buildBody(prompt, sessionRef.current, options),
        signal: controller.signal,
        openWhenHidden: true, // sinon la requête est relancée à chaque changement d'onglet
        async onopen(res) {
          if (!res.ok) throw await toApiError(res);
          if (!res.headers.get("content-type")?.startsWith(EventStreamContentType)) {
            throw new ApiError("L'API n'a pas renvoyé de flux. Vérifiez l'adresse du backend dans .env.local.");
          }
        },
        onmessage(msg) {
          if (msg.data && !controller.signal.aborted) onEvent(JSON.parse(msg.data) as StreamEvent);
        },
        onclose() {
          if (!ending) throw new ApiError("La connexion s'est interrompue avant la fin de la réponse. Relancez la question.");
        },
        onerror(err) {
          throw err; // pas de nouvelle tentative automatique : elle relancerait une génération payante
        },
      }).catch((err: unknown) => {
        if (controller.signal.aborted) return;
        finish({
          status: "error",
          note:
            err instanceof ApiError
              ? err.message
              : `L'API ne répond pas sur ${API_URL}. Démarrez le backend, puis relancez la question.`,
        });
      });
    },
    [cancelFrame, patch],
  );

  const reset = useCallback(() => {
    controllerRef.current?.abort();
    sessionRef.current = null;
    setMessages([]);
  }, []);

  return { messages, isStreaming, send, stop, reset };
}
