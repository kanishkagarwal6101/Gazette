"""Precision, recall, and F1 of extracted claims against the hand labels.

A match is the same player, destination club, and stage after lowercasing and
stripping punctuation. Club nicknames such as Man Utd and Manchester United
count as a miss until entity resolution.
"""

import re
from dataclasses import dataclass

from app.extraction.schema import ExtractedClaim

_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalize(value: str) -> str:
    return _NON_WORD.sub(" ", value.casefold()).strip()


def claim_key(claim: ExtractedClaim | dict) -> tuple[str, str, str]:
    if isinstance(claim, dict):
        player, to_club, stage = claim["player"], claim["to_club"], claim["stage"]
    else:
        player, to_club, stage = claim.player, claim.to_club, claim.stage
    return normalize(player), normalize(to_club), stage


@dataclass(frozen=True)
class Score:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float


def score_claims(predicted: list, gold: list) -> Score:
    predicted_keys = {claim_key(claim) for claim in predicted}
    gold_keys = {claim_key(claim) for claim in gold}
    true_positives = len(predicted_keys & gold_keys)
    false_positives = len(predicted_keys - gold_keys)
    false_negatives = len(gold_keys - predicted_keys)
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 1.0
    )
    recall = (
        true_positives / (true_positives + false_negatives)
        if true_positives + false_negatives
        else 1.0
    )
    f1 = (
        2 * precision * recall / (precision + recall) if precision + recall else 0.0
    )
    return Score(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def score_articles(predicted_by_id: dict[int, list], gold_by_id: dict[int, list]) -> Score:
    predicted: list = []
    gold: list = []
    for article_id in set(predicted_by_id) | set(gold_by_id):
        predicted.extend(
            {**_as_dict(claim), "article_id": article_id}
            for claim in predicted_by_id.get(article_id, [])
        )
        gold.extend(
            {**_as_dict(claim), "article_id": article_id}
            for claim in gold_by_id.get(article_id, [])
        )
    # Keys must stay inside one article. Prefix the article id.
    predicted_keys = {
        (claim["article_id"], *claim_key(claim)) for claim in predicted
    }
    gold_keys = {(claim["article_id"], *claim_key(claim)) for claim in gold}
    true_positives = len(predicted_keys & gold_keys)
    false_positives = len(predicted_keys - gold_keys)
    false_negatives = len(gold_keys - predicted_keys)
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 1.0
    )
    recall = (
        true_positives / (true_positives + false_negatives)
        if true_positives + false_negatives
        else 1.0
    )
    f1 = (
        2 * precision * recall / (precision + recall) if precision + recall else 0.0
    )
    return Score(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def _as_dict(claim: ExtractedClaim | dict) -> dict:
    if isinstance(claim, dict):
        return claim
    return claim.model_dump()
