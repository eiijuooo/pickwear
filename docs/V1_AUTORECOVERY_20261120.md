# V1 재시작 자동 회복 검수 — 2026-11-20

기준 `a88fc6fa9f8bb087ed82b6780004f37456ee7312`, 브랜치 `codex/v1-remove-newness`, 시작 clean. 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119` 유지.

## 판정

| 항목 | 결과 |
|---|---|
| 과거502 | gateway 시작완료/health200 이후에도 frontend 옛upstream 연결거부. 당시 전체IP 스냅샷은 없어 그 시점 DNS원인 확정에는 한계 |
| 수정 전 동일 컨테이너 재시작 | 자동 회복 정상; 기동 중5028회, healthy 후 첫 표본200 |
| 수정 전 실제IP변경 | 결함 재현: 직접backend200·DockerDNS새IP인데 frontend는옛IP로실패 지속 |
| 수정 후 동일 컨테이너 재시작 | 자동 회복 정상; frontend 재시작/reload 없음 |
| 수정 후 실제IP변경 | 자동 회복 정상; frontend 재시작/reload 없이 실제API/POST/이미지query 통과 |
| 기존 API·인증 계약 | 실제 격리HTTP와 관련 회귀 통과; JSON404·업로드413·site/admin 이중경계 유지 |
| 프런트 디자인 자산 | 실행 HTML/JS/CSS 포함 정적파일 전체 SHA동일, nginx 설정만 변경 |
| AI/데이터 | 추가공급자0, 운영AI ON/모델/시간/한도/원장 유지, 보호35파일해시동일 |
| A4/A5 | 현재 실패기록 유지, 비동기 미구현; 별도 결정안 참조 |

## 과거 증거와 이번 재현

이전 `restart.json`은 순차stop/up 성공 시각을 기록한 파일이며 동시restart 직후의 IP전체를 보존한 자료가 아니다.
이번 읽은 원본 컨테이너 로그: gateway15:32:51.476 UTC 시작완료, 15:33:43.001 health200; search/rec도15:33:42~44 health200.
frontend15:33:51.658 UTC 요청은 `172.24.0.6:8000/api/features/...` 연결거부502다. 따라서 단순 서비스중지구간 오류로만 해석하지 않는다.
당시 search/rec 로그의 gateway발신IP 변화는 보조근거지만 완전한 Docker/DNS스냅샷을 대신하지 않는다. 이번 명시적 IP변경 재현으로 현재 고정DNS 문제를 확인했다.

운영이 아닌 기존시험폴더/볼륨만 재사용했다. 고객경유19300, 직접gateway19000, AI OFF·공급자키없음. 관리/CT/시뮬레이터까지 전체9검수를 반복하지 않고 frontend와필수5서비스만 기동했다. 표본이미지와runs도 기존 복원자료 재사용.

| 조건 | 실제IP 전→후 | health폴링표본 | 일시적 응답 | healthy관측시각(시작후초) | healthy후첫200 |
|---|---|---:|---|---:|---|
| 수정 전 동일컨테이너 | .6→.6 |30|5028/20022|12.328|첫표본(0초 차이)|
| 수정 전 재생성 | .6→.240 |16|2001/5027/클라이언트timeout8|16.688|없음;약12.7초뒤에도실패|
| 수정 후 재생성 | .240→.241 |27|20019/5027/클라이언트timeout1|15.859|첫표본(0초 차이)|
| 수정 후 동일컨테이너 | .241→.241 |27|5028/20019|13.250|첫표본(0초 차이)|

위주소는 시험네트워크172.24.0.*다. HTTP관측 timeout2초는 검수클라이언트 한도이며 서비스timeout을 바꾸지 않았다.
폴링간격0.5초에 inspect/HTTP시간이 더해진다. '0초 차이'는 같은 관측표본에서 성공했다는 뜻이지 무중단/정확히0ms복구라는 뜻이 아니다. p95시험이 아니다.
재생성은 시험용 Compose override로 비어 있는 주소를 지정했고 실제 컨테이너IP와 frontend의 getent DNS결과로 변경을 검증했다. 운영주소/네트워크/볼륨은 건드리지 않았다.
수정 전 oldIP연결오류는 changed_address_frontend.log에 있다. 직접gateway health200, DNS .240에도nginx는 .6을 사용했다.

## 확인된 원인과 최소 수정

기존 `proxy_pass http://api-gateway:8000`은 nginx 시작 때 해석한 주소를 계속 사용했다. 실제gateway재생성 뒤 DNS변경을 따라가지 못하는 조건을 재현했다.
`frontend/nginx.conf`, `frontend/production/routes.conf`에 Docker 내부resolver127.0.0.11·DNS유효5초와 고정hostname변수를 넣었다. `/api/`와 `/health` 모두 URI없는 variable proxy_pass로 원래 경로·query를 넘긴다.
HTTP connect/read/send timeout,8MB업로드한도,Host/X-Forwarded-For,Authorization제거,사이트인증/관리토큰 경계,proxy_intercept_errors off를 유지했다. 오류를200/HTML성공/캐시로 숨기지 않는다.
nginx실행버전1.28.3. 공식 근거: [proxy_pass URI/변수 규칙](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass), [resolver](https://nginx.org/en/docs/http/ngx_http_core_module.html#resolver). 확인일2026-11-20 KST.
DNS유효5초는 이번 구현의 재조회간격이며 공급자·API 시간제한과 무관하다. IPv4 Docker망을 대상으로 ipv6=off로 불필요한 AAAA조회를 제외했다.

## 실제 검증 범위

각 회복 후 실제고객프록시 경유 `/api/personas`, POST `/api/search`(AI없는키워드), 원본/썸네일 `?size=`와 SHA, POST `/api/onboarding/select`를 확인했다.
시험유저만 사용했고 결과request_id/catalog_version/trace를 확인했다. frontend시작시각이 전후같아 수동재시작/reload가 없음을 확인했다.
별도시험 production모드 컨테이너19301에서18검사: 사이트인증없음/오류/정상에 대해HTML·health·API·이미지401/200, site정상+admin토큰없음/오류401·정상200, POST검색, JSON404,9MiB요청413.
처음검수도구가 사용자X-Request-ID와응답ID동일을 잘못 기대해 assertion실패했다. gateway는원래자체ID를생성하므로 앱을바꾸지않고 검수기대값만정정했다. 토큰헤더 전달과 API응답메타데이터는실제로확인했다.
Redis장애도시험Redis만잠시중지해추천·키워드검색200과실제대체JSON을확인한뒤재시작했다. 운영Redis는무변경.
관련unittest5개,분리도구안전회귀3개 통과(skip0). 이전32개/프런트2개 등과합산하지않는다. Docker frontend빌드에서tsc --noEmit+Vitebuild통과. React소스/점수/정책변경없어전체UI/M6/A-B/성능평가미반복.
실제브라우저/실물모바일 검수아님. 실제HTTP·nginx검수다.

## 운영 반영·복귀·묶음

기존운영이미지 `pickwear-frontend:before-autorecovery-20261120` 보존. 검증한frontend만교체했고 나머지8서비스ID/이미지/시작시각동일.
현재customer3000 `/health`는gateway연결을통해200,AI ON·현재카탈로그유지. 관리8501을개편/재시작하지않았다.
이전이미지와신규이미지의정적파일해시전체동일(static_assets.json). 새이미지/설정SHA는final_preservation.json 및복구manifest에기록한다.
복귀필요시 image만이전태그로지정한override로 `docker compose -f docker-compose.yml -f OVERRIDE up -d --no-deps --wait frontend`. 데이터/원장복원금지. 이복귀는고정DNS제약도되돌리는것이므로 gatewayIP변경후수동reload가필요할수있다.

새고유묶음 `data/runtime/m10/bundle-v13-v1-autorecovery-20261120.tar`와SHA sidecar. v10/v11/v12보존. 기존객체바이트를재사용하고신규nginx코드/도구/문서를반영한다. 전체객체별바이트검사를반복하지않는다.
실행이미지추가복구본 `data/recovery/v1-autorecovery-20261120/frontend-image.tar`와manifest. 기존9이미지/병렬검색3이미지복구본과함께사용한다. 비밀.env/DPAPI/개인백업은Git/공개묶음제외.
v13전체9서비스새기동은미실행. 동일기반의이전6/9서비스기동증거와이번새frontend실행·재생성회복·소스해시를연결한다. 다른호스트image load·전체객체복원·외부배포완료가아니다.

## 운영 절차와 AI 결정

시작 `docker compose up -d --wait`; 상태 `docker compose ps`와customer `/health` 및관리 `/_stcore/health` 확인. HTML200만으로준비완료판정하지않는다.
안전재시작은 `docker compose stop` 다음 `docker compose up -d --wait`. 볼륨삭제옵션/새프로젝트명으로운영데이터대체금지.
단일gateway restart/recreate 뒤에는정상기동후customerAPI자동회복을기다린다. 기동중502는가능하며이번목표는무중단이아니다. 지속실패시backendhealth/DNS/프록시로그를먼저확인한다. 새프록시는수동reload가정상절차에필수인상태가아니다.
기존분리준비도구에같은stop/up준비절차와customerhealth검사안내를추가했다.

[A4/A5 정책결정안](V1_AI_EXECUTION_OPTIONS_20261120.md): **현재V1은A안(현시간제한+best-effortA4+사실템플릿A5)유지권장**.
B안은별도job상태·소유권·입력/취향/결과revision·중복방지·원자적호출예약·취소/만료·Redis장애를설계해야한다. A4필터는사용자적용확인, A5문장은같은결과상품에만갱신한다. 비동기화만으로5초공급자timeout이해결되지않으므로시간변경은별도결정이다. 이번에는구현하지않았다.
온보딩A4성공과검색A4/A5실패를구분하며운영AI ON·모델·3초/5초·원장유지. 실AI추가0,검수4/4·2/2표식초기화없음.

증거: `evaluation/reports/v1_autorecovery_20261120/`의prior_*로그,before/fixed_*JSON,auth_contract.json,redis_failure.json,tests.txt,tool_tests.txt,static_assets.json,final_preservation.json,completion.json.
시험환경만종료,운영9healthy확인. 원천20+발행12+current+registry+.env35파일을이전보존해시와대조했다. 사용자상태전체바이트동일성은측정하지않았으며이번쓰기는시험저장소뿐이다.
