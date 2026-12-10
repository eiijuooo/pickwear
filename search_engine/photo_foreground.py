"""Conservative white-background foreground color estimate; no model or network."""
from collections import Counter, deque
import hashlib
import io
import math
from time import perf_counter

import numpy as np
from PIL import Image, ImageOps

NEIGHBORS = ((-1, 0), (1, 0), (0, -1), (0, 1))
HSV_SCALE = 255.0
HUE_SCALE = 360.0
MILLISECONDS_PER_SECOND = 1000
SKIN_HUE_RANGE = (12, 48)
SKIN_SATURATION_RANGE = (0.12, 0.60)
SKIN_VALUE_RANGE = (0.50, 0.97)


def components(mask):
    unseen = mask.copy()
    height, width = mask.shape
    found = []
    for y, x in zip(*np.nonzero(mask)):
        if not unseen[y, x]:
            continue
        q = deque([(int(y), int(x))]); unseen[y, x] = False; points = []
        while q:
            py, px = q.popleft(); points.append((py, px))
            for dy, dx in NEIGHBORS:
                yy, xx = py + dy, px + dx
                if 0 <= yy < height and 0 <= xx < width and unseen[yy, xx]:
                    unseen[yy, xx] = False; q.append((yy, xx))
        found.append(points)
    return sorted(found, key=len, reverse=True)


def pixel_family(h, s, v, c):
    if s <= c['neutral_saturation_max']:
        if v < c['black_value_max']: return 'black'
        if v < c['charcoal_value_max']: return 'charcoal'
        return 'white' if v > c['white_value_min'] else 'gray'
    for key, lower, upper in c['hue_ranges']:
        if lower <= h < upper:
            if key == 'blue' and v <= c['navy_value_max']: return 'navy'
            if key in ('orange', 'yellow') and v < c['navy_value_max']: return 'brown'
            return key
    return None


def analyze(body, config):
    started = perf_counter()
    c = config['image']
    result = {'status': 'uncertain', 'family': None, 'family_label': None,
              'source': 'local_foreground_pixels', 'policy_version': config['version'],
              'policy_sha256': config['sha256'], 'input_sha256': hashlib.sha256(body).hexdigest(),
              'embedding_input': 'original', 'additional_ai_calls': 0}
    def finish(reason):
        result['reason'] = reason
        result['analysis_ms'] = (perf_counter() - started) * MILLISECONDS_PER_SECOND
        return result
    try:
        with Image.open(io.BytesIO(body)) as source:
            source = ImageOps.exif_transpose(source).convert('RGBA')
            picture = Image.alpha_composite(Image.new('RGBA', source.size, 'white'), source).convert('RGB')
        original_size = picture.size
        picture.thumbnail((c['analysis_max_edge'], c['analysis_max_edge']))
        rgb = np.asarray(picture, dtype=np.int16)
        white = (rgb.min(axis=2) >= c['white_min']) & (np.ptp(rgb, axis=2) <= c['white_chroma_max'])
        border = np.concatenate((white[0], white[-1], white[:, 0], white[:, -1]))
        result['border_white_fraction'] = float(border.mean())
        if border.mean() < c['border_white_min']:
            return finish('background_not_isolated')
        groups = components(~white)
        if not groups or len(groups[0]) / white.size < c['foreground_min_fraction']:
            return finish('foreground_not_clear')
        main = np.asarray(groups[0]); yy, xx = main[:, 0], main[:, 1]
        share = len(main) / sum(map(len, groups))
        result['main_component_share'] = share
        if share < c['main_component_min_share']:
            return finish('multiple_foreground_regions')
        hsv = np.asarray(picture.convert('HSV'), dtype=float)[yy, xx] / HSV_SCALE
        hsv[:, 0] *= HUE_SCALE
        h, s, v = hsv.T
        skin = ((h >= SKIN_HUE_RANGE[0]) & (h <= SKIN_HUE_RANGE[1]) &
                (s >= SKIN_SATURATION_RANGE[0]) & (s <= SKIN_SATURATION_RANGE[1]) &
                (v >= SKIN_VALUE_RANGE[0]) & (v <= SKIN_VALUE_RANGE[1]))
        if skin.mean() > c['skin_max_share']:
            return finish('possible_skin_or_warm_background')
        counts = Counter(pixel_family(*pixel, c) for pixel in hsv)
        family, count = counts.most_common(1)[0]
        result['pixel_family_shares'] = {k: n / len(hsv) for k, n in counts.items() if k}
        if not family or count / len(hsv) < c['dominant_family_min_share']:
            return finish('mixed_or_ambiguous_color')
        width, height = picture.size
        pad = c['crop_margin_fraction']
        bounds = [max(0, xx.min() / width - pad), max(0, yy.min() / height - pad),
                  min(1, (xx.max() + 1) / width + pad), min(1, (yy.max() + 1) / height + pad)]
        result.update(status='estimated', family=family, family_label=config['families'][family]['label'],
                      crop_box=[math.floor(bounds[0]*original_size[0]), math.floor(bounds[1]*original_size[1]),
                                math.ceil(bounds[2]*original_size[0]), math.ceil(bounds[3]*original_size[1])],
                      crop_basis='largest_connected_foreground_with_margin',
                      crop_used_for_embedding=False, garment_category_observed=False)
        return finish('isolated_foreground_estimate')
    except (OSError, ValueError, Image.DecompressionBombError):
        return finish('image_analysis_unavailable')


def crop_preview(body, observation):
    """Diagnostic only: never silently substitute a different embedding input."""
    if observation.get('status') != 'estimated':
        return None
    with Image.open(io.BytesIO(body)) as source:
        picture = ImageOps.exif_transpose(source).convert('RGB').crop(observation['crop_box'])
        out = io.BytesIO(); picture.save(out, 'PNG'); return out.getvalue()
