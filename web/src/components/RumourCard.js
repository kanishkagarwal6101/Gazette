import Link from "next/link";
import { formatPublished, withAsOf } from "@/lib/dates";

function percent(value) {
  return `${Math.round((value || 0) * 100)}%`;
}

function factor(value) {
  return `${Math.round((value || 0) * 100)}%`;
}

export default function RumourCard({ rumour, asOf }) {
  const width = Math.max(0, Math.min(100, (rumour.probability || 0) * 100));
  const playerHref = rumour.player_id
    ? withAsOf(`/players/${rumour.player_id}`, asOf)
    : null;

  return (
    <article className="rumour">
      <div className="clock-row">
        <h2>
          {playerHref ? <Link href={playerHref}>{rumour.player}</Link> : rumour.player}
          <span className="muted"> → {rumour.to_club}</span>
        </h2>
        <span className="pct">{percent(rumour.probability)}</span>
      </div>
      <p className="prob-parts">
        {rumour.stage || "claim"} {factor(rumour.stage_base)} stage × {factor(rumour.reliability)}{" "}
        reliability × {factor(rumour.recency)} recency
      </p>
      <div className="bar" style={{ marginTop: "0.8rem" }}>
        <div className="bar-track">
          <div className="bar-fill" style={{ width: `${width}%`, background: "var(--color-pitch)" }} />
        </div>
        <span className="muted">
          {rumour.claims.length} cited claim{rumour.claims.length === 1 ? "" : "s"}
        </span>
      </div>
      <ul className="stack" style={{ margin: "0.4rem 0 0", padding: 0, listStyle: "none" }}>
        {rumour.claims.map((claim) => (
          <li key={claim.claim_id} className="cite">
            <p className="muted">
              {claim.stage} · {claim.source} · {formatPublished(claim.published_at)} · reliability{" "}
              {percent(claim.reliability)}
            </p>
            <p>“{claim.claim_text}”</p>
            <a href={claim.url} target="_blank" rel="noreferrer">
              Open article
            </a>
          </li>
        ))}
      </ul>
    </article>
  );
}
