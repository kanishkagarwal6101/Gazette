"use client";

import { useState } from "react";
import {
  CLOCK_END,
  CLOCK_JUMPS,
  CLOCK_START,
  WINDOWS,
  clampStamp,
  dayCount,
  formatDay,
  stampFromOffset,
} from "@/lib/dates";

export default function TimeTravel({ asOf, onCommit }) {
  const max = dayCount(CLOCK_START, CLOCK_END);
  const [draft, setDraft] = useState(null);
  const shown = draft ?? asOf;
  const bands = WINDOWS.map((window) => ({
    label: window.label,
    left: (dayCount(CLOCK_START, window.open) / max) * 100,
    width: (dayCount(window.open, window.close) / max) * 100,
  }));

  function commit(next) {
    const stamp = clampStamp(next);
    setDraft(null);
    if (stamp !== asOf) {
      onCommit(stamp);
    }
  }

  return (
    <div className="clock">
      <div className="clock-row">
        <label htmlFor="as-of">Clock</label>
        <span>{formatDay(shown)}</span>
      </div>
      <div className="clock-track">
        {bands.map((band) => (
          <div
            key={band.label}
            className="clock-window"
            style={{ left: `${band.left}%`, width: `${band.width}%` }}
            aria-hidden="true"
          />
        ))}
        <input
          id="as-of"
          type="range"
          min={0}
          max={max}
          value={dayCount(CLOCK_START, shown)}
          onChange={(event) => setDraft(stampFromOffset(Number(event.target.value)))}
          onPointerUp={(event) =>
            commit(stampFromOffset(Number(event.currentTarget.value)))
          }
          onKeyUp={(event) =>
            commit(stampFromOffset(Number(event.currentTarget.value)))
          }
          onBlur={(event) =>
            commit(stampFromOffset(Number(event.currentTarget.value)))
          }
        />
      </div>
      <p className="muted">
        Claims published by {formatDay(shown)} only. The green bands are the winter and summer 2026 windows.
      </p>
      <div className="clock-jumps">
        {CLOCK_JUMPS.map((jump) => (
          <button
            key={jump.stamp}
            type="button"
            className={shown === jump.stamp ? "jump current" : "jump"}
            onClick={() => commit(jump.stamp)}
          >
            {jump.label}
          </button>
        ))}
      </div>
    </div>
  );
}
