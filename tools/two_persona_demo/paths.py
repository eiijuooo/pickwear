from pathlib import Path
from tools.railway_quality.paths import ROOT, CUSTOMER, SNAPSHOT, read, save, sha, now, client, remote, service_rows, guard

OUT=ROOT/'output/two-persona-demo-20261203'
PRIVATE=ROOT/'data/runtime/two-persona-demo-20261203'
OUT.mkdir(parents=True,exist_ok=True)
CASES={
 'jiwon':{'name':'지원','target':'women','style':'classic','season':'autumn','outer':'yes','budget':200000,
  'reference_id':'1853715','reference_name':'우먼즈 웨이스트밴들리스 와이드 슬랙스 [블랙]',
  'reference_url':'https://www.musinsa.com/products/1853715',
  'image_url':'https://image.msscdn.net/thumbnails/images/goods_img/20210319/1853715/1853715_17851447163608_big.jpg?w=1200',
  'file':'jiwon_reference_slacks.png',
  'query':'이 사진처럼 통이 넉넉하고 일자로 떨어지는 검정 바지를 찾고 있어요. 6만 원 이하로 보고 싶어요.'},
 'taehyun':{'name':'태현','target':'men','style':'street','season':'summer','outer':'no','budget':120000,
  'reference_id':'6081833','reference_name':'앵글 포켓 와이드 카고 팬츠_카키',
  'reference_url':'https://www.musinsa.com/products/6081833',
  'image_url':'https://image.msscdn.net/thumbnails/images/goods_img/20260304/6081833/6081833_17726282428022_big.jpg?w=1200',
  'file':'taehyun_reference_khaki_cargo.png',
  'query':'이 사진처럼 통이 넉넉하고 옆에 큰 주머니가 있는 바지를 찾고 있어요. 색은 검정으로, 6만 원 이하였으면 좋겠어요.'}}
