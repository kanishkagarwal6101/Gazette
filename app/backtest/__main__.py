"""Replay closed transfer windows and score rumour probabilities."""

import argparse

from app.backtest.replay import DEFAULT_VERSION, run_backtest
from app.backtest.score import NAIVE_BASELINE, STAGE_BASE
from app.db import SessionLocal
from app.models import EvalRun


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest rumour predictions day by day")
    parser.add_argument("--window", default="", help="Replay only this window name")
    parser.add_argument("--version", default=DEFAULT_VERSION, help="extraction_version to score")
    args = parser.parse_args()

    with SessionLocal() as session:
        results = run_backtest(
            session,
            window_name=args.window or None,
            extraction_version=args.version,
        )
        metrics = {
            "windows": [
                {
                    "window": row.window,
                    "days": len(row.days),
                    "predictions": row.predictions,
                    "hits": row.hits,
                    "brier": round(row.brier, 4),
                    "naive_brier": round(row.naive_brier, 4),
                    "close_rumours": row.close_rumours,
                    "close_hits": row.close_hits,
                    "close_brier": round(row.close_brier, 4),
                    "close_naive_brier": round(row.close_naive_brier, 4),
                }
                for row in results
            ]
        }
        session.add(
            EvalRun(
                eval_name="backtest",
                config_json={
                    "extraction_version": args.version,
                    "window": args.window or None,
                    "stage_base": STAGE_BASE,
                    "naive_baseline": NAIVE_BASELINE,
                    "probability": "max(stage_base * source_reliability)",
                },
                metrics_json=metrics,
            )
        )
        session.commit()

    if not results:
        print("windows=0")
        return
    for row in results:
        print(
            f"window={row.window} days={len(row.days)} "
            f"predictions={row.predictions} hits={row.hits} "
            f"brier={row.brier:.4f} naive_brier={row.naive_brier:.4f} "
            f"close_rumours={row.close_rumours} close_hits={row.close_hits} "
            f"close_brier={row.close_brier:.4f}"
        )


if __name__ == "__main__":
    main()
