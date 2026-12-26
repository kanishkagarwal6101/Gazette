# Gazette

Gazette is a football transfer-rumour engine. It records claims from news articles, scores the outlets and journalists that made them, and answers a question with cited rumours and a probability. Set the clock to a past date and it answers from claims published by then.

![Ask a United question, open the leaderboard, then rewind the clock](docs/demo.gif)

## The 60-second demo

1. Ask: “What’s the latest on Manchester United midfield targets?”
2. Open the leaderboard to see which sources and journalists have been right.
3. Jump the clock to 15 Aug 2026, then to 1 Oct 2026. The same question is answered only from what was known on that date. On 1 Oct the engine abstains because the newest matching claim is older than 14 days.

Each rumour card shows the probability and the three factors that produced it: claim stage, source reliability, and recency.

## What Gazette does

A claim is one named player linked with one destination club, taken from one article. Stages run from `interest` to `talks`, `bid`, `agreed`, and `done`. Only `bid` and `agreed` count as predictions. Ground truth is the Wikipedia transfer list, not a source announcing its own deal.

The current corpus covers the winter and summer 2026 windows:

| Item | Count |
|---|---|
| Articles | 716 |
| extract-v2 claims | 1,376 |
| Journalists with a Guardian byline | 106 |
| Winter 2026 outcomes | 472 |
| Summer 2026 outcomes | 1,058 |

Sources are The Guardian, BBC Sport, Sky Sports, and talkSPORT. Guardian stories store full text. RSS stories store the headline and summary.

## Architecture

```mermaid
flowchart LR
  collect[Collect Guardian and RSS] --> dedupe[MinHash dedupe]
  dedupe --> extract[Extract claims]
  extract --> names[Resolve players and clubs]
  names --> index[Embed claims and chunk articles]
  index --> retrieve[Hybrid retrieval with as-of cut]
  wiki[Wikipedia outcomes] --> judge[Resolve bid and agreed claims]
  judge --> beta[Beta reliability]
  retrieve --> answer[Probability and briefing]
  beta --> answer
```

The pipeline is:

1. Collect stories and skip a URL that is already stored.
2. Mark near-duplicate copies with MinHash. Only the original is extracted.
3. Extract claims with structured output. The live path is `extract-v2` on `gpt-4o-mini`.
4. Resolve player and club names through Wikidata aliases.
5. Index claims for keyword and vector search, and chunk articles for the classic RAG path.
6. Load completed transfers, mark scored claims true or false, and rebuild reliability.

Retrieval is hybrid: Postgres full-text search and `pgvector` cosine search, merged with Reciprocal Rank Fusion. Recency and reliability then rerank the hits.

## Probability

The language model does not invent the number. Code computes:

```
claim probability = min(0.95, stage base × source reliability × recency)
```

| Stage | Base |
|---|---|
| interest | 0.15 |
| talks | 0.25 |
| bid | 0.40 |
| agreed | 0.70 |
| done | 0.85 |

Reliability is the Beta mean, `α / (α + β)`, starting from `(1, 1)`. Recency halves every 30 days. A rumour takes the highest claim probability for that player and club.

If no matching claim exists, or the newest matching claim is older than 14 days, Gazette abstains.

## Leakage

Every retrieval call takes an `as_of` time. A row published after that time cannot be returned. The cut is `published_at <= :as_of` in SQL, in `app/retrieval/as_of.py`. `tests/test_leakage.py` fails if a future claim comes back.

The leaderboard uses the same clock. A past date counts only claims published by then and outcomes already known by then.

## Evals

Numbers below are the latest stored `eval_runs` rows.

| Eval | Result |
|---|---|
| Extraction F1, gpt-4o-mini, extract-v2, 438 labelled articles | 0.3732 |
| Extraction F1, gpt-4o, extract-v2, 438 labelled articles | 0.4550 |
| Retrieval recall@10 / nDCG@10 / hit@10, 150 queries | 0.7524 / 0.7890 / 0.9733 |
| Claims vs chunks hit@10, 256 / 512 / 1024 tokens | 1.0000 / 0.9867 / 0.9933 |
| Citation faithfulness, automated / draft human | 0.8056 / 0.9444 |
| Abstention | 13/14 = 0.9286 |
| Summer 2026 Brier vs flat 30% guess | 0.2229 vs 0.3046 |
| Winter 2026 Brier vs flat 30% guess | 0.1987 vs 0.1993 |

The live extraction path stays on gpt-4o-mini. The gpt-4o run is the comparison. Summer beats the naive baseline by a clear margin. Winter only barely beats it.

Labels in `labels/dev.jsonl` are drafts for review. Claim rules live in `DESIGN.md`.

## Run locally

You need Python 3.12, Node, Docker, a Guardian API key, and an OpenAI key.

Postgres with pgvector is published on host port 5433, because a local Postgres may already own 5432.

```bash
docker compose up -d db
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env   # fill GUARDIAN_API_KEY and OPENAI_API_KEY
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001
```

In another terminal:

```bash
cd web
cp .env.example .env.local
# Point the UI at the host API if it is not already:
# NEXT_PUBLIC_API_URL=http://127.0.0.1:8001
npm install
npm run dev
```

Open http://127.0.0.1:3000. Ask is `/ask`. The leaderboard is `/leaderboard`.

`docker compose up` also builds an API on port 8000. Use the host process on 8001 unless that image has been rebuilt from the current code.

## Pipeline commands

```bash
.venv/bin/python -m app.collectors
.venv/bin/python -m app.collectors.guardian --from-date 2025-12-01 --to-date 2026-02-10
.venv/bin/python -m app.dedupe
.venv/bin/python -m app.journalists
.venv/bin/python -m app.extraction --prompt extract-v2 --run-version extract-v2
.venv/bin/python -m app.extraction --missing --published-before 2026-06-01 --prompt extract-v2 --run-version extract-v2
.venv/bin/python -m app.entities --version extract-v2
.venv/bin/python -m app.index --version extract-v2
.venv/bin/python -m app.chunk --size 512
.venv/bin/python -m app.outcomes --window winter
.venv/bin/python -m app.outcomes --window summer
.venv/bin/python -m app.resolve --version extract-v2
.venv/bin/python -m app.reliability
.venv/bin/python -m app.backtest --window 2026-winter
.venv/bin/python -m app.backtest --window 2026-summer
.venv/bin/pytest
```

Daily collection can run from `scripts/collect-daily.sh`. Secrets stay in `.env`. Do not commit that file.

## API

| Route | Purpose |
|---|---|
| `GET /health` | Liveness |
| `POST /ask` | Cited briefing for a question and optional `as_of` |
| `GET /claims?player=&club=&as_of=` | Claims published by the clock |
| `GET /sources/leaderboard?as_of=` | Source and journalist scores |
| `GET /players/{id}?as_of=` | One player's rumour timeline |

## What is scored

| Stage | Scored? |
|---|---|
| interest | no |
| talks | no |
| bid | yes |
| agreed | yes |
| done | no |

A true resolution adds one to α. A false resolution adds one to β. The leaderboard sorts by the lower edge of a 90% uncertainty band, so a short perfect record does not outrank a long mixed one.

Journalist scores use the first named writer on the Guardian byline. RSS feeds in this corpus have no bylines.

## Layout

```
app/           collectors, extraction, retrieval, reliability, synthesis, API
web/           Next.js Ask, leaderboard, player, and landing pages
tests/         pipeline tests, including the leakage test
labels/        extraction, retrieval, abstention, and citation drafts
alembic/       schema migrations
docs/demo.gif  60-second demo
DESIGN.md      claim and scoring rules
spec.md        original project spec
```
