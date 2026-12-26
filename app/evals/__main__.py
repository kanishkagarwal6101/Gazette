"""Run Gazette evals and log each result to eval_runs."""

import argparse

from app.config import settings
from app.db import SessionLocal
from app.evals.run import run_named_eval
from app.models import EvalRun

NAMES = (
    "abstention",
    "citation_faithfulness",
    "calibration",
    "retrieval",
    "claims_vs_chunks",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Gazette evals")
    parser.add_argument(
        "--name",
        default="all",
        choices=("all",) + NAMES,
        help="Eval to run",
    )
    args = parser.parse_args()
    names = NAMES if args.name == "all" else (args.name,)

    with SessionLocal() as session:
        for name in names:
            config, metrics = run_named_eval(
                session,
                name,
                api_key=settings.openai_api_key,
                embedding_model=settings.embedding_model,
                synthesis_model=settings.synthesis_model,
            )
            session.add(
                EvalRun(
                    eval_name=name,
                    config_json=config,
                    metrics_json=metrics,
                )
            )
            session.commit()
            summary = {
                key: value
                for key, value in metrics.items()
                if key not in {"rows", "windows", "sizes", "claim_rows"}
            }
            print(f"{name} {summary}")
            if name == "abstention":
                misses = [row for row in metrics["rows"] if not row["correct"]]
                for row in misses:
                    print(
                        f"  miss id={row['id']} expected={row['expected_abstain']}/"
                        f"{row['expected_reason']} got={row['abstained']}/{row['reason']}"
                    )
            if name == "claims_vs_chunks":
                print(f"  claim_hit_at_10={metrics['claim_hit_at_10']}")
                for size in metrics["sizes"]:
                    print(
                        f"  chunk_size={size['chunk_size']} "
                        f"chunk_hit_at_10={size['chunk_hit_at_10']}"
                    )
            if name == "calibration":
                for row in metrics["windows"]:
                    print(
                        f"  {row['window']} brier={row['brier']} "
                        f"naive={row['naive_brier']}"
                    )


if __name__ == "__main__":
    main()
