"use client";

import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { fetchPlayer } from "@/lib/api";
import { clampStamp, formatDay, formatPublished } from "@/lib/dates";

function PlayerBody({ playerId, asOf }) {
  const [player, setPlayer] = useState(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    fetchPlayer(playerId, asOf)
      .then((payload) => {
        if (cancelled) {
          return;
        }
        if (!payload) {
          setPlayer(null);
          setMissing(true);
          return;
        }
        setPlayer(payload);
        setError("");
      })
      .catch((err) => {
        if (!cancelled) {
          setPlayer(null);
          setError(err.message || "The player request failed.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [playerId, asOf]);

  if (loading) {
    return <p className="muted">Loading player timeline…</p>;
  }
  if (missing) {
    return <p>Player not found.</p>;
  }
  if (error) {
    return <p>{error}</p>;
  }
  if (!player) {
    return null;
  }

  return (
    <div className="stack">
      <h1>{player.name}</h1>
      <p className="muted">Claims published by {formatDay(asOf)}.</p>
      {player.claims.length === 0 ? (
        <p>No claims for this player at this clock.</p>
      ) : (
        <ol className="timeline" style={{ margin: 0, padding: 0, listStyle: "none" }}>
          {player.claims.map((claim) => (
            <li key={claim.id} className={`claim ${claim.outcome || ""}`}>
              <p className="muted">
                {formatPublished(claim.published_at)} · {claim.stage} · {claim.source}
                {claim.outcome ? ` · ${claim.outcome}` : ""}
              </p>
              <p>
                {claim.from_club && claim.from_club !== "null"
                  ? `${claim.from_club} → ${claim.to_club}`
                  : claim.to_club}
              </p>
              <p>“{claim.claim_text}”</p>
              <a href={claim.url} target="_blank" rel="noreferrer">
                Open article
              </a>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export default function PlayerPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const asOf = clampStamp(searchParams.get("as_of"));
  return <PlayerBody key={`${params.id}-${asOf}`} playerId={params.id} asOf={asOf} />;
}
