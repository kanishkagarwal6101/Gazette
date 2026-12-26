"""Extract claims for labelled articles and score them against labels/dev.jsonl."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal
from app.extraction.extract import extract_claims, extraction_version, journalist_name
from app.extraction.score import score_articles
from app.models import Article, Claim, EvalRun

LABELS = Path("labels/dev.jsonl")


def load_labels() -> dict[int, list[dict]]:
    labels: dict[int, list[dict]] = {}
    for line in LABELS.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        labels[row["article_id"]] = row["claims"]
    return labels


def store_claims(session, article: Article, claims, *, model: str, version: str) -> None:
    session.execute(
        delete(Claim).where(
            Claim.article_id == article.id,
            Claim.extraction_version == version,
        )
    )
    byline = journalist_name(article)
    for claim in claims:
        session.add(
            Claim(
                article_id=article.id,
                player_name=claim.player,
                from_club_name=claim.from_club,
                to_club_name=claim.to_club,
                fee_text=claim.fee_text,
                stage=claim.stage,
                claim_text=claim.claim_text,
                journalist_name=byline,
                published_at=article.published_at,
                extraction_model=model,
                extraction_version=version,
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract claims and score F1")
    parser.add_argument("--limit", type=int, default=0, help="Score only the first N labelled articles")
    parser.add_argument("--start-id", type=int, default=0, help="Skip labelled articles with a smaller id")
    parser.add_argument("--end-id", type=int, default=0, help="Skip labelled articles with a larger id")
    parser.add_argument("--model", default="", help="Override EXTRACTION_MODEL for this run")
    parser.add_argument("--prompt", default="", help="Prompt version to send, such as extract-v2")
    parser.add_argument("--run-version", default="", help="Version stored on claims and the eval row")
    parser.add_argument(
        "--missing",
        action="store_true",
        help="Extract original articles that have no claims for this version, without scoring F1",
    )
    parser.add_argument(
        "--published-before",
        default="",
        help="With --missing, only extract articles published before this UTC date",
    )
    args = parser.parse_args()

    labels = load_labels()
    article_ids = sorted(labels)
    if args.start_id:
        article_ids = [article_id for article_id in article_ids if article_id >= args.start_id]
    if args.end_id:
        article_ids = [article_id for article_id in article_ids if article_id <= args.end_id]
    if args.limit:
        article_ids = article_ids[: args.limit]

    prompt_version = args.prompt or extraction_version()
    version = args.run_version or prompt_version
    model = args.model or settings.extraction_model
    predicted: dict[int, list] = {}
    failures = 0

    with SessionLocal() as session:
        if args.missing:
            claimed = set(
                session.scalars(
                    select(Claim.article_id).where(Claim.extraction_version == version)
                )
            )
            query = select(Article.id).where(Article.duplicate_of.is_(None)).order_by(Article.id)
            if args.published_before:
                cutoff = datetime.fromisoformat(args.published_before).replace(tzinfo=timezone.utc)
                query = query.where(Article.published_at < cutoff)
            article_ids = [
                article_id
                for article_id in session.scalars(query)
                if article_id not in claimed
            ]
            if args.limit:
                article_ids = article_ids[: args.limit]
        for article_id in article_ids:
            article = session.get(Article, article_id)
            if article is None:
                print(f"missing article {article_id}")
                failures += 1
                continue
            try:
                claims = extract_claims(
                    article,
                    api_key=settings.openai_api_key,
                    extraction_model=model,
                    prompt_version=prompt_version,
                )
            except Exception as exc:
                failures += 1
                predicted[article_id] = []
                print(f"article {article_id}: {type(exc).__name__}")
                continue
            store_claims(session, article, claims, model=model, version=version)
            session.commit()
            predicted[article_id] = [claim.model_dump() for claim in claims]
            print(f"article {article_id}: {len(claims)} claims")

        if args.missing:
            print(f"extracted={len(predicted)} failures={failures} version={version}")
            return

        gold = {article_id: labels[article_id] for article_id in predicted}
        score = score_articles(predicted, gold)
        metrics = {
            "articles": len(predicted),
            "failures": failures,
            "true_positives": score.true_positives,
            "false_positives": score.false_positives,
            "false_negatives": score.false_negatives,
            "precision": round(score.precision, 4),
            "recall": round(score.recall, 4),
            "f1": round(score.f1, 4),
        }
        session.add(
            EvalRun(
                eval_name="claim_extraction",
                config_json={
                    "model": model,
                    "prompt_version": prompt_version,
                    "run_version": version,
                    "limit": args.limit or None,
                    "match": "player, to_club, stage",
                },
                metrics_json=metrics,
            )
        )
        session.commit()

    print(
        f"F1={metrics['f1']} precision={metrics['precision']} "
        f"recall={metrics['recall']} articles={metrics['articles']} failures={failures}"
    )


if __name__ == "__main__":
    main()
