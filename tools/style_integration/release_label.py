"""Separate follow-up authorization; raw originals and evaluation reserve untouched."""
import argparse
import base64
import hashlib
import time
from PIL import Image
from common.style_artifact import digest
from common.style_policy import policy
from .paths import ROOT, OUT as OLD, PRIOR, read, save, sha
from .observation import prompt, schema, validate, VERSION
from .common.ai_gateway import Gateway, MIN_INTERVAL

OUT = ROOT / 'output/style-release-20261130'
JOBS = [('1149329', (79, 134, 196, 297)), ('3858238', (43, 78, 196, 284)),
        ('3487594', None), ('5339819', None), ('2183513', (68, 146, 444, 535)),
        ('865862', (103, 139, 419, 600))]


def prepare():
    products = read(PRIOR / 'catalog-probe.json')['products']
    reserved = {r['item_id'] for r in read(PRIOR / 'new-evaluation-reserve.json')['reserved']}
    jobs = []
    for key, crop in JOBS:
        assert key not in reserved
        item = products[key]
        original = PRIOR / item['image']['path']
        assert sha(original) == item['image']['sha256']
        target = original
        if crop:
            target = OUT / 'inputs' / (key + '-target.jpg')
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                with Image.open(original) as img:
                    assert 0 <= crop[0] < crop[2] <= img.width and 0 <= crop[1] < crop[3] <= img.height
                    img.crop(crop).save(target, quality=95)
        jobs.append({'item_id': key, 'category': item['category_l1'],
            'original': str(original.relative_to(ROOT)), 'image': str(target.relative_to(ROOT)),
            'crop': crop, 'original_sha256': sha(original), 'image_sha256': sha(target),
            'crop_limit': 'target outline retained; occluded waist/bag/inner layers remain unobservable'})
    save(OUT / 'experiment-plan.json', {'authorization': '2026-11-30 follow-up generation12 embedding0 pretax0.50',
        'new_generations_planned': len(jobs), 'automatic_retries': 0, 'independent_reserved_used': 0,
        'previous_ledger': str((OLD / 'experiment-ledger.sqlite').relative_to(ROOT)), 'jobs': jobs})
    return jobs


def run(execute=False):
    jobs = prepare()
    gateway = Gateway(OUT)
    try:
        if not execute:
            result = gateway.preflight()
            print({'available': result['available'], 'planned': len(jobs), 'maximum': 12, 'cap_usd': .50})
            return
        for job in jobs:
            path = OUT / 'observations' / (job['item_id'] + '.json')
            if path.exists():
                continue
            text = prompt(job['category'])
            binding = {'item_id': job['item_id'], 'image_sha256': job['image_sha256'],
                'original_image_sha256': job['original_sha256'], 'input_crop': job['crop'],
                'catalog_version': 'v20261125-0215', 'contract_version': VERSION,
                'policy_sha256': digest(policy()), 'prompt_sha256': hashlib.sha256(text.encode()).hexdigest()}
            response = gateway.generate('release-observation-' + job['item_id'],
                [{'text': text}, {'inlineData': {'mimeType': 'image/jpeg',
                 'data': base64.b64encode((ROOT / job['image']).read_bytes()).decode()}}], schema())
            response.update(binding=binding, split='development_not_independent',
                            human_status='unreviewed', metadata_supplied={'category': job['category']})
            save(path, response)
            save(OUT / 'usage.json', gateway.stats())
            v = validate(response.get('value'), binding, binding) if response['status'] == 'ok' else {'valid': False}
            save(OUT / 'validation' / path.name, v)
            print({'item': job['item_id'], 'status': response['status'], 'valid': v['valid'],
                   'labels': v.get('classification', {}).get('labels'), 'usage': gateway.stats()}, flush=True)
            if not v['valid']:
                break  # Diagnose before any further generation; no automatic retry.
            time.sleep(MIN_INTERVAL)
    finally:
        gateway.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    run(parser.parse_args().execute)
