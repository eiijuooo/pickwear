"""Versioned, opt-in style evidence. No AI, legacy persona normalization or price changes."""
import hashlib
import json
import os
from pathlib import Path
from common.style_artifact import load as load_artifact, digest
from common.style_selection import active_ids, selection_context

ROOT = Path(__file__).resolve().parents[1]
MODE = 'style_v2'
MAX_STYLES = 2
MAX_DEGREE = 3
LABEL_THRESHOLD = 2
DEFAULT_BONUS = .02
POLICY_PATH = ROOT / 'persona/style_registry.json'


def enabled():
    return os.environ.get('STYLE_V2_ENABLED') == '1'


def policy():
    return json.loads(POLICY_PATH.read_text(encoding='utf8'))


def audience_matches(item, audience):
    return audience == 'all' or item.get('gender') in ({'unisex'} if audience == 'unisex' else {audience, 'unisex'})


def validate_selection(ids):
    allowed = {s['key'] for s in policy()['styles']}
    if len(ids) > MAX_STYLES or len(set(ids)) != len(ids) or any(s not in allowed for s in ids):
        raise ValueError('invalid_style_selection')
    return sorted(ids)


def calculate(observations, definition=None):
    """Degrees are independent evidence counts, never truth probabilities.

    A counter removes one distinct evidence family, not every support. Minimal
    needs a visible deliberate construction; plainness alone is neutral.
    """
    p = definition or policy()
    present = {k for k, v in observations.items() if v == 'present'}
    visible = {k for k, v in observations.items() if v != 'unobservable'}
    result = {}
    for style in p['styles']:
        support = present & set(style['strong'] + style['support'])
        counter = present & set(style['counter'])
        families = {p['features'][k]['family'] for k in support}
        counter_families = {p['features'][k]['family'] for k in counter}
        degree = min(MAX_DEGREE, max(0, len(families) - len(counter_families)))
        if not support & set(style['strong']):
            degree = min(1, degree)
        if style['key'] == 'minimal' and not present & set(p['scoring']['minimal_gate']):
            degree = min(1, degree)
        result[style['key']] = {'degree': degree, 'support': sorted(support),
                                'counter': sorted(counter), 'families': sorted(families)}
    labels = [k for k, v in result.items() if v['degree'] >= LABEL_THRESHOLD]
    state = ('style_evidence' if labels else 'undeterminable' if not visible
             else 'neutral_basic' if 'plain_surface' in present else 'outside_supported')
    return {'styles': result, 'labels': labels, 'state': state,
            'human_status': 'unreviewed', 'degree_meaning': 'rule evidence, not probability'}


class StyleStore:
    def __init__(self, catalog):
        self.catalog = catalog
        self.definition = policy()
        self.version = self.definition['version']
        self.labels = {}
        self.label_version = 'unavailable'
        self.scope = 'no_labels'
        self.artifact = {'source': 'none', 'artifact_sha256': None, 'policy_sha256': digest(self.definition), 'publication_approved': False}
        path = os.environ.get('STYLE_LABEL_PATH')
        if path:
            self.labels, self.artifact = load_artifact(path, catalog, self.definition, calculate)
            self.label_version = self.artifact['label_version']
            self.scope = self.artifact['scope']
        from common.style_overlay import overlay
        overlay(self, calculate)
        self.bonus = float(os.environ.get('STYLE_RANK_BONUS', DEFAULT_BONUS))
        if self.bonus not in self.definition['scoring']['ranking_bonus_candidates']:
            raise ValueError('untested_style_bonus')

    def context(self, preferences, version=0):
        return {'preference_mode': MODE, 'style_ids': preferences.get('style_ids', []),
                **selection_context(preferences.get('style_ids', [])),
                'target_audience': preferences.get('target_audience'), 'feature_version': version,
                'policy_version': self.version, 'label_version': self.label_version,
                'catalog_version': self.catalog.version, 'label_scope': self.scope,
                'label_source': self.artifact['source'], 'label_sha256': self.artifact['artifact_sha256'],
                'policy_sha256': self.artifact['policy_sha256'], 'publication_approved': self.artifact['publication_approved'],
                'labeled_items': len(self.labels), 'catalog_items': len(self.catalog.items),
                'style_support': self.support_counts(),
                'combination': 'OR_maximum_evidence_not_balanced_outfit', 'bonus': self.bonus,
                **({'presentation_version': self.catalog.presentation_version}
                   if getattr(self.catalog, 'presentation_version', 'catalog-presentation-v1') != 'catalog-presentation-v1' else {}),
                **({'search_color_version': self.catalog.search_color_version}
                   if getattr(self.catalog, 'search_color_version', 'registered-color-v1') != 'registered-color-v1' else {})}

    def support_counts(self):
        return {s['key']:sum(label['styles'][s['key']]['degree']>=LABEL_THRESHOLD
                            for label in self.labels.values()) for s in self.definition['styles']}

    def coverage(self, rows, ids):
        evidence=[self.evidence(row['item_id'],ids) for row in rows]
        states={name:sum(e['status']==name for e in evidence) for name in
                ('style_evidence','neutral_basic','outside_supported','undeterminable','held','unlabeled')}
        return {'candidate_count':len(rows),'direct_match_count':sum(e['support']>0 for e in evidence),
                'states':states,'selected_style_ids':ids,'scope':'returned_search_candidates_only'}

    def evidence(self, key, ids):
        label = self.labels.get(key)
        if not label:
            return {'support': 0, 'status': 'held' if key in self.artifact.get('held_item_ids',[]) else 'unlabeled',
                    'matched_styles': [], 'human_status': 'unreviewed'}
        matched = [s for s in active_ids(ids) if label['styles'][s]['degree'] >= LABEL_THRESHOLD]
        value = max((label['styles'][s]['degree'] / MAX_DEGREE for s in matched), default=0)
        return {'support': value, 'status': label['state'], 'matched_styles': matched,
                'human_status': label.get('human_status', 'unreviewed'),
                'evidence': {s: label['styles'][s] for s in matched}, 'scope': self.scope}

    def reorder(self, rows, ids, score='score'):
        output = []
        for index, row in enumerate(rows):
            evidence = self.evidence(row['item_id'], ids)
            base = float(row.get(score) or 0)
            addition = self.bonus * evidence['support']
            output.append({**row, 'style_evidence': evidence, 'base_rank': index + 1,
                           'style_bonus': addition, 'combined_score': base + addition,
                           'style_base_score': base})
        output.sort(key=lambda r: (-r['combined_score'], r['base_rank']))
        return [{**row, 'rank': i} for i, row in enumerate(output, 1)]


def identity(context):
    return hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()
