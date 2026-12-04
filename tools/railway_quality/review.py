"""One self-contained, six-card review. No server or implicit human approvals."""
import base64
import html
import json
from collections import Counter
from common.style_policy import policy
from common.catalog import Catalog
from .paths import *

IDS=['1606252','2100515','1841337','2471405','1280570','1108007']
NOTES={
 '1606252':'라펠과 절제된 표면. 안에 입은 옷은 분류 대상에서 제외.',
 '2100515':'회색 니트 조끼만 관찰. 흰 셔츠의 칼라·소매를 가져오지 않은 중립 사례.',
 '1841337':'큰 통·리브 마감으로 캐주얼/스트릿. 무지 티셔츠를 스트릿으로도 우대하는 경계.',
 '2471405':'팔 배색선·밑단 조임을 스포티 근거로 사용. 운동 성능은 추정하지 않음.',
 '1280570':'보류: 외부 단추가 보이는데 숨긴 여밈으로 읽어 미니멀 근거를 만든 오류.',
 '1108007':'보류: 대상은 아우터인데 안에 입은 흰 셔츠의 구조까지 관찰한 오류.',
}


def data_url(path):
    return 'data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode()


def main():
    cat=Catalog(SNAPSHOT);delta=read(OUT/'label-delta-candidate.json');p=policy()
    names={s['key']:s['name'] for s in p['styles']};features=p['features'];cards=[]
    for key in IDS:
        record=read(OUT/'observations'/(key+'.json'));v=read(OUT/'validation'/(key+'.json'))
        c=v['classification'];held=key in delta['held']
        cards.append({'item_id':key,'title':cat.items[key]['name'],'proposed':('보류 · 발행 제외' if held else ' / '.join(names[k] for k in c['labels']) or '중립 기본템'),
            'reason':NOTES[key],'label_candidate_sha256':sha(OUT/'label-delta-candidate.json'),
            'observation_sha256':sha(OUT/'observations'/(key+'.json')),'original_image_sha256':record['binding']['original_image_sha256'],
            'policy_sha256':digest_policy(p),'state':'unreviewed','held':held,
            'image':data_url(OUT/'images'/(key+'.jpg')),'detail':{'structural_validation':v,'raw_value':record['value'],'binding':record['binding']}})
    save(OUT/'representative-review.json',{'new_human_reviewer_count':0,'reviewed':0,'modified':0,'held_by_human':0,'elapsed_seconds':None,
        'cards':[{k:v for k,v in c.items() if k!='image'} for c in cards],'existing_nine':'No repeat review requested; existing publication and human decisions preserved.',
        'agent_holds_not_human':read(OUT/'label-validation-summary.json')['agent_visual_holds']})
    trials=read(OUT/'style-effects.json')['trials'];compare=[]
    with client() as c:
        for trial in trials:
            if not trial['set_ids_changed']:continue
            row={k:trial[k] for k in ('case','target','anchor','budget','styles')}
            for phase in ('before','after'):
                rows=trial[phase]['sets'][0];row[phase]={'total':rows[0]['set_total_price'],'items':[]}
                for item in rows:
                    key=item['item_id'];path=OUT/'images'/(key+'.jpg')
                    if not path.exists():
                        response=c.get('/api/images/'+key+'?size=thumb');response.raise_for_status();path.write_bytes(response.content)
                    row[phase]['items'].append({'id':key,'name':item['name'],'price':item['price'],'slot':item['slot'],
                        'locked':item['locked'],'image':data_url(path),'evidence':item['style_evidence'],
                        'season':item.get('season_suitability')})
            compare.append(row)
    payload=json.dumps({'cards':cards,'comparisons':compare},ensure_ascii=False).replace('</','<\\/')
    template=(Path(__file__).with_name('review-template.html')).read_text(encoding='utf8')
    (OUT/'review-pack.html').write_text(template.replace('__DATA__',payload),encoding='utf8')
    print({'review_cards':len(cards),'outfit_comparisons':len(compare),'human_reviews':0,'local_server_started':False})


def digest_policy(p):
    from common.style_artifact import digest
    return digest(p)


if __name__=='__main__':main()
