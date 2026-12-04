"""Registered season and bound photo visibility; never warmth or wear approval."""
from api_gateway.outfit_observations import observation,VERSION


def item_context(item,season):
    result={};record=observation(item)
    if season:
        tags=item.get('season',[])
        result['season_registration']={'requested':season,'registered':tags,
            'status':'listed' if season in tags else 'not_listed' if tags else 'unknown',
            'sleeve':item.get('sleeve'),'thickness':item.get('thickness'),
            'scope':'registered_attributes_not_warmth_or_outfit_suitability'}
    if record and record.get('whole_garment_visible') is False:
        result['outfit_visual_context']={'whole_garment_visible':False,'reason':record['visibility_reason'],
            'observation_version':VERSION,'image_sha256':record['image_sha256'],
            'outfit_excluded':False,'next_action':'view_seller_or_replace_this_slot'}
    return result
