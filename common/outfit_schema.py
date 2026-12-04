from typing import Literal
from common.style_schema import StyleContext
from pydantic import BaseModel,ConfigDict,Field,StrictInt

class OutfitRequest(StyleContext):
    model_config=ConfigDict(extra='forbid',strict=True)
    user_id:str=Field(min_length=1,max_length=200)
    budget:StrictInt=Field(gt=0)
    set_count:StrictInt=Field(default=3,ge=1,le=5)
    query:str=Field(default='',max_length=200)
    target_audience:Literal['all','men','women','unisex']='all'
    season:Literal['spring','summer','fall','winter']|None=None
    include_outer:Literal['auto','yes','no']='auto'
    anchor_item_id:str|None=None
    top_requirement:Literal['thin_long_sleeve']|None=None

class OutfitSwapRequest(StyleContext):
    model_config=ConfigDict(extra='forbid',strict=True)
    user_id:str=Field(min_length=1,max_length=200)
    outfit_request_id:str|None=Field(default=None,max_length=100)
    budget:StrictInt=Field(gt=0)
    item_ids:list[str]=Field(min_length=2,max_length=3)
    swap_slot:Literal['top','bottom','outer']
    exclude_item_ids:list[str]=Field(default_factory=list,max_length=1000)
    limit:StrictInt=Field(default=6,ge=1,le=50)
    target_audience:Literal['all','men','women','unisex']='all'
    season:Literal['spring','summer','fall','winter']|None=None
    top_requirement:Literal['thin_long_sleeve']|None=None
