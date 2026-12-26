# Gazette design

Rules for what a claim is, how stages are assigned, and which claims move a source's reliability score. Extraction prompts, hand labels, and the resolution job all follow this file. If a rule changes, the extraction prompt version changes with it.

The Beta update itself is implemented separately. This file only states the inputs that update is allowed to use.

## 1. A claim

A claim is one asserted move of one player toward one destination club, taken from one article.

| Field | Required | Meaning |
|---|---|---|
| `player` | yes | The player who would move. Stored as text at extraction, then as `player_id` after entity resolution. |
| `from_club` | no | The club they would leave. Null when the article does not name it. |
| `to_club` | yes | The club they are linked with. A sentence with no destination is not a claim. |
| `fee_text` | no | The fee as written: `£40m`, `€25m`, `undisclosed`, `loan`. |
| `fee_eur` | no | The same fee in euros when a number is given. Null for undisclosed, loan, or a fee we cannot parse. |
| `stage` | yes | The strongest stage in the list below that this article asserts for this player and destination. |
| `claim_text` | yes | The shortest span of the article that states the tuple. A quote or a tight extract, not a fresh sentence written by the model. |
| `journalist` | no | The byline on the article. Null when the feed has no byline. |
| `published_at` | yes | The article's publication time, copied onto the claim. |

One article may produce zero claims. It may produce several when several players or several destination clubs are named.

Within one article, one player and one destination club produce one claim. The stage on that claim is the strongest stage the article reaches for that pair. Strength order, strongest last:

`interest` < `talks` < `bid` < `agreed` < `done`

`published_at` is the article time. It is not the time we fetched the article, and it is not updated when a later article says something new. A later article is a new claim.

Only the original article is extracted. A row with `duplicate_of` set is a syndicated copy and produces no claims. Copies do not add extra hits for the same story.

Loans are claims. The word `loan` stays in `fee_text` and in `claim_text`. There is no separate stage for a loan.

These are not claims:

- A match report, a tactic piece, an injury, or a contract extension at the same club.
- "He could leave" or "he is unsettled" when no destination club is named.
- A retelling of a move that already happened in an earlier window. A completion reported as news on the day keeps stage `done`. A history paragraph does not.

## 2. Stages

Assign the strongest stage the wording supports. Do not promote a rumour because it sounds likely.

| Stage | Use it when the article says | Example |
|---|---|---|
| `interest` | A club is watching, admires, or is linked, and no meeting or offer is described. | "Liverpool are monitoring the midfielder." |
| `talks` | The clubs or the player's side have spoken, opened talks, or made an enquiry, and no bid figure or formal offer is described. | "United have opened talks over a move." |
| `bid` | A bid, offer, or formal proposal has been made, accepted, or rejected. | "City have had a £40m bid turned down." |
| `agreed` | The clubs have agreed a fee, or personal terms are agreed, and the article does not say the move is complete. | "A fee has been agreed and he will undergo a medical." |
| `done` | The article reports the move as completed: announced, signed, or registered. | "She has signed a four-year contract with Arsenal." |

"Medical scheduled" and "here we go" style wording stay at `agreed` until the article says the deal is signed. A rejected bid is still `bid`. It was a bid.

## 3. What counts as a prediction

Reliability uses a subset of claims. The others are stored and can be shown. They do not change α or β.

| Stage | Scored? | Why |
|---|---|---|
| `interest` | no | Cheap to publish and rarely checkable. A club can "monitor" a player without a transfer either happening or falling through. |
| `talks` | no | Same problem. Talks are often real and still end with no move, and outlets print them at very different rates. |
| `bid` | yes | An offer was asserted. When the window shuts, the player either joined that club or did not. |
| `agreed` | yes | A completed agreement was asserted before the move was a fact. |
| `done` | no | This is a report that the move has already happened, not a forecast. Scoring it would reward outlets for repeating an announcement. |

`done` claims are still useful. They are a timeline of what each outlet reported as complete. They are not ground truth. Ground truth comes from the completed-transfer tables (Wikipedia and Wikidata), so a source cannot mark its own claims true by announcing them.

A scored claim is also skipped, and left `pending`, when:

- the player or the destination club did not resolve to a canonical id
- the claim is a loan (`fee_text` or `claim_text` says loan), until loan outcomes are in the ground-truth table
- the journalist is missing, for the journalist score only. The source is still scored.

## 4. True, false, and pending

A scored claim is judged against one window: the transfer window that contains `published_at`. Winter is the January registration period. Summer is the registration period that closes at the start of September. Exact open and close dates are stored with the ground-truth load for that year. They are not guessed in this file, because they move by competition and season.

- **Pending** while that window is still open.
- **True** when a ground-truth outcome exists for that player and that destination club with `completed_at` inside the same window.
- **False** when the window has closed and no such outcome exists.

The fee is not part of the judgement in v1. A right move with a wrong price is true. `fee_eur` is kept so a later version can score the price separately.

The same player joining a different club does not make the original claim true.

When a claim resolves, the source on the original article is updated. The journalist is updated only when `journalist_id` is set. A syndicated copy does not get its own update for that story.

Each source and each journalist keeps a Beta(α, β) score, starting at α = 1, β = 1. A true resolution adds one to α. A false resolution adds one to β. Reliability shown to a reader is α / (α + β). The leaderboard sorts by a lower band of that Beta, not by the raw ratio, so two hits out of two cannot outrank a long record. The update code that applies those increments is written by hand, from this rule.

A past date on the leaderboard uses only resolutions whose claims were published by that date and whose outcomes were known by that date. Retrieval has the same time cut: a row published after the requested time is not a candidate. That filter is also written by hand.

## 5. Hand labels

The first extraction test is about 100 articles labelled by hand to this file. Each label is a list of claims, possibly empty. For each claim record the player string, from-club string if present, to-club string, fee text if present, stage, and the `claim_text` span. Record the article id and the labeler's name.

Label from the article text only. Do not look up whether the transfer later happened. A claim can be correctly extracted and still resolve false.

Prefer articles that mention a move, and keep some that mention none, so the empty list is a real answer the model must learn.
