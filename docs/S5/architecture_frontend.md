# Séance 5 : architecture du frontend

Next.js 14 (App Router), React 18, TypeScript strict, TailwindCSS, `@microsoft/fetch-event-source`.

## Découpage

| Fichier | Rôle |
|---|---|
| `hooks/useChatStream.ts` | Client SSE : envoi, réception des événements, buffer, annulation, erreurs |
| `hooks/useHealth.ts` | État du backend (`GET /health`) |
| `lib/types.ts` | Contrat avec l'API ; `StreamEvent` est une union discriminée sur `type` |
| `lib/citations.ts` | Transforme « [Avis BOAMP 26-116311] » ou « [1] » en références, calcule la confiance |
| `components/ChatWindow.tsx` · `MessageItem.tsx` · `AnswerText.tsx` | Conversation, message, texte et pastilles |
| `components/SourceDrawer.tsx` | Volet latéral : avis, scores, texte exact des chunks |
| `components/AnalyticsDashboard.tsx` | Jauge, TTFT, latence, temps par étape |

## Cycle de vie d'une question

| Événement SSE | Effet dans l'interface |
|---|---|
| `status` | Message d'attente (« Recherche hybride… », « Reranking terminé… ») |
| `sources` | Liste des avis, avant même le premier mot |
| `token` | Ajout au buffer, puis affichage |
| `done` | Curseur masqué, mesures figées |
| `error` | Message lisible ; le texte déjà reçu est conservé |

## Choix techniques

**`fetch-event-source` plutôt que `EventSource`.** L'API native du navigateur ne fait que des requêtes GET ; la question est envoyée en POST, avec un corps JSON validé par Pydantic. `openWhenHidden: true` évite que la requête soit relancée au changement d'onglet.

**Buffer et rendus.** Les tokens s'accumulent dans une `useRef`, qui ne provoque aucun rendu. `requestAnimationFrame` en affiche une part à chaque image : le nombre de rendus ne dépend pas du nombre de tokens. La part affichée dépend du temps écoulé et non du nombre d'images, car Chrome les espace dans une fenêtre masquée. `React.memo` sur `MessageItem` limite le rendu au message en cours.

**Bouton Arrêter.** `AbortController.abort()` ferme la connexion. Côté serveur, `request.is_disconnected()` interrompt la génération : aucun token n'est consommé ensuite. La réponse partielle est conservée.

**Pas de nouvelle tentative automatique.** Elle relancerait une génération complète, donc du quota. L'utilisateur décide.

**Citations vérifiées.** Un avis cité par le LLM mais absent des sources est affiché en rouge (« absent des sources ») : une hallucination de référence devient visible.

**Jauge de confiance.** Similarité cosinus moyenne entre la question et les passages **réellement cités**. Sans citation, la jauge reste vide. Raison : avec E5, le cosinus reste proche de 0,84 même pour des avis hors sujet ; une moyenne sur toutes les sources afficherait une confiance élevée sur une réponse « Je ne trouve pas cette information ».

## Limites connues

- Le TTFT dépasse l'objectif de 800 ms : l'API Gemini gratuite met à elle seule 1 à 4 s à répondre. Le Cross-Encoder, lui, est passé d'environ 500 ms à 135-158 ms dans la version Docker (`docs/S7/deploiement.md`). Le détail par étape est affiché dans le panneau Mesures.
- Le score Cross-Encoder est faible sur les codes exacts (0,130 pour « 27SRP03 ») : il sert à classer, pas à donner une probabilité.
- Chaque question est indépendante : le backend n'utilise pas les échanges précédents comme contexte.
