# V1 기능 검수 유지 · 가격 갱신 경로 · 디자인 선택용 미리보기

2026-11-24 KST. 기능·품질·성능 검수를 먼저 닫고, 가격 후보/복귀를 시험한 뒤 디자인 3안을 만들었다. **Railway와 로컬 운영본에는 가격·디자인을 반영하지 않았다.** 실제 판매처의 새로운 확인 가격은 아직 입력되지 않았다.

| 구분 | 결과 |
|---|---|
| 검색 상태·취향 저장·코디 교체·Redis 동시 요청 | 기존 최종 후보의 실제 역할 이미지 검수 근거 재사용 |
| 구/신 품질·성능 비교 | 기존 동일 조건 결과 재사용. 빠른 실패 감소와 대기시간 증가를 모두 유지 |
| 수동 가격 변경·검토·후보·반영·복귀 도구 | 구현, 실제 시험 서비스/Redis 7.4 및 브라우저 검증 통과 |
| 실제 최신 판매가 반영 | 미실행. 시연·교체 대상22개 입력 양식만 준비, 운영 값 유지 |
| 매일 저녁 Railway 예약 | 전용 이미지·UTC cron 설정 준비. 운영 예약/자동 발행 미적용 |
| 디자인 A/B/C | 응답 재생 미리보기, 데스크톱/390px 확인. 사용자 선택 대기 |
| 신규 AI 공급자 호출 | 0회. 시험 키 없음·AI OFF·실제 시험 네트워크 격리 |

## 기준과 범위

