# Gazette: Project Spec

> Put this file in the repo root and point your AI assistant at it before every session.
> It is the source of truth for scope, architecture and build order.

## 1. What Gazette is

Gazette is a football **transfer-rumour engine**. It records every transfer claim each outlet and journalist makes, tracks which claims came true, scores each source's reliability, and answers questions like:

> "What's the latest on Manchester United's midfield targets, and how much should I believe it?"

with a **cited briefing**: every claim linked to its source, a reliability score per source, and a calibrated probability per rumour. It can also **time-travel**: set the clock to a past date and it answers using only what was known on that date.

### The 60-second demo

1. Ask: "What's the latest on United's midfield targets?" → a briefing with cited claims, source reliability scores and a probability for each rumour.
2. Open the source leaderboard → which journalists and outlets have actually been right.
3. Drag the time-travel slider back to a past date → the same question, answered only from what was known then.

### Why it exists (portfolio goals)

This is a RAG project that goes beyond "chat with your documents". It shows:

- **Structured claim extraction** from messy news text, measured against hand-labelled data.
- **Entity resolution** ("Bruno", "Bruno G." and "Guimarães" are the same player).
- **Deduplication** of syndicated stories (one story copied by 40 outlets counts once, with the original credited).
- **Strict as-of (temporal) retrieval** with a test proving no future data leaks into answers.
- **Two retrieval paths compared:** claim-level retrieval vs classic chunked-article RAG, with eval numbers for each.
- **Source reliability** that updates as rumours resolve.
- **Real evals:** extraction F1, retrieval recall@10 and nDCG, citation faithfulness, abstention accuracy, and a Brier score against a naive baseline.
- **Production habits:** tracing, cost caps, scheduled ingestion with retries.

---

## 2. Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16 with `pgvector` and built-in full-text search (`tsvector`) |
| Migrations | Alembic |
| ORM / queries | SQLAlchemy 2.x (plain SQL is fine where clearer) |
| LLM access | LiteLLM (provider-agnostic). A **small, cheap model** for claim extraction; a **stronger model** for answer synthesis. Both configurable via env vars. |
| Structured output | Pydantic models + JSON-schema structured output |
| Embeddings | Configurable: OpenAI `text-embedding-3-small` or a local `bge-small` model |
| Entity resolution | Wikidata alias tables + `rapidfuzz` |
| Deduplication | MinHash LSH via `datasketch` |
| Scheduling | Cron (or APScheduler) running the collector daily |
| Tracing / cost | Langfuse |
| Frontend | Next.js (App Router) + TypeScript + Tailwind |
| Testing | pytest (backend), with a dedicated leakage test |
| Deploy | Docker Compose on one cheap VPS |

---

## 3. Data sources

Collect **legally and politely**. Respect robots.txt and each site's terms. Where full text isn't permitted, store only the headline, summary, URL, author and publish time.

1. **Guardian Open Platform API** (free developer key): search football and transfer content. Store full text where the key's terms allow it.
2. **BBC Sport gossip column** via RSS: the daily rumour round-up.
3. **Other RSS feeds** for transfer news: headlines and summaries only.
4. **Ground truth:** completed transfers per window from Wikipedia and Wikidata, used to resolve whether rumours came true.

The collector runs **daily** and must be idempotent: never store the same article twice (key on canonical URL + content hash).

---

## 4. Data model (Postgres)

Starting point. Adjust as needed, but keep the time fields: they're essential.

