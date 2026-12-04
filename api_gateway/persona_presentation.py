"""Display-only metadata; published registry hash and scoring policy stay intact."""
import json
from pathlib import Path

PRESENTATION_PATH = Path(__file__).resolve().parents[1] / 'persona/presentation.json'
DISPLAY_FIELDS = ('name', 'description')


def presented_personas(registry, path=PRESENTATION_PATH):
    try:
        labels = json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError):
        labels = {}
    if not isinstance(labels, dict):
        labels = {}
    return [{**persona, **{field: labels[persona['key']][field]
                          for field in DISPLAY_FIELDS
                          if isinstance(labels.get(persona['key']), dict)
                          and isinstance(labels[persona['key']].get(field), str)
                          and labels[persona['key']][field].strip()}}
            for persona in registry['personas']]
