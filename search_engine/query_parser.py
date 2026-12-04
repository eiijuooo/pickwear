"""Pure Q2 parser. Recognized spans are retained internally for attribute-mode masking."""
import re
from common.schema import ParsedQuery
from search_engine.color_intent import classify
from common.search_terms import (COLOR_QUERY_TERMS, GENDER_TERMS, FIT_TERMS, SEASON_TERMS,
    GENERAL_CATEGORY_TERMS, L2_PARENT, L2_TERMS, AMBIGUOUS_PREFERENCE,
    SPECIFIC_SUPERSEDES, STOP_WORDS, SITUATIONS)

WON_PER_MAN = 10000
PRICE_BAND_WIDTH = 9999
WHOLE_WORD_TERMS = {"진", "티", "탑"}
PRICE_PATTERNS = (
    ("range", r"(\d+(?:\.\d+)?)\s*(?:만\s*원?)?\s*[~～\-]\s*(\d+(?:\.\d+)?)\s*만\s*원?"),
    ("band", r"(\d+(?:\.\d+)?)\s*만\s*원?\s*대"),
    ("bound", r"(\d+(?:\.\d+)?)\s*(만\s*원?|원)\s*(이하|미만|까지|이상)"))


def hits(text, dictionary):
    found = []
    for value, words in dictionary.items():
        for word in words:
            pattern = re.escape(word.casefold())
            if word.isascii():
                pattern = r"(?<![a-z])" + pattern + r"(?![a-z])"
            elif word in WHOLE_WORD_TERMS:
                pattern = r"(?<!\w)" + pattern + r"(?!\w)"
            for match in re.finditer(pattern, text):
                if word == "퍼" and match.start() and text[match.start()-1] == "점":
                    continue
                found.append((match.start(), match.end(), value, word))
    return [h for h in found if not any(a <= h[0] and b >= h[1] and b-a > h[1]-h[0]
                                       for a,b,_,_ in found)]


def parse_details(raw):
    result = ParsedQuery(raw=raw).model_dump()
    text = raw.casefold()
    spans = []

    def consume(found, field):
        nonlocal text
        chars = list(text)
        for start, end, *_ in found:
            chars[start:end] = " " * (end-start)
            spans.append((start, end, field))
        text = "".join(chars)

    def set_field(field, value):
        result[field] = value
        result["sources"][field] = "rule"

    for kind, pattern in PRICE_PATTERNS:
        for match in list(re.finditer(pattern, text)):
            amount = int(float(match[1]) * (1 if kind == "bound" and match[2] == "원" else WON_PER_MAN))
            if kind == "range":
                set_field("price_min", amount)
                set_field("price_max", int(float(match[2])*WON_PER_MAN))
            elif kind == "band":
                set_field("price_min", amount)
                set_field("price_max", amount + PRICE_BAND_WIDTH)
            else:
                set_field("price_min" if match[3] == "이상" else "price_max", amount)
            consume([(match.start(), match.end())], "price")
    for field, dictionary in (("gender", GENDER_TERMS),):
        found = hits(text, dictionary)
        if found:
            values = list(dict.fromkeys(h[2] for h in sorted(found)))
            set_field(field, values if field == "colors" else values[0])
            consume(found, field)
    color_values, color_spans = classify(text, hits(text, COLOR_QUERY_TERMS))
    for field,value in color_values.items():
        if value:
            set_field(field,value)
    for start,end,field in color_spans:
        consume([(start,end)],field)
    general = hits(text, GENERAL_CATEGORY_TERMS)
    parents = {h[2] for h in general}
    found = hits(text, L2_TERMS)
    selected = []
    for h in found:
        same = [v for v in found if v[:2] == h[:2]]
        contextual = [v for v in same if L2_PARENT[v[2]] in parents]
        pool = contextual or same
        preferred = AMBIGUOUS_PREFERENCE.get(h[3])
        chosen = next((v for v in pool if v[2] == preferred), pool[0])
        if h == chosen:
            selected.append(h)
    labels = list(dict.fromkeys(h[2] for h in sorted(selected)))
    removed = set().union(*(SPECIFIC_SUPERSEDES.get(label, set()) for label in labels))
    labels = [label for label in labels if label not in removed]
    if labels:
        set_field("categories_l2", labels)
        label_parents = {L2_PARENT[label] for label in labels}
        if len(label_parents) == 1:
            set_field("category_l1", next(iter(label_parents)))
        consume(found, "categories_l2")
    if general:
        if not labels and len(parents) == 1:
            set_field("category_l1", next(iter(parents)))
        consume(general, "category_l1")
    for field, dictionary in (("fit", FIT_TERMS), ("season", SEASON_TERMS)):
        found = hits(text, dictionary)
        if found:
            values = list(dict.fromkeys(v for h in sorted(found) for v in h[2].split("+")))
            set_field(field, values if field == "season" else values[0])
            consume(found, field)
    found = hits(text, {key: value["terms"] for key,value in SITUATIONS.items()})
    if found:
        situation = sorted(found)[0][2]
        set_field("situation", situation)
        set_field("preferred_terms", list(SITUATIONS[situation]["preferred"]))
        set_field("avoid_terms", list(SITUATIONS[situation]["avoid"]))
        consume(found, "situation")
    for match in list(re.finditer(r"(?<!\w)(?:" + "|".join(STOP_WORDS) + r")(?!\w)", text)):
        consume([(match.start(), match.end())], "stop")
    result["residual"] = " ".join(text.split())
    return result, spans


def parse_query(raw):
    return parse_details(raw)[0]