```
sources            id, name, domain, type (api|rss), created_at
journalists        id, name, source_id, aliases[]
articles           id, source_id, journalist_id?, url (unique), title, summary,
                   body?, published_at, fetched_at, content_hash, minhash_sig,
                   duplicate_of? (article_id of original), raw_json
article_chunks     id, article_id, chunk_index, text, token_count,
                   embedding vector, tsv tsvector, published_at
players            id, wikidata_id?, canonical_name
player_aliases     player_id, alias
clubs              id, wikidata_id?, canonical_name
club_aliases       club_id, alias
claims             id, article_id, player_id, from_club_id?, to_club_id?,
                   fee_text?, fee_eur?, stage (interest|talks|bid|agreed|done),
                   claim_text, published_at, embedding vector, tsv tsvector,
                   extraction_model, extraction_version
transfer_outcomes  id, player_id, from_club_id, to_club_id, window,
                   completed_at, fee_eur?, source_url
claim_resolutions  claim_id, outcome (true|false|pending), resolved_at
source_reliability entity_type (source|journalist), entity_id,
                   alpha, beta, updated_at
eval_runs          id, eval_name, config_json, metrics_json, created_at
```

Every retrievable row (`claims`, `article_chunks`) carries `published_at`, so retrieval can filter by time.

---

## 5. Pipeline

```
collect → dedupe → extract claims → resolve entities → index (embed + tsv)
        → chunk articles → index chunks
        → (as windows close) resolve claims vs ground truth → update reliability
```

1. **Collect:** fetch new articles, store raw.
2. **Dedupe:** MinHash near-duplicate detection; mark syndicated copies `duplicate_of` the earliest original.
3. **Extract claims:** an LLM with structured output turns each article into zero or more claim tuples `(player, from_club, to_club, fee, stage, journalist, published_at)`. Store the model name and prompt version with each claim.
4. **Resolve entities:** map player and club strings to canonical IDs via the alias tables + fuzzy matching. Log anything unmatched for review.
5. **Index claims:** embedding + `tsvector` on `claim_text`.
6. **Chunk articles:** split article text into chunks (configurable size and overlap) for the classic-RAG path. Index the same way.
7. **Resolve and score:** when transfers complete (or a window closes), mark claims true or false and update each source's reliability.

---

## 6. Retrieval

Two retrieval paths, both **hybrid** (BM25-style full-text + vector similarity, merged with Reciprocal Rank Fusion), both with a **strict as-of filter**:

- **Claim retrieval:** over `claims`. Best for "who's linked with whom, and how likely?"
- **Chunk retrieval:** over `article_chunks`. Best for "why?" and "what exactly was said?"

**The as-of rule (non-negotiable):** every retrieval call takes an `as_of` timestamp, and **no row with `published_at > as_of` may ever be returned**. The filter is applied in SQL, not after the fact.

**Reranking:** recency-aware. Newer claims rank higher, and a claim's weight is scaled by its source's reliability.

**Abstention:** if the best evidence is too old (configurable, e.g. > 14 days) or too thin, the answer says so instead of guessing.

---

## 7. Source reliability

Each source and journalist has a **Beta(α, β) posterior**, starting from a weak prior (e.g. α = 1, β = 1, or a prior fitted to the overall hit rate).

- A claim resolves **true** → α += 1 for its source and journalist.
- A claim resolves **false** → β += 1.
- Reliability = α / (α + β), shown with an uncertainty band so a source with 2 hits out of 2 doesn't outrank one with 80 out of 100.

Only **stage-appropriate** claims count. Decide and document how "interest" claims are scored versus "agreed" claims (e.g. only "bid" or later counts as a prediction).

---

## 8. Answer synthesis

- Input: the user question + `as_of` + retrieved claims (with reliability) and/or chunks.
- Output: a briefing grouped by player. Each rumour has a **probability**, the claims behind it, and a **citation for every claim** (article link + source + date).
- Rumour probability is computed from the evidence (claim stages, source reliability, recency), **not invented by the LLM**. The LLM writes the prose around numbers that the code calculates.
- If evidence is stale or thin → abstain and say what's missing.

---

## 9. Evals (the headline of the README)

