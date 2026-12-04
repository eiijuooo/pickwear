from tools.railway_quality.paths import ROOT,SNAPSHOT,PHOTO,read,save,sha,guard
OUT=ROOT/'output/member-final-20261202'
OUT.mkdir(parents=True,exist_ok=True)
QUERY='6만원 이하 바지를 찾고 있어요. 몸에 달라붙지 않고 넉넉한 실루엣이면 좋겠어요.'
RULE_QUERY='이 사진처럼 통이 넓은 바지를 찾고 있어요. 검정색으로, 6만원 이하로 보고 싶어요.'
