"""Approved factual corrections only; conflicting business rules remain proposals."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m4_live_20261116'

def main():
    changes=[]
    path=ROOT/'SPEC.md';text=path.read_text(encoding='utf-8')
    pairs=[
      ('- 벡터는 운영 DB에 따로 있고 현재 약 1,492건(14%)만 만들어졌다. 모델은 `gemini-embedding-2`, 768차원이다.',
       '- 동봉 원천 벡터는 10,282건(768차원 float32), 원천 상품 중 미보유는 128건이다. 요청 모델은 `gemini-embedding-2`이며 과거 생성 모델 버전 검증 미완료 표시는 유지한다. 발행 `v20261116-0441`의 서비스 상품은 10,246건, 서비스 벡터는 10,229건, 서비스 벡터 미보유는 17건이다. 미보유 상품도 기존 키워드·속성 경로에 포함한다.'),
      ('`sub_category`를 4.3의 규칙으로 26개 그룹에 매핑','`sub_category`를 4.3의 26개 그룹 + 상의 기타, 총 27개 라벨에 매핑'),
      ('결측 1,453건은 빈 리스트','실측 결측 1,449건은 빈 리스트'),
      ('중분류 26종, 목록화','중분류 27종(26개 + 상의 기타), 목록화'),
      ('| 남은 임베딩 약 8,900건 완료와 재내보내기 | DB 작업 담당 | 현재 14%만 벡터가 있다. 시연 전에 끝나지 않으면 벡터 검색·어울림 점수가 일부 상품에만 적용된다 |',
       '| 벡터 입력·발행 현황 | M1b 최종 검증 완료 | 원천 10,282건/미보유128건. 서비스 10,246건 중 벡터10,229건/미보유17건. 과거 모델 버전·현재 질의와의 의미적 호환성은 별도 검증 대상 |'),
      ('| float 768개 | 차원, NaN, 중복 ID 검사 후 L2 정규화', '| float 768개 | 차원, NaN, 중복 ID 검사 후 L2 정규화'),
      ('색인 전 1회(진행 중)','원천 생성 결과 가져오기(M1b 검증 완료)'),
      ('서비스는 컨테이너 9개로 나뉘고,','목표 구성은 상시 컨테이너 9개와 별도 data-pipeline 작업이며,'),
      ('**15.8 11/18 축소판의 실행**','**15.8 11/18 축소판의 실행**\n\n이 절의 3개 컨테이너 축소안은 현재 승인된 구현 범위가 아니다. 현재 작업은 9.1의 상시 9개 + 별도 data-pipeline 구성을 유지하며 M4까지 구현한다.')]
    for before,after in pairs:
        if before==after:continue
        if before in text:
            text=text.replace(before,after);changes.append({'file':'SPEC.md','before':before,'after':after})
    path.write_text(text,encoding='utf-8')
    path=ROOT/'api_gateway/README.md';text=path.read_text(encoding='utf-8')
    before='실제 키가 없는 이번 검수로 모델 간 의미적 호환성이나 품질을 확인했다고 주장하지 않는다.'
    after='현재 키 읽기·실연결 결과는 evaluation/reports/M4_LIVE_AI_REPORT.txt를 확인한다. 현재 API 연결 성공을 과거 모델 버전·벡터 의미적 호환성·검색 품질 검증으로 확대하지 않는다.'
    if before in text:text=text.replace(before,after);changes.append({'file':'api_gateway/README.md','before':before,'after':after})
    text=text.replace('실제 연결은 M4_FOLLOWUP_REPORT.txt를 확인한다.','실제 연결은 M4_LIVE_AI_REPORT.txt를 확인한다(이전 M4_FOLLOWUP_REPORT.txt는 당시 증거).')
    path.write_text(text,encoding='utf-8')
    conflicts=[
      {'sections':'1 FR-02 vs 4.1/4.5','current':'모든 단계 in=직전 out','proposal':'동일 집합을 전달하는 간선만 정합성을 검사. S4의 전체상품, S6의 원천벡터, S7의 서비스∩유효벡터 등 단계별 입력 집합/출처/제외 건수를 명시.','status':'proposal_not_applied'},
      {'sections':'1 NFR-03 vs 11.2','current':'코디500ms vs 코디 포함200ms','proposal':'코디(검색어 없음)는 NFR-03의500ms를 11.2에 별도 행으로 명시하고 검색·추천200ms와 구분. 승인 전 목표 변경 없음.','status':'proposal_not_applied'},
      {'sections':'14.3 vs 4.4','current':'이미지 실패 순위 하향 vs rejected 제외','proposal':'14.3을 수집 최종실패 not_found/invalid는4.4에 따라 서비스 제외, 실패 목록 보존으로 정정. 현재 구현의 제외 정책 유지.','status':'proposal_not_applied'},
      {'sections':'13.2 M9 / 13장 M9 프롬프트','current':'metrics:ai_calls 누적 합0','proposal':'기존 누적 지표를 초기화하지 않고 검수 구간 전후 차분0 또는 격리 실행의 공급자 시도0을 검증. 필요하면 요청 원장 대조.','status':'proposal_not_applied'}]
    (DEST/'document_changes.json').write_text(json.dumps({'changes':changes,'conflicts':conflicts},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'changes':len(changes),'conflicts':len(conflicts)}))

if __name__=='__main__':main()
