import { confidence } from "@/lib/citations";
import { ms, percent, score } from "@/lib/format";
import type { AssistantMessage } from "@/lib/types";

/** Objectifs de la fiche de cadrage S1. */
const TARGET = { ttftMs: 800, latencyMs: 3500 };

interface Props {
  answers: AssistantMessage[];
}

/** Télémétrie de la dernière réponse terminée, puis des précédentes. */
export function AnalyticsDashboard({ answers }: Props) {
  const measured = answers.filter((a) => a.metrics);
  const last = measured.at(-1);
  if (!last?.metrics) {
    return (
      <p className="text-sm text-ink-soft">
        Les temps de réponse et le niveau de confiance s&apos;affichent ici après la première réponse.
      </p>
    );
  }

  const { ttftMs, latencyMs, timings, tokensIn, tokensOut } = last.metrics;
  const conf = confidence(last.content, last.citations);
  const t = (key: string) => timings[key] ?? 0;
  const steps: [string, number][] = [
    ["Recherche (sens et mots exacts)", Math.max(0, t("retrieval_total") - t("rerank"))],
    ["Relecture par le Cross-Encoder", t("rerank")],
    ["Attente du premier mot du LLM", t("ttft")],
    ["Rédaction", Math.max(0, t("generation") - t("ttft"))],
  ];
  const longest = Math.max(...steps.map(([, v]) => v), 1);

  return (
    <div className="space-y-7">
      <Gauge value={conf.grounded} />
      <dl className="space-y-1.5 text-sm">
        <Row label="Références vérifiées" value={conf.references ? `${conf.verified} sur ${conf.references}` : "aucune citée"} />
        <Row label="Score Cross-Encoder moyen" value={score(conf.rerank)} />
      </dl>

      <section>
        <h3 className="font-display font-semibold">Temps de réponse</h3>
        <dl className="mt-2 space-y-1.5 text-sm">
          <Row label="Premier mot (TTFT)" value={ms(ttftMs)} target={ttftMs !== null ? [ttftMs <= TARGET.ttftMs, TARGET.ttftMs] : undefined} />
          <Row label="Latence totale" value={ms(latencyMs)} target={[latencyMs <= TARGET.latencyMs, TARGET.latencyMs]} />
          <Row label="Tokens lus, écrits" value={`${tokensIn ?? "–"}, ${tokensOut ?? "–"}`} />
        </dl>
      </section>

      <section>
        <h3 className="font-display font-semibold">Où passe le temps</h3>
        <ul className="mt-2 space-y-2.5 text-sm">
          {steps.map(([label, value]) => (
            <li key={label}>
              <div className="flex justify-between gap-2">
                <span className="text-ink-soft">{label}</span>
                <span className="whitespace-nowrap font-semibold tabular-nums">{ms(value)}</span>
              </div>
              <div aria-hidden className="mt-1 h-1.5 rounded-full bg-white">
                <div className="h-full rounded-full bg-petrol" style={{ width: `${(value / longest) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      </section>

      {measured.length > 1 && (
        <section>
          <h3 className="font-display font-semibold">Réponses de la session</h3>
          <table className="mt-2 w-full text-sm">
            <thead>
              <tr className="text-left text-ink-soft">
                <th className="font-normal">Question</th>
                <th className="text-right font-normal">Premier mot</th>
                <th className="text-right font-normal">Total</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {measured.map((a, i) => (
                <tr key={a.id}>
                  <td>{i + 1}</td>
                  <td className="text-right">{ms(a.metrics?.ttftMs)}</td>
                  <td className="text-right">{ms(a.metrics?.latencyMs)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}

function Row({ label, value, target }: { label: string; value: string; target?: [boolean, number] }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-2">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="font-semibold tabular-nums">{value}</dd>
      {target && (
        <dd className={`w-full text-xs ${target[0] ? "text-petrol" : "text-alert"}`}>
          {target[0] ? "Objectif tenu" : "Objectif dépassé"} (moins de {ms(target[1])})
        </dd>
      )}
    </div>
  );
}

/** Jauge de confiance : similarité cosinus moyenne des passages cités ; vide si rien n'est cité. */
function Gauge({ value }: { value: number | null }) {
  const arc = "M 12 72 A 58 58 0 0 1 128 72";
  return (
    <figure>
      <svg viewBox="0 0 140 82" role="img" aria-label={`Confiance sémantique : ${percent(value)}`} className="mx-auto w-44">
        <path d={arc} fill="none" stroke="#fff" strokeWidth="13" strokeLinecap="round" />
        {value !== null && (
          <path
            d={arc}
            fill="none"
            stroke="#0B6B72"
            strokeWidth="13"
            strokeLinecap="round"
            pathLength={100}
            strokeDasharray={`${Math.max(0, Math.min(1, value)) * 100} 200`}
          />
        )}
        <text x="70" y="70" textAnchor="middle" fill="#14323A" className="font-display text-[26px] font-bold">
          {percent(value)}
        </text>
      </svg>
      <figcaption className="mt-1 text-center text-sm">
        <span className="font-semibold">Confiance sémantique</span>
        <br />
        <span className="text-ink-soft">{value === null ? "Aucune source citée dans la réponse" : "Similarité entre la question et les sources citées"}</span>
      </figcaption>
    </figure>
  );
}
