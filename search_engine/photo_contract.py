"""Minimal photo observations. Unknown remains unknown; no recommendation output."""
VERSION = 'photo-visible-attributes-20261210-v1'
PROMPT = '''이 사진에서 검색 대상으로 보이는 주된 의류 한 벌만 관찰한다.
추천 상품 번호, 가격, 브랜드, 스타일, 품질을 추측하지 않는다.
흰 여백, 상품 라벨, 하단의 작은 색 견본 동그라미는 의류 몸판 색이 아니다.
다른 옷과 구분할 수 없으면 single_garment=false, category=uncertain으로 답한다.
품목 category와 몸판의 주된 색 primary_color, 실제 보이는 목 부분 neckline을 답한다.
뒷면만 보이면 앞쪽 넥라인을 추측하지 말고 neckline=uncertain으로 둔다.
회색에 파란 조명이 비친 것과 네이비, 옅은 민트와 회색은 불확실하면 uncertain으로 둔다.
니트 조직의 헨리넥 풀오버는 cardigan이 아니라 knit_sweater이다.
네크라인만 일부 여미는 풀오버와 몸판 전체가 열리는 cardigan을 구분한다.
각 특징의 evidence는 보이는 근거 한 문장만 쓴다. 모르는 특징에 근거를 만들지 않는다.'''
CATEGORIES = ['knit_sweater','cardigan','hoodie','sweatshirt','tshirt','shirt','jacket','pants','skirt','dress','other','uncertain']
COLORS = ['green','khaki','olive','navy','blue','charcoal','gray','black','white','ivory','beige','brown','red','pink','purple','yellow','orange','multicolor','uncertain']
NECKLINES = ['crew','v','henley','turtleneck','mock','collared','hood','not_applicable','uncertain']
SCHEMA = {'type':'object','additionalProperties':False,
    'required':['single_garment','category','primary_color','neckline','evidence'],
    'properties':{'single_garment':{'type':'boolean'},'category':{'type':'string','enum':CATEGORIES},
        'primary_color':{'type':'string','enum':COLORS},'neckline':{'type':'string','enum':NECKLINES},
        'evidence':{'type':'object','additionalProperties':False,'required':['category','color','neckline'],
            'properties':{key:{'type':'string','maxLength':180} for key in ['category','color','neckline']}}}}
