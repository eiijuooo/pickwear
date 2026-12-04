"""M2 internal contracts; gateway personalization remains outside this module."""
from typing import Literal
from common.style_schema import StyleContext
from pydantic import BaseModel, ConfigDict, Field, StrictInt

MAX_QUERY_LENGTH = 200
MAX_TOP_K = 200
DEFAULT_TOP_K = 10
MAX_CROSS_IDS = 200


class ParsedQuery(BaseModel):
    raw: str
    colors: list[str] = Field(default_factory=list)
    excluded_colors: list[str] = Field(default_factory=list)
    color_notices: list[dict] = Field(default_factory=list)
    condition_conflicts: list[dict] = Field(default_factory=list)
    categories_l2: list[str] = Field(default_factory=list)
    category_l1: str | None = None
    season: list[str] | None = None
    fit: str | None = None
    gender: str | None = None
    price_min: int | None = None
    price_max: int | None = None
    situation: str | None = None
    preferred_terms: list[str] = Field(default_factory=list)
    avoid_terms: list[str] = Field(default_factory=list)
    residual: str = ""
    sources: dict[str, str] = Field(default_factory=dict)


class SearchRequest(StyleContext):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(default="", max_length=MAX_QUERY_LENGTH)
    image_base64: str | None = None
    top_k: StrictInt = Field(default=DEFAULT_TOP_K, ge=1, le=MAX_TOP_K)
    target_audience: Literal["men", "women", "unisex"] | None = None


class CrossRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    item_ids: list[str] = Field(min_length=1, max_length=MAX_CROSS_IDS)


class RecommendRequest(StyleContext):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    user_id: str = Field(min_length=1, max_length=200)
    top_n: StrictInt = Field(default=10, ge=1, le=100)
    recent_clicks: list[str] = Field(default_factory=list, max_length=200)
    session_interest: dict[str, float] = Field(default_factory=dict)
    preferred_terms: list[str] = Field(default_factory=list, max_length=100)
    avoid_terms: list[str] = Field(default_factory=list, max_length=100)
    persona_hint: str | None = None
    persona_scores: dict[str, float] = Field(default_factory=dict)
    target_audience: Literal["all", "men", "women", "unisex"] = "all"
    preferred_fit: Literal["slim", "regular", "over"] | None = None
    personalization_weight: float | None = Field(default=None, ge=0, le=5)
    price_weight: float | None = Field(default=None, ge=0, le=5)
    diversity_weight: float | None = Field(default=None, ge=0, le=5)
    freshness_weight: float | None = Field(default=None, ge=0, le=5)
    exploration_weight: float | None = Field(default=None, ge=0, le=5)
    record_impressions: bool = True


class SearchCandidate(BaseModel):
    # Accept the complete M2 result row, but only trust its ID and search score.
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)
    item_id: str
    score: float | None = None


class RerankRequest(RecommendRequest):
    candidates: list[SearchCandidate] = Field(max_length=200)


class OnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    user_id: str = Field(min_length=1,max_length=200)
    target_audience: Literal["all","men","women"] = "all"
    fit_pref: Literal["regular","over","slim","any"] = "any"
    color_pref: Literal["neutral","colorful","any"] = "any"
    price_pref: Literal["low","medium","high","any"] = "any"
    # Accepted only for old clients; never used as a preference signal.
    newness_pref: Literal["new","basic","any"] | None = None
    description: str = Field(default="",max_length=1000)


class SelectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
    user_id: str = Field(min_length=1,max_length=200)
    persona: str | None = None
    persona_scores: dict[str,float] = Field(default_factory=dict)


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    user_id: str = Field(min_length=1,max_length=200)
    event_type: Literal["view","click","cart","purchase","outfit_pick","search","image_error"]
    item_id: str | None = None
    query: str | None = Field(default=None,max_length=200)
    request_id: str | None = None
    event_id: str | None = Field(default=None,max_length=200)


class PublicSearchRequest(SearchRequest):
    target_audience: Literal['all','men','women','unisex'] = 'all'


class PersonalizedSearchRequest(PublicSearchRequest):
    user_id: str = Field(min_length=1,max_length=200)
    personalization_weight: float = Field(default=0.7,ge=0,le=1,allow_inf_nan=False)


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    user_id: str = Field(min_length=1,max_length=200)
    item_ids: list[str] = Field(min_length=1,max_length=20)
    context: str = Field(default="",max_length=1000)
    result_request_id: str | None = Field(default=None,max_length=200)