- 시작 HEAD `5d547048d646c12c646e7e9113b524f7fd835986`에서 `codex/v1-price-preview-20261124`로 이어갔다.
- 이번 최종 구현 SHA **`ceede6d961ab70134c665a5ce5f1e6d6cd475944`**. 가격/미리보기 최초 커밋 `23dd2c4531df21051b7bfdb5a123c66a820943f6`에 가격 확인일의 KST 경계와 명시적 시험 표식 검증을 더했다.
- 기능 안정성 검수 코드 `11e1d7b5d3fc5ac45f8b130e2fb44ba5d429f85a`는 그대로 포함한다. 이번에 `frontend/src`, gateway/search/rec의 운영 코드를 추가 변경하지 않았다.
- Railway 실행 기준 `5498e378e5a3c517523258e5855fab54bc1c4064`, 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119` 유지. 이번에는 Railway API/설정 변경이나 배포를 실행하지 않았다.
- 기존 미커밋 `RAILWAY_DEMO_ADDENDUM_20261124.md/json`, 보고서, 태그, 발행본, 운영 원장 보존. 끝에서 로컬9서비스의 ID·이미지·기동 시각과 원본 items/manifest 보존을 확인했다.

## 먼저 완료한 기능·품질·응답 시간

[V1_CANDIDATE_VALIDATION_20261124.md](V1_CANDIDATE_VALIDATION_20261124.md)와 그 JSON/원시 근거를 재사용했다. 전체 평가를 다시 수행하지 않았다.

- 검색 입력 변경 시 이전 카드/조건/trace 제거, 늦은 응답 방지, 빈 결과·전송 오류·사진 제거 후 키워드 복귀가 실제 역할 이미지에서 통과했다.
- 실제 저장/결과 갱신/새로고침, 정렬 전환 시 저장값 유지, 예산·세트·취향 변경 후 이전 교체 대안 제거, 고정 상품/합계/대안 소진이 통과했다.
- Redis 대기와 I/O의250ms 예산, 마감 뒤 아직 시작하지 않은 worker의 새 I/O 차단을 검수했다. 이미 전송된 쓰기의 결과가 응답 timeout 이후 확정될 수 있는 한계는 남아 있다.
- 구 배포 코드와 후보를 각각 실행한5입력의 후보 ID·순서·점수·적용 조건·모드가 동일했다. 같은 사진 후보의 가성비/품질 기준 순위 변화도 동일했다.
- 색/핏은 일부 순위 신호이며 실제 색감·실루엣의 불일치가 남았다. 계절 미지정 코디의 패딩+반바지처럼 자연스러움에 의문이 있는 표본도 보존했다. 팀/사용자의 독립 평가나 새 사진 일반화 검증은 아니다.

AI OFF, 동일 Linux/Docker/Redis/카탈로그, 조건별100회 기존 측정이다. 아래 p95를 새 가격 후보의 성능으로 표시하지 않는다.

| 경로 | 기존 p95(ms) | 후보 p95(ms) |
|---|---:|---:|
| 추천·응답 캐시 미적중 | 66.65 | 103.18 |
| 검색 | 49.26 | 104.14 |
| 개인화 검색 | 102.56 | 135.48 |
| 코디 생성 | 71.84 | 130.99 |
| 교체·슬롯 풀 적중 | 19.88 | 31.29 |
| 저장→개인화 결과, 두 HTTP 합 | 144.39 | 138.90 |

동시 검색+저장+코디100묶음에서 저장503은 **66/100 → 0/100**. 후보 검색 p95/최대는 **161.63/257.89ms**이며 기존114.85/164.28ms보다 길다. 후보 저장 p95는28.38ms, 코디170.04ms였다. 실패를 빨리 반환하던 요청을 정상 처리하도록 기다리는 효과와 호스트 부하를 구분해야 하며, 개선율로 일반화하지 않는다. 첫 개인화235.32ms와 저장→갱신 최대352.65ms도 이전 원시 기록에 남아 있다.

과거 Railway 저장503 전체의 근본 원인, 검색 A4 공급자 timeout, 정식 검색 정확도, 실제 사용자 만족도, 실물 모바일은 여전히 미확인/미해결 범위다.

## 가격 출처와 수동 갱신

현재 가격은 원천 SQLite `products.price`, 정가는 raw payload `normal_price`, 확인 시각은 `products.price_checked_at`에서 온다. `data_pipeline/s4_normalize.py`가 할인율을 `1-price/list_price`로 계산한다. 일부 확인 시각은 UTC timestamp이며 한국 화면에서는 다음 날짜로 보인다. 새 확인일 검증도 KST 기준으로 비교하도록 보완했다.

새 경로는 `tools/price_refresh.py`와 `data_pipeline/price_contract.py`, `price_catalog.py`다. SPEC3.4a에 범위를 먼저 적었다.

1. 시연 사진 후보·고정 코디·교체 후보의 합집합22개 입력 양식을 준비했다: `tmp/v1-price-preview-20261124/manual-price-input.pending.json`.
2. 사람이 확인한 판매가·정가·표시 할인율·확인일·기존 상품 URL과 근거 파일/해시를 입력한다. `pending`은 반영할 수 없다. 확인 실패는 `failed`와 사유를 남긴다.
3. `plan`으로 이전/이후 표와 기준 items/manifest·입력·근거 해시를 만든다. 할인율의 표시 반올림은0.5%p 이내만 허용하고 저장값은 실제 가격 비율로 계산한다.
4. `build`가 새로운 버전 폴더를 만든다. 상품/이미지/색인/벡터는 보존하고 전체 페르소나 점수·가격 경계·대표 상품·centroid를 기존 식으로 재계산한다. 모델 학습·임베딩·상품 페이지 수집은 없다.
5. 실제 API/화면을 확인한 뒤 `activate`에 검토한 plan SHA와 예상 current를 명시한다. 기준 파일 또는 후보가 바뀌었으면 거절한다. 기존 S8의 객체 저장 manifest와 current/processed 전환을 재사용한다.
6. `rollback`은 이전 발행본으로 current/processed를 복귀한다. 기존 발행본과 새 후보 폴더를 삭제하지 않는다. MinIO 메타데이터 기록이 실패하면 포인터를 바꾸지 않는다.

근거 파일의 해시는 입력과 파일이 일치하는지 검사하는 수단이다. 프로그램이 그 이미지/문서의 판매가를 독립적으로 판독·확인했다고 주장하지 않는다. 현재 승인된 상품 페이지 자동 수집 경로는 없으며, 새로운 공식 API/가격표도 확인되지 않았다. 실제 확인 가격이 없어서 이번 운영 가격 갱신은 보류했다. 기존 가격과 확인일을 오늘 날짜로 임의 변경하지 않았다.

### 실행 예시

저장소 루트에서 실행한다. `$priceData`는 기준 발행본·current·processed를 복사한 **검수용 폴더**다. 입력·근거·`store.env`는 Git 밖에 둔다. 아래는 사용 절차이며 운영에 자동 실행된 명령이 아니다.

```powershell
$priceData = '.\tmp\price-work-reviewed'
$priceInput = '.\tmp\price-input\observations.json'
$pricePlan = '.\tmp\price-input\reviewed-plan.json'
.\.venv\Scripts\python.exe tools/price_refresh.py --data-root $priceData template --ids '2383020,3792520' --output $priceInput
# pending 양식에 실제 확인 값과 근거를 채운 뒤:
.\.venv\Scripts\python.exe tools/price_refresh.py --data-root $priceData plan --input $priceInput --output $pricePlan
.\.venv\Scripts\python.exe tools/price_refresh.py --data-root $priceData build --plan $pricePlan --input $priceInput --version vYYYYMMDD-HHMM
# 변경표/해시와 실제 후보 검증을 확인한 뒤:
.\.venv\Scripts\python.exe tools/price_refresh.py --data-root $priceData activate --version vYYYYMMDD-HHMM --reviewed-plan-sha '<plan 명령의 SHA>' --expected-current v20261119-2200 --store-settings '.\tmp\price-input\store.env'
.\.venv\Scripts\python.exe tools/price_refresh.py --data-root $priceData rollback --from-version vYYYYMMDD-HHMM --store-settings '.\tmp\price-input\store.env'
```

`store.env`에는 대상 객체 저장소의 `OBJECT_STORE_ENDPOINT`, `OBJECT_STORE_BUCKET`, `OBJECT_STORE_ACCESS_KEY`, `OBJECT_STORE_SECRET_KEY`만 둔다. 도구는 로컬 운영 `.env`로 쓰기 대상을 자동 선택하지 않는다. 후보 활성화/복귀 뒤에는 해당 환경의 rec/search/gateway snapshot을 다시 로드해야 한다.

### 실제 시험 결과 — 시장 가격 확인과 구분

별도 `pw-price-20261124` 네트워크, 신규 Redis7.4·MinIO 볼륨, 복사한 데이터와 기존 검수용 역할별 Docker 이미지를 사용했다. 실제 nginx→gateway→search/rec 연결이며 API 응답 재생은 없다. 시험 서버 `19780`은 종료했다.

시험 전용 `v20261124-2301`에서4개 상품에 가상 변경값을 주고1개는 조회 실패로 남겼다. `test_only` 입력은 별도 marker가 있는 시험 폴더에서만 활성화할 수 있다.

- `2383020`: **시험 값**55,300→39,500원, 할인30→50%. 5만원 이하 검색에서 제외→포함→복귀 후 제외였다.
- 전체 점수 재계산 후 이번 입력에서 점수가 바뀐 상품은1개였다. 위 상품의 value 원점수는0.196428…→0.318181…로 바뀌었고, 실제 개인화 API의 후보 내 정규화 값이 새 점수 파일과 일치했다. 가격을 바꿔도 같은 규칙 구간이면 점수가 그대로일 수 있다.
- 추천50개 응답의 가격/취향 적합도와 해당 카탈로그 파일을 대조했다. 전·후·복귀 HTTP6개씩, 총18개 보존 표본과 사후 비교13항목이 통과했다.
- 실제 브라우저에서 시험 카드39,500원/11월24일 표시, 고정 바지 유지, 코디159,800원→상의 교체170,800원(+11,000원)을 확인했다.
- 복귀 후 카드55,300원/기존10월27일 표시, 다른 실제 코디157,190원→161,690원(+4,500원)을 확인했다. 두 브라우저 코디는 사용 기록/조회 조건에 따른 별도 결과이며 가격 변화만의 효과량으로 비교하지 않는다.
- 실패 상품의 가격·정가·할인율·확인일은 모두 보존됐다. processed 두 파일은 이전 발행본 바이트로 돌아왔다. 원본 data/index/current와 발행본은 변경되지 않았다.
- 새 회귀 **19개**를 Windows 및 실제 Linux 작업 이미지에서 통과했다. 근거 변조·미확인/미래/오래된 가격·UTC/KST 경계·동시 버전 충돌·중간 중단 후 재시도·객체 저장 실패·복귀를 포함한다.
- 첫 HTTP 실행은 응답 저장의 날짜 JSON 직렬화 오류가 있었고 `before-serialization-failure.json`로 보존했다. 시험 기록기의 직렬화만 수정 후 다시 기록했으며 앱 장애로 처리하지 않았다.

### 매일 저녁 예약 준비와 남은 연결

`infra/railway/price-refresh.Dockerfile`, `price-refresh.railway.json`, `tools/price_refresh_job.py`를 준비했다. 설정은 **21:00 KST = `0 12 * * *` UTC**, 완료 후 종료, 재시작NEVER다. Railway cron은 UTC이며 이전 작업이 끝나지 않으면 다음 실행을 건너뛴다. [Railway 공식 cron 문서](https://docs.railway.com/cron-jobs)

- 최종 시험 이미지 `pickwear-price-job:20261124-r3`, ID `sha256:226bd08c058519c51d5832fed748b02883dea86f25beb6086049b003b0a222a2`.
- `PRICE_DATA_DIR=/price-work`, `PRICE_INBOX=/price-work/inbox`. 전용 데이터 복사본/볼륨과 확인된 입력만 사용한다. 입력 JSON의 근거 파일은 하위 `evidence/`에 두고 inbox 최상위에는 관측 입력 JSON만 둔다.
- 입력이 없으면 `no_verified_input`으로 종료한다. 같은 입력 해시는 다시 처리하지 않고, 후보를 만든 직후 중단돼도 같은 후보를 검증해 재사용한다. 같은 분 버전 충돌은 덮어쓰지 않고 다음 실행으로 미룬다. 불완전 후보는 검토 필요 오류로 보존한다.
- 예약 작업은 **후보/변경표 준비까지만** 수행한다. 가격 자동 조회나 current 자동 전환은 하지 않는다. 실제 운영 예약은 아직 없다.
- 적용 전에 가격 확인 출처, 전용 입력 전달/볼륨, 보관 용량과 비용, 역할별 데이터 배포 연결을 확정해야 한다. 현재 Railway의 rec/search/gateway 데이터 볼륨이 각각 있으므로 한곳의 current 변경만으로 세 역할이 갱신되지 않는다.
- 실제 가격 반영은 동일한 후보와 해시를 각 역할 데이터에 준비하고, 기존 성공 배포/포인터를 기록한 후 rec→search→gateway를 맞춰 로드한다. 전환 중 버전 불일치503 가능성을 숨기지 않는다. 세 역할의 버전·카드·조건 검색·합계 확인 후 사용자에게 제공한다. 실패하면 세 역할의 이전 포인터/실행본을 함께 복귀한다. CT의 발행 데이터 참조도 함께 맞추되 자동 평가는 시작하지 않는다.
- 기존 평가 리포트는 기존 카탈로그로 계산한 결과로 남긴다. 새 가격 후보의 품질평가를 수행했다고 바꿔 표시하지 않는다.

## 사용자가 선택할 디자인 미리보기

이 PC에서 열 수 있는 별도 정적 서버다. 운영3000/8501/Railway와 연결하지 않는다. 상단에 **검수 응답 재생**을 표시한다.

| 안 | 주소 | 먼저 보이는 것 / 차이 |
|---|---|---|
| A 상품 먼저 | http://127.0.0.1:19680/?variant=a | 넓은5열 상품 목록, 짧은 취향 표시, 조건은 접어서 확인 |
| B 조건 한눈에 | http://127.0.0.1:19680/?variant=b | 필수 조건과 순위 신호를 구분한 짧은 영역,4열 상품 |
| C 취향 비교 | http://127.0.0.1:19680/?variant=c | 두 취향 비교 버튼과 상품의 서버 취향 점수가 강조됨 |
| 390px 비교 | http://127.0.0.1:19680/mobile.html?variant=a | 데스크톱에서도 내부 viewport390px 고정, 상단에서 A/B/C 전환 |

코디 보드는 각 안에서 `코디 보드`를 누르거나 URL에 `&screen=board`를 붙여 연다. 비교 설정에서 사진/텍스트/결합/가격 조건 표본과 사진 오류 안내를 볼 수 있다. 가성비/품질 두 기록만 전환하며 임의 검색·실제 저장·다른 상품의 새 코디는 실행하지 않는다. 코디는 가성비100%·men/regular로 검수한 고정 바지 기록을 재생한다.

기존 전체 폭1440px/내부1344px, 녹색 계열·폰트, 서버 점수와 펼치는 처리 기록을 유지했다. 가격 확인일·저장 상태·필수/순위 조건·오류 후 사진 제거 동작을 남겼다. 실제 사진63개와 같은 검수 응답/카탈로그로 비교한다. 시험 가상 가격은 디자인 미리보기에 넣지 않았다.

| 뷰포트 | A 첫 카드 Y | B 첫 카드 Y | C 첫 카드 Y | 가로 넘침 |
|---|---:|---:|---:|---|
| 1600×1000 |456.4px|478.4px|619.4px|세 안0px|
| 390×844 |547.1px|613.9px|713.4px|세 안0px|

첫 카드 좌표에는 미리보기 비교 도구가 포함된다. C는 취향 설명을 먼저 보여주는 만큼 상품까지 더 내려가야 한다. 실제 Edge headless에서12개 캡처·21개 확인(후보 동일, 이미지/폰트, 취향 기록 전환, 고정/교체, 오류 후 카드 제거/입력 유지/포커스,390px frame, API/비밀 경로404)을 통과했다. 실물 모바일 검수나 실제 backend E2E로 표현하지 않는다.

미리보기 빌드/재시작:

```powershell
# 검수 응답/사진 준비는 tools/prepare_design_preview.py. 기존 증거/로컬 객체 저장소 필요.
Push-Location frontend
node node_modules/typescript/bin/tsc --noEmit --project preview/tsconfig.json
node node_modules/vite/bin/vite.js build --config preview/vite.config.ts
Pop-Location
.\.venv\Scripts\python.exe tools/serve_design_preview.py
```

브라우저를 열어 두는 동안 서버도 실행돼 있어야 한다. 현재 서버는 loopback19680만 사용한다. 종료는 해당 미리보기 프로세스만 Ctrl+C로 끝낸다. 저장소 전체·`.env`·API는 제공하지 않는다. 타입 검사 설정은 `noEmit=true`로 고정했으며, 검증 중 생성된 JS 사본은 삭제해 운영 소스 경로를 원상 보존했다.

## 근거와 반영 범위

- 원시 가격 근거: `tmp/v1-price-preview-20261124/{test-plan,before,after,restored,comparison,preservation}.json`, `browser-after/`, `browser-restored/`. 시험 환경 파일/데이터/비밀값은 Git 밖에 둔다.
- 미리보기: `output/v1-design-preview-20261124/preview-manifest.json`, `captures/verification.json`, A/B/C별 desktop/mobile 검색·코디 PNG12개.
- 이 문서와 [파일 해시/검증 manifest](V1_PRICE_PREVIEW_20261124.json)에 코드·이미지·근거를 연결했다. 이전 실패/검수 기록을 덮어쓰지 않았다.
- 이번 실제 운영 교체는0건. 기능 후보의 향후 rec→search→gateway→frontend 및 CT 영향/복귀 기준은 기존 후보 보고서를 따른다. 디자인은 선택 전까지 `frontend/preview`에만 둔다.
- 가격 확인 입력과 운영 배포 연결이 남아 있다. 새 사진 품질·독립 사람 평가·실물 모바일·검색 A4 timeout도 별도 후속 항목이다. 새 디자인 선택이 기존 기능 결함 수정이나 가격 경로 검증을 막지는 않았다.
