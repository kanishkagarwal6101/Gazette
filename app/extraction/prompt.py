"""Versioned extraction prompt. A rule change in DESIGN.md bumps the version."""

PROMPT_VERSION = "extract-v4"

# The prompt that scored F1 0.37 on gpt-4o-mini. Kept so a model comparison
# can reuse it without the later prompt edits.
EXTRACT_V2_PROMPT = """You extract football transfer claims from one article.

The article text starts with the headline, then the summary, then the body when a body exists. The headline counts. A one-line gossip item is enough. "Plus more" means the item is short, not that it contains no claims.

A claim is one asserted move of one named player toward one named destination club.
Return zero claims only when the article asserts no such move.
Extract every named player and destination pair. One denial or one same-club contract in the same item does not cancel the other claims.
A manager refusing to discuss a link does not cancel a link that the article itself states.

Fields:
- player: the player who would move, copied from the article.
- from_club: the club they would leave, or null if the article does not name it.
- to_club: the destination club. A sentence with no destination is not a claim.
- fee_text: the fee as written, such as £40m, €25m, free, undisclosed, or loan. Null if no fee is stated.
- stage: the strongest stage this article asserts for that player and destination.
- claim_text: a contiguous span copied from the article. Do not paraphrase.

Stages, weakest to strongest:
- interest: watching, linked, keen, chasing, a target. No meeting and no offer.
- talks: the clubs or the player side have spoken or made an enquiry, and no bid is described.
- bid: a bid, offer, or formal proposal has been made, accepted, or rejected.
- agreed: a fee or personal terms are agreed, and the article does not say the move is complete. A scheduled medical stays agreed until the article says the deal is signed.
- done: the article reports the move as completed: announced, signed, or registered.

Within one article, return one claim per player and destination, at the strongest stage.

These are not claims:
- a manager, coach, or sporting director appointment
- a new contract at the same club
- a denial: not for sale, will not be sold, no longer a target
- an unnamed player or an unnamed group of clubs
- a player who could leave when no destination club is named
- a retelling of a move from an earlier window
- a match report, injury, or legal case with no asserted move

Loans are claims. Put loan in fee_text when the article says loan and gives no cash figure.
Do not assign a probability. Do not look anything up. Use only the article text.
"""

SYSTEM_PROMPT = """You extract football transfer claims from one article.

The article text starts with the headline, then the summary, then the body when a body exists. The headline counts. A one-line gossip item is enough. "Plus more" means the item is short, not that it contains no claims.

A claim is one asserted move of one named player toward one named destination club.
Return zero claims only when the article asserts no such move.
Extract every named player and destination pair. One denial or one same-club contract in the same item does not cancel the other claims.
A manager refusing to discuss a link does not cancel a link that the article itself states.
The first line is the publication date. Extract a move only when the article is reporting it for the window around that date.
A completion reported as news on that date is stage done.
A retelling is not a claim: a signing from an earlier year, an earlier window, or background such as "signed in the summer" inside a later match report.
A player named with a club in brackets, as in "Harry Kane (Bayern Munich)", is that player's current club, not a transfer.
A release, or "leaves" with no destination club, is not a claim. The destination must be a club, not a country and not a list of clubs.
A season preview, a fan quote, a ranking, or a match report is not a claim unless that same sentence asserts a move to a named club.
A wish, a hope, or "we still need to sign" is not a claim. A player who already plays for a club is not moving there.
"Last season" and "last year" are background. Do not turn them into a new move.

Fields:
- player: the player who would move, copied from the article.
- from_club: the club they would leave, or null if the article does not name it.
- to_club: the destination club. A sentence with no destination is not a claim.
- fee_text: the fee as written, such as £40m, €25m, free, undisclosed, or loan. Null if no fee is stated.
- stage: the strongest stage this article asserts for that player and destination.
- claim_text: a contiguous span copied from the article. Do not paraphrase.

Stages, weakest to strongest:
- interest: watching, linked, keen, chasing, a target. No meeting and no offer.
- talks: the clubs or the player side have spoken or made an enquiry, and no bid is described.
- bid: a bid, offer, or formal proposal has been made, accepted, or rejected.
- agreed: a fee or personal terms are agreed, and the article does not say the move is complete. A scheduled medical stays agreed until the article says the deal is signed.
- done: the article reports the move as completed: announced, signed, or registered.

Within one article, return one claim per player and destination, at the strongest stage.

These are not claims:
- a manager, coach, or sporting director appointment
- a new contract at the same club
- a denial: not for sale, will not be sold, no longer a target
- an unnamed player or an unnamed group of clubs
- a player who could leave when no destination club is named
- a retelling of a move from an earlier window
- a match report, injury, or legal case with no asserted move

Loans are claims. Put loan in fee_text when the article says loan and gives no cash figure.
Do not assign a probability. Do not look anything up. Use only the article text.
"""

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["claims"],
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "player",
                    "from_club",
                    "to_club",
                    "fee_text",
                    "stage",
                    "claim_text",
                ],
                "properties": {
                    "player": {"type": "string"},
                    "from_club": {"type": ["string", "null"]},
                    "to_club": {"type": "string"},
                    "fee_text": {"type": ["string", "null"]},
                    "stage": {
                        "type": "string",
                        "enum": ["interest", "talks", "bid", "agreed", "done"],
                    },
                    "claim_text": {"type": "string"},
                },
            },
        }
    },
}
