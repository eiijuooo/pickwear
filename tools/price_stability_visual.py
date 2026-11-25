"""Finite actual item photo sheets for qualitative inspection, not demo material."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import textwrap
import pyarrow.parquet as pq
from PIL import Image, ImageDraw, ImageFont
from price_stability_stack import ROOT, OUT, NEW, data, read, save
from common.object_store import ObjectStore


def main():
    rules=read(OUT/'quality-rules/quality.json')['requests']
    cached=read(OUT/'quality-cached/quality.json')['requests']
    groups={name:rules[name]['body']['similarity_results'][:10] for name in ('khaki-fit','female')}
    groups.update({name:cached[name]['body']['similarity_results'][:10] for name in ('photo','combined')})
    groups.update({name:[{**i,'review_set':n+1} for n,s in enumerate(rules[name]['body']['sets']) for i in s]
                   for name in ('general','anchored')})
    groups['swap']=rules['anchored-swap']['body']['alternatives']
    assets={r['item_id']:r for r in pq.read_table(data('api-gateway')/'index'/NEW/'assets.snapshot.parquet').to_pylist()}
    folder=OUT/'visual';folder.mkdir();(folder/'assets').mkdir()
    store=ObjectStore();manifest={}
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',15)
    for name,rows in groups.items():
        sheet=Image.new('RGB',(1250,380*((len(rows)+4)//5)), 'white');draw=ImageDraw.Draw(sheet)
        for n,row in enumerate(rows):
            key=row['item_id'];target=folder/'assets'/(key+'.webp')
            if target.exists():body=target.read_bytes()
            else:
                prior=ROOT/'tmp/v1-candidate-validation-20261124/visual-review/assets'/(key+'.image')
                body=prior.read_bytes() if prior.exists() else store.get(assets[key]['thumb_key'])
                target.write_bytes(body)
                manifest[key]={'sha256':hashlib.sha256(body).hexdigest(),
                    'source':'previous immutable photo evidence' if prior.exists() else 'local existing MinIO read only',
                    'object_key':assets[key]['thumb_key']}
            image=Image.open(BytesIO(body)).convert('RGB');image.thumbnail((238,245))
            x=(n%5)*250;y=(n//5)*380;sheet.paste(image,(x+(250-image.width)//2,y))
            lines=[f'{n+1}. {key}'+(f" / 세트{row['review_set']}" if 'review_set' in row else ''),
                   *textwrap.wrap(row['name'],width=21)[:2],f"{row['price']:,}원 / {row.get('color','')} / {row.get('fit','')}"]
            draw.multiline_text((x+4,y+250),'\n'.join(lines),font=font,fill='black',spacing=4)
        sheet.save(folder/(name+'.png'))
    save('visual-manifest.json',{'catalog':NEW,'assets':manifest,'groups':{k:[r['item_id'] for r in v] for k,v in groups.items()}})
    print('photo evidence',len(manifest),'items')


if __name__=='__main__':main()
