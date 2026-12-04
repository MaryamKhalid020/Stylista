from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from schemas.clothing import ClothingItemResponse
from schemas.outfit import OutfitOccasion


class RecommendationRequest(BaseModel):
    # Built-in occasions or the user's own (e.g. "Mehndi", "Gym").
    occasion: str | None = Field(default=None, max_length=50)

    @field_validator("occasion")
    @classmethod
    def clean_occasion(cls, value: str | None) -> str | None:
        cleaned = " ".join((value or "").split())
        return cleaned or None

    max_results: int = Field(default=5, ge=1, le=20)
    piece_counts: list[int] = Field(default_factory=lambda: [2, 3, 4])

    @field_validator("piece_counts")
    @classmethod
    def check_piece_counts(cls, value: list[int]) -> list[int]:
        cleaned = sorted(set(value))
        if not cleaned or any(count not in (2, 3, 4) for count in cleaned):
            raise ValueError("piece_counts may only contain 2, 3 and/or 4.")
        return cleaned


class RecommendationEntry(BaseModel):
    item_ids: list[int]
    labels: list[str]
    categories: list[str]
    piece_count: int
    template: str = ""
    style: str = ""
    model_class: int
    model_probability: float
    rule_score: float = 0.0
    category_key: str = ""
    rank_score: float
    reasons: list[str]


class RecommendationResponse(BaseModel):
    recommendations: list[RecommendationEntry]
    message: str
    candidates_checked: int
    skipped_item_ids: list[int]
    occasion: str | None = None
    note: str = (
        "Built from Stylista outfit templates (desi, western, fusion), ranked by "
        "colour/pattern/formality rules and the compatibility model, plus occasion "
        "and your feedback. "
        "Model values are estimates, not a guaranteed style percentage."
    )


FeedbackAction = Literal["like", "dislike", "clear", "not_for_occasion", "good_for_occasion"]


class FeedbackRequest(BaseModel):
    item_ids: list[int] = Field(min_length=2, max_length=10)
    liked: bool | None = Field(
        default=None, description="Legacy: true = like, false = dislike, null = clear"
    )
    action: FeedbackAction | None = None
    occasion: str | None = Field(default=None, max_length=50)
    template: str | None = Field(default=None, max_length=100)
    style: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def resolve_action(self) -> "FeedbackRequest":
        if self.action is None:
            self.action = (
                "clear" if self.liked is None else "like" if self.liked else "dislike"
            )
        if self.action in ("not_for_occasion", "good_for_occasion") and not (
            self.occasion and self.occasion.strip()
        ):
            raise ValueError("Choose the occasion this feedback is about.")
        return self


class FeedbackResponse(BaseModel):
    item_ids: list[int]
    liked: bool | None = None
    action: str = ""


class InspirationMatch(BaseModel):
    item_id: int
    label: str
    category: str
    similarity: float
    match_type: str


class InspirationGroup(BaseModel):
    category: str
    best_similarity: float
    has_close_match: bool
    matches: list[InspirationMatch]


class InspirationResponse(BaseModel):
    groups: list[InspirationGroup]
    suggested_outfit_item_ids: list[int]
    message: str = ""
    note: str = (
        "Similarity compares overall look (colour, shape, style); it does not "
        "identify brand, fabric or texture."
    )


class CategorySuggestion(BaseModel):
    category_id: int
    category_name: str
    confidence: float


class CategoryDetectionResponse(BaseModel):
    suggestions: list[CategorySuggestion]
    color_hex: str
    color_name: str | None = None
    item_name: str | None = None
    formality: str | None = None
    needs_review: bool = False
    note: str


class AutoDetection(BaseModel):
    model_label: str
    category_confidence: float
    needs_review: bool
    alternatives: list[CategorySuggestion]
    busy: float
    formality: str


class AutoClothingResponse(BaseModel):
    item: ClothingItemResponse
    detection: AutoDetection
