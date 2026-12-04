"""Opt-in public profile and request guards. UUID is identification, not authentication."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StyleContext(BaseModel):
    preference_mode: Literal['legacy', 'style_v2'] = 'legacy'
    style_ids: list[str] = Field(default_factory=list, max_length=2)
    policy_version: str | None = None
    label_version: str | None = None
    expected_feature_version: int | None = Field(default=None, ge=0)
    expected_catalog_version: str | None = None


class StyleSelect(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    user_id: str
    target_audience: Literal['men', 'women', 'unisex']
    style_ids: list[str] = Field(max_length=2)
    expected_feature_version: int = Field(ge=0)
    policy_version: str
    label_version: str
    @field_validator('user_id')
    @classmethod
    def uuid_id(cls, value):
        UUID(value)
        return value
