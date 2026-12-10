"""Observed query attributes refine retrieval; product facts remain catalog facts."""
import hashlib
import re

from jsonschema import Draft202012Validator
from common.ai_gateway import image_input, AIUnavailable, AIInvalidOutput
from search_engine.photo_contract import PROMPT, SCHEMA, VERSION
from search_engine.photo_color import families, product_family

KNIT_CATEGORY = '니트/스웨터'
COLOR_NAMES = {'green':'그린','khaki':'카키','olive':'올리브','navy':'네이비','blue':'블루',
    'charcoal':'차콜','gray':'그레이','black':'블랙','white':'화이트','ivory':'아이보리',
    'beige':'베이지','brown':'브라운','red':'레드','pink':'핑크','purple':'퍼플',
    'yellow':'옐로','orange':'오렌지'}
NECK_NAMES = {'crew':'라운드넥','v':'브이넥','henley':'헨리넥','turtleneck':'터틀넥',
    'mock':'모크넥','collared':'칼라넥','hood':'후드'}
NECK_PATTERNS = {
    'henley':r'헨리|henley', 'v':r'브이넥|브이\s*넥|v[\s_-]*neck',
    'mock':r'모크|mock|하프\s*넥|half[\s_-]*neck|반목',
    'turtleneck':r'터틀|turtle|폴라(?!\s*플리스)', 'collared':r'카라|칼라\s*니트|폴로|polo|collar',
    'half_zip':r'half[\s_-]*zip|하프\s*집업|반\s*집업',
    'hood':r'후드|hood', 'crew':r'라운드|round|크루\s*넥|crew[\s_-]*neck'}
FAILURES = (AIUnavailable, AIInvalidOutput, ValueError, OSError, TimeoutError)
CARDIGAN_NAME = re.compile(r'가디건|카디건|cardigan',re.I)


def observe(ai, image, config, disabled=False):
    base={'source':'photo_attribute_analysis','contract':VERSION,
        'input_sha256':hashlib.sha256(image_input(image)).hexdigest(),
        'policy_version':config['version'],'policy_sha256':config['sha256'],
        'family':None,'family_label':None,'category':{'value':None,'status':'not_observed'},
        'neckline':{'value':None,'label':None,'status':'not_observed'},'crop_used_for_embedding':False}
    if disabled or not hasattr(ai,'observe_photo'):
        return {**base,'status':'uncertain','reason':'photo_analysis_unavailable'}
    try:
        value=ai.observe_photo(image,PROMPT,SCHEMA)
        Draft202012Validator(SCHEMA).validate(value)
    except FAILURES:
        return {**base,'status':'uncertain','reason':'photo_analysis_unavailable'}
    except Exception as error:
        # Contract rejection is distinct from a successful but uncertain observation.
        if type(error).__name__=='ValidationError':
            return {**base,'status':'uncertain','reason':'photo_analysis_contract_invalid'}
        raise
    if not value['single_garment']:
        return {**base,'status':'uncertain','reason':'target_garment_ambiguous','observation':value}
    color=value['primary_color']; family=families(color,config)
    family=next(iter(family)) if len(family)==1 else None
    category=KNIT_CATEGORY if value['category']=='knit_sweater' else None
    neck=value['neckline'] if value['neckline'] in NECK_NAMES else None
    return {**base,'status':'estimated' if family else 'uncertain','reason':None if family else 'color_uncertain',
        'family':family,'family_label':config['families'][family]['label'] if family else None,
        'primary_color':color,'primary_color_label':COLOR_NAMES.get(color),
        'category':{'value':category,'status':'observed' if category else 'unsupported_or_uncertain'},
        'neckline':{'value':neck,'label':NECK_NAMES.get(neck),'status':'observed' if neck else 'uncertain'},
        'observation':value}


def context(observation, parsed, used, modes, config):
    from search_engine.photo_color import ranking_context
    value=ranking_context(observation,parsed,used,modes)
    if not value:return None
    value.update(category=observation.get('category',{'value':None,'status':'not_observed'}),
                 neckline=observation.get('neckline',{}),semantic=True)
    explicit=bool(parsed.get('categories_l2') or parsed.get('category_l1'))
    category=value['category'].get('value')
    value['category_filter_applied']=bool('image' in used and category and not explicit
                                          and modes['SUB_CATEGORY']!='off')
    value['category_source']='text' if explicit else 'photo' if value['category_filter_applied'] else 'absent'
    value['shape_comparable']=bool(category and (not explicit or parsed.get('categories_l2')==[category]))
    value['color_filter_applied']=False
    value['candidate_limit']=config['semantic']['candidate_limit'] if value['category_filter_applied'] or explicit else None
    return value


def neckline(item):
    matched=[key for key,pattern in NECK_PATTERNS.items() if re.search(pattern,item.get('name',''),re.I)]
    return matched[0] if len(matched)==1 else None


def category_allowed(item,ctx):
    if not ctx or not ctx.get('semantic'):return True
    constrained=ctx.get('category_filter_applied') or ctx.get('text_categories')==[KNIT_CATEGORY]
    if not constrained:return True
    return item.get('category_l2')==KNIT_CATEGORY and not CARDIGAN_NAME.search(item.get('name',''))


def contribution(item, ctx, config):
    evidence=product_family(item,config)
    target_neck=ctx.get('neckline',{}).get('value')
    item_neck=neckline(item)
    comparable=ctx.get('shape_comparable') and item.get('category_l2')==ctx['category'].get('value')
    neck_match=bool(comparable and target_neck and target_neck==item_neck)
    neck_conflict=bool(comparable and target_neck and item_neck and target_neck!=item_neck)
    sem=config['semantic']; color_bonus=0.0
    matched=ctx['ranking_status']=='ready' and evidence['family']==ctx.get('family')
    if matched:
        registered=str(item.get('color') or '').casefold()
        exact=registered==ctx.get('primary_color') or (ctx.get('primary_color')=='charcoal' and evidence['family']=='charcoal')
        color_bonus=sem['exact_color_bonus'] if exact else sem['family_color_bonus']
        if neck_conflict:color_bonus*=sem['neck_conflict_color_factor']
        elif comparable and target_neck and not item_neck:color_bonus*=sem['unknown_neck_color_factor']
    return color_bonus, sem['neckline_bonus'] if neck_match else 0.0, {
        **evidence,'neckline':item_neck,'neckline_source':'explicit_product_name' if item_neck else None,
        'neckline_match':neck_match,'neckline_conflict':neck_conflict,'color_bonus':color_bonus}
