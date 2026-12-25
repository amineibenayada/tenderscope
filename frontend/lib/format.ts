export function ms(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  if (value < 1000) return `${Math.round(value)} ms`;
  return `${(value / 1000).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
}

export function percent(value: number | null): string {
  return value === null ? "–" : `${Math.round(value * 100)} %`;
}

export function score(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  return value.toLocaleString("fr-FR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
}

/** La date de l'avis est lue telle quelle, sans conversion de fuseau : une heure fausse ferait perdre un marché. */
export function deadline(iso: string | null | undefined): string {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/);
  if (!m) return "non précisée";
  const day = `${m[3]}/${m[2]}/${m[1]}`;
  return m[4] ? `${day} à ${m[4]}h${m[5]}` : day;
}
