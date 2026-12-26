"""The claim shape the extractor must return, matching DESIGN.md."""

from typing import Literal

from pydantic import BaseModel, Field

Stage = Literal["interest", "talks", "bid", "agreed", "done"]
STAGE_RANK = {"interest": 0, "talks": 1, "bid": 2, "agreed": 3, "done": 4}


class ExtractedClaim(BaseModel):
    player: str = Field(min_length=1)
    from_club: str | None = None
    to_club: str = Field(min_length=1)
    fee_text: str | None = None
    stage: Stage
    claim_text: str = Field(min_length=1)


class ExtractionResult(BaseModel):
    claims: list[ExtractedClaim]
