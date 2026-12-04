"""SPEC 8.4, driven entirely by the registry's rules/defaults."""
import json
from pathlib import Path
from common import ai_gateway

TOTAL=100
KEYWORD_BONUS=18
PROMPT_DIR=Path(__file__).resolve().parents[1]/"common/prompts"


def normalize(scores,registry):
    values={k:max(0,float(scores.get(k,0))) for k in registry["onboarding"]["default_scores"]}
    # Registry can add personas beyond the nonzero defaults.
    values.update({p["key"]:max(0,float(scores.get(p["key"],0))) for p in registry["personas"]})
    total=sum(values.values())
    if not total:return {p["key"]:registry["onboarding"]["default_scores"].get(p["key"],0) for p in registry["personas"]}
    rounded={k:round(v/total*TOTAL) for k,v in values.items()}
    best=max(values,key=values.get);rounded[best]+=TOTAL-sum(rounded.values())
    return rounded


def analyze(payload,registry,details=False,allow_ai=True):
    rules=registry["onboarding"];scores={p["key"]:0 for p in registry["personas"]}
    for field,choices in rules["questions"].items():
        for key,value in choices.get(payload.get(field),{}).items():scores[key]+=value
    text=payload.get("description","").casefold();hits=0;keyword_hits=[]
    for key,words in rules["keywords"].items():
        for word in words:
            occurrences=text.count(word)
            scores[key]+=KEYWORD_BONUS*occurrences;hits+=occurrences
            if occurrences:keyword_hits.append({"persona":key,"keyword":word,"occurrences":occurrences})
    result=normalize(scores,registry);rule_scores=dict(result);source="rule";fallback=None
    if allow_ai and text.strip() and not hits:
        keys=list(scores)
        schema=json.loads((PROMPT_DIR/"onboarding.schema.json").read_text(encoding="utf-8"))
        score_schema=schema.pop("$defs")["score"]
        schema.update(required=keys,properties={k:dict(score_schema) for k in keys})
        prompt=(PROMPT_DIR/"onboarding.txt").read_text(encoding="utf-8")+json.dumps({"description":text,"personas":[{k:v for k,v in p.items() if k!="color"} for p in registry["personas"]]},ensure_ascii=False)
        try:
            generated=ai_gateway.complete_json(prompt,schema)
            if sum(generated.values())!=TOTAL:raise ai_gateway.AIInvalidOutput("persona_total")
            result=normalize({k:(result[k]+generated[k])/2 for k in keys},registry);source="rule+ai"
        except (ai_gateway.AIUnavailable,ai_gateway.AIInvalidOutput) as error:fallback=str(error)
    output={"persona_scores":result,"source":source,"target_audience":payload.get("target_audience","all"),
            "ai_fallback":fallback,
            "preferred_fit":payload.get("fit_pref") if payload.get("fit_pref") in ("slim","regular","over") else None} 
    if payload.get('newness_pref') is not None:output['ignored_fields']=['newness_pref']
    if details:output.update(rule_scores=rule_scores,final_scores=result,keyword_hits=keyword_hits,
                             raw_rule_scores=scores,ai_eligible=bool(text.strip() and not hits),
                             ai_allowed=allow_ai)
    return output



def interests(scores,registry):
    result={}
    for p in registry["personas"]:
        for k,v in p["interest"].items():result[k]=result.get(k,0)+scores.get(p["key"],0)/TOTAL*v
    return {k:round(v) for k,v in result.items() if round(v)>0}
