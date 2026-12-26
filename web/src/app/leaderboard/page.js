"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { fetchLeaderboard } from "@/lib/api";
import { clampStamp, formatDay } from "@/lib/dates";

function percent(value) {
  return `${Math.round((value || 0) * 100)}%`;
}

function scoredCount(row) {
  return Math.max(0, row.alpha - 1) + Math.max(0, row.beta - 1);
}

function LeaderboardBody({ asOf }) {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    fetchLeaderboard(asOf)
      .then((payload) => {
        if (cancelled) {
          return;
        }
        const visible = payload.rows.filter(
          (row) => row.entity_type === "source" || scoredCount(row) > 0,
        );
        setRows(visible);
        setError("");
      })
      .catch((err) => {
        if (!cancelled) {
          setRows([]);
          setError(err.message || "The leaderboard request failed.");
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
  }, [asOf]);

  return (
    <div className="stack">
      <h1>Source leaderboard</h1>
      <p className="muted">
        Sources and journalists ranked by the lower edge of the uncertainty band, as of{" "}
        {formatDay(asOf)}.
      </p>
      {loading ? <p className="muted">Loading scores…</p> : null}
      {error ? <p>{error}</p> : null}
      <ul className="stack" style={{ margin: 0, padding: 0, listStyle: "none" }}>
        {rows.map((row) => {
          const left = Math.max(0, Math.min(100, row.low * 100));
          const right = Math.max(0, Math.min(100, row.high * 100));
          return (
            <li key={`${row.entity_type}-${row.entity_id}`} className="score-row">
              <div className="clock-row">
                <h2>
                  {row.name}
                  {row.entity_type === "journalist" ? (
                    <span className="muted"> · journalist</span>
                  ) : null}
                </h2>
                <span className="pct">{percent(row.reliability)}</span>
              </div>
              <p className="muted">
                {Math.max(0, row.alpha - 1)} hits · {Math.max(0, row.beta - 1)} misses
              </p>
              <div className="range">
                <div
                  className="range-band"
                  style={{ left: `${left}%`, width: `${Math.max(1, right - left)}%` }}
                />
                <div
                  className="range-mark"
                  style={{ left: `${Math.max(0, Math.min(100, row.reliability * 100))}%` }}
                />
              </div>
              <p className="muted">
                Uncertainty {percent(row.low)} to {percent(row.high)}
              </p>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function LeaderboardPage() {
  const searchParams = useSearchParams();
  const asOf = clampStamp(searchParams.get("as_of"));
  return <LeaderboardBody key={asOf} asOf={asOf} />;
}
