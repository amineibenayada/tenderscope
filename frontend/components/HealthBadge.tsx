import type { Health } from "@/lib/types";

const NAMES: Record<string, string> = { qdrant: "Qdrant", postgresql: "PostgreSQL", reranker: "reranker" };

export function HealthBadge({ health }: { health: Health | null | undefined }) {
  let color = "bg-slab-line";
  let label = "Connexion au backend…";
  if (health === null) {
    color = "bg-alert";
    label = "Backend injoignable";
  } else if (health?.status === "healthy") {
    color = "bg-petrol";
    label = `${(health.collection_points ?? 0).toLocaleString("fr-FR")} extraits d'avis indexés`;
  } else if (health) {
    color = "bg-alert";
    const down = Object.entries(health.services).filter(([, ok]) => !ok);
    label = `Service indisponible : ${down.map(([n]) => NAMES[n] ?? n).join(", ")}`;
  }
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-ink-soft">
      <span aria-hidden className={`size-2.5 shrink-0 rounded-full ${color}`} />
      {label}
    </p>
  );
}
