"""Admin-only inputs; do not expose recording flags or arbitrary snapshots."""
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from typing import Literal
from common.schema import OnboardingRequest

class PreviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,allow_inf_nan=False)
    preview_id:str=Field(min_length=1,max_length=120)
    snapshot_id:str|None=None
    refresh_snapshot:bool=False
    persona_scores:dict[str,float]=Field(default_factory=dict)
    recent_clicks:list[str]=Field(default_factory=list,max_length=200)
    target_audience:Literal['all','men','women']='all'
    top_n:StrictInt=Field(default=20,ge=1,le=100)
    personalization_weight:float|None=Field(default=None,ge=0,le=5)
    price_weight:float|None=Field(default=None,ge=0,le=5)
    diversity_weight:float|None=Field(default=None,ge=0,le=5)
    freshness_weight:float|None=Field(default=None,ge=0,le=5)
    exploration_weight:float|None=Field(default=None,ge=0,le=5)

class CompareRequest(OnboardingRequest):
    allow_ai:bool=True