| Eval | What it measures | How |
|---|---|---|
| Claim extraction | Precision / recall / F1 of extracted claims | Against 100 hand-labelled articles (grow to 300) |
| Retrieval | Recall@10, nDCG@10 | 150 entity + time queries with known relevant claims |
| Claims vs chunks | Which path answers which kind of question better | Same query set on both paths; chunk sizes 256 / 512 / 1024 tokens |
| Citation faithfulness | Does each cited claim actually say what the answer says? | Automated check + manual spot checks |
| Abstention | Abstains when it should, answers when it can | Labelled set of answerable vs unanswerable queries |
| Calibration | Do 70% rumours come true ~70% of the time? | **Brier score** vs a naive baseline (e.g. "every rumour is 30% likely") on backtested past windows |
| Leakage | No future data ever retrieved | pytest that fails if any retrieved row is newer than `as_of` |

Every eval run is logged to `eval_runs` with its config, so results are reproducible and comparable.

**Backtesting:** replay 2–3 past transfer windows day by day using only data up to each day, then score the predictions against what actually happened.

---

## 10. API (FastAPI)

```
POST /ask                 { question, as_of? }        → briefing JSON
GET  /claims              ?player=&club=&as_of=       → claims list
GET  /sources/leaderboard ?as_of=                     → reliability table
GET  /players/{id}        ?as_of=                     → player rumour timeline
GET  /health
```

---

## 11. Frontend (Next.js) written in javascript not typescript

- **Ask page:** question box, briefing with cited claims, a probability bar per rumour.
- **Time-travel slider:** sets `as_of` on every request.
- **Source leaderboard:** sources and journalists ranked by reliability, with uncertainty.
- **Player page:** a timeline of every claim about a player, coloured by outcome.
- Clean, fast and mobile-friendly. No heavy UI library needed.

---

## 12. Production bar

- Langfuse trace for every LLM call; cost per query logged.
- A **daily token / cost cap** that stops ingestion when it's hit.
- Nightly ingestion with retries and a dead-letter table for failed articles.
- Config via env vars; secrets never committed.
- `docker compose up` runs everything locally.
- README with architecture diagram, eval table, the leakage story and a demo GIF.

---

## 13. Build order

**Week 1: collect and define**
- [ ] Repo, Docker Compose (Postgres + pgvector), FastAPI skeleton, Alembic.
- [ ] **Collector running daily (day 1 priority, so the January 2027 window is captured).**
- [ ] `DESIGN.md`: claim tuple definition, stage definitions, scoring rules.
- [ ] Hand-label 100 articles with their claims (the extraction eval set).

**Week 2: extract and resolve**
- [ ] Claim extraction with structured output; measure F1; iterate on prompt and model, logging each attempt.
- [ ] Entity resolution: Wikidata alias tables + fuzzy matching.

**Week 3: dedupe and retrieve**
- [ ] MinHash dedup with original-source credit.
- [ ] Hybrid claim retrieval with the as-of filter **+ the leakage test**.
- [ ] Article chunking + hybrid chunk retrieval.

**Week 4: ground truth and reliability**
- [ ] Ground-truth transfers for past windows.
- [ ] Claim resolution + Beta reliability.
- [ ] Backtest harness: replay past windows day by day.

**Week 5: answers and evals**
- [ ] Synthesis with citations, recency reranking and abstention.
- [ ] Citation-faithfulness, abstention, Brier score and claims-vs-chunks evals.

**Week 6: ship**
- [ ] Next.js frontend (ask page, slider, leaderboard, player page).
- [ ] Cost caps, tracing, deploy to a VPS.
- [ ] README with eval table + demo GIF.

---

## 14. Rules for the AI assistant (read this, Cursor)

- **I'm building this to learn and to explain it in interviews.** Explain your reasoning before large changes. Prefer small, reviewable steps over big rewrites.
- **Do NOT write these yourself. I will hand-write them; you may explain the logic**
  1. The **as-of retrieval filter** and its **leakage test**.
  2. The **Beta reliability update**.
- Ask before adding a new dependency.
- Every new pipeline stage gets at least one test.
- Never hard-code API keys; use env vars.
- Keep the probability maths in code, never in LLM prompts.
- When unsure about scope, check this file. If something here seems wrong, say so instead of silently changing it. more importantly lets build and learn from this togehter mate