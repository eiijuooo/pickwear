# V1_MINIO_VERIFICATION_REPORT — 2026-11-19

검사 시각(KST): 2026-11-19T19:06:29.773804+09:00 ~ 2026-11-19T19:06:50.218549+09:00
이 보고서는 기존 V1 복귀 검증의 추가 확인이다. 이전 보고서·복구 증거는 수정하지 않았다.

## 최종 판정

| 항목 | 판정 | 확인한 범위 |
|---|---|---|
| MinIO 연결 정상 | 정상 | 실제 버킷 HeadBucket·전체 ListObjectsV2·표본 GetObject 성공. 기존 이미지/컨테이너/볼륨 일치. healthy만으로 판정하지 않음. |
| 상품 이미지 구성 정상 | 정상 | 발행 assets의 ok10,246상품 원본·썸네일 키 전체와 양방향 대조. 누락·추가·중복·0바이트 없음. |
| 바이트 검증 범위 | 표본6객체 정상, 전체 바이트 미검증 | 3상품×원본/썸네일을 실제 읽고 디코딩. 원본3개는 assets SHA-256 일치. gateway6응답이 직접 조회6객체와 SHA-256 일치. |

## 1. 컨테이너·볼륨·발행본

- 현재 이미지: `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924`.
- V1 이미지: `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924`. 동일: True.
- 같은 컨테이너: True. 상태 `running/healthy`, 시작 `2026-11-16T16:27:21.935982535Z`, restart count 0.
- 실제 데이터 마운트: `pickwear_minio_data` → `/data`. V1 원본 Docker inspect(DPAPI 보관본)와 현재 마운트 동일: True.
- 원래 MinIO 이미지가 로컬 이미지 저장소에서 사라졌다는 과거 복구 자료의 한계는 별개다. 현재 실행 컨테이너의 데이터 볼륨 보존과 향후 원본 이미지 재생성 가능성을 혼동하지 않는다.
- 실제 버킷 `pickwear`, V1 비공개 환경설정의 버킷 `pickwear`와 일치. 비밀값은 메모리에서만 사용하고 출력하지 않았다.
- gateway `/health` 버전, gateway 컨테이너의 `/data/index/current`, host current 모두 `v20261116-0441`.
- 검사 assets: `data/index/v20261116-0441/assets.snapshot.parquet`. 현재 gateway가 참조하는 파일과 host 파일 SHA 일치: `73386ccef502ed90358562fb1d0c7a977186dd99c0e79a8f9d9a30b91b8b377c`.
- assets10,410행: ok10,246 / not_found164. 수집 실패164개를 있어야 할 상품 이미지로 잘못 집계하지 않았다.

## 2. 전체 목록 대조 — 바이트 전수검사 아님

ListObjectsV2 MaxKeys1000으로 ContinuationToken을 끝까지 사용해 **21페이지, 20,528객체**를 조회했다. 마지막 페이지 IsTruncated=false 확인. 페이지별 수와 모든 키/크기/ETag/수정시각은 `inventory.json`에 있다.

| 영역 | 실제 객체 수 | 정상 상품 assets와의 관계 |
|---|---:|---|
| images/original/ | 10,246 | 예상 원본 키 전체와 동일 |
| images/thumb/ | 10,246 | 예상 썸네일 키 전체와 동일 |
| uploads/ | 25 | 사용자 업로드 영역; 상품 이미지 비교에서 제외 |
| runs/ | 11 | 실행 메타데이터 영역; 상품 이미지 비교에서 제외 |
| 기타 prefix | 0 | 없음 |

| 검사 | 결과 |
|---|---:|
| 원본 누락 | 0 |
| 썸네일 누락 | 0 |
| 예상 밖 원본 객체 | 0 |
| 예상 밖 썸네일 객체 | 0 |
| 크기0 객체(버킷 전체 목록) | 0 |
| 목록 중복 키 | 0 |
| 정상 assets의 빈 object_key/thumb_key | 0 |
| 여러 정상 상품이 중복 참조한 원본/썸네일 키 | 0 / 0 |

총수만 비교하지 않고 각각 `예상 키−실제 키`, `실제 상품 이미지 키−예상 키`를 확인했다. uploads/runs36개는 정상적으로 분리한 비상품 영역이며 '예상 밖 상품 이미지'로 분류하지 않는다. runs/11개의 과거 바이트 동일성 및 uploads/25개의 업무 내용은 검사하지 않았다.

수명 규칙은 읽기만 했다: `uploads-seven-days`, Enabled, Filter.Prefix=`uploads/`, Expiration.Days=7. 현재 규칙은 상품 원본·썸네일·runs에 적용되지 않는다. 업로드의 정상 만료는 상품 이미지 손실과 구분한다. 현재 객체 총수를 과거 이전 묶음20,503개와 단순 비교해 손실로 판정하지 않는다.

이 목록은 운영 중 순차 조회한 결과이며 버킷의 원자적 스냅샷은 아니다. 이번 검증은 쓰기를 수행하지 않았지만 다른 정상 사용자의 동시 활동까지 잠그지는 않았다.

## 3. 표본 바이트·디코딩

발행 상품에서 approved/flagged이면서 assets ok인 상품을 대분류별 문자열 ID 오름차순 첫 상품으로 선정했다. 상품 ID를 숫자로 변환하지 않았다.

| 분류 | 상품 ID | 실제 상품명 | 원본bytes | thumbbytes | 디코딩 / 원본assetsSHA / gateway |
|---|---|---|---:|---:|---|
| top | 1015441 | 테크 스트링 맨투맨 블랙 | 70,555 | 4,112 | 정상 / 일치 / 2건 모두200 |
| pants | 1100326 | 미니멀 스탠다드 카고조거 슬랙스 | 25,671 | 7,624 | 정상 / 일치 / 2건 모두200 |
| outer | 1108007 | 베이식 블레이저 [블랙] | 162,013 | 5,136 | 정상 / 일치 / 2건 모두200 |

- 직접 MinIO: GetObject6개, Pillow verify 및 다시 열어 load6개 모두 성공. 원본 JPEG500×600, 썸네일 WEBP250×300.
- 원본3개는 실제 읽은 bytes의 SHA-256을 발행 assets.sha256과 대조, 모두 일치.
- 썸네일은 assets에 별도 SHA가 없어 과거 썸네일 바이트 동일성을 증명하지 않는다. 현재 디코딩과 gateway 전달 바이트 일치를 확인했다.
- ETag는 목록 참고값으로만 저장했다. ETag를 SHA-256으로 사용하지 않았다.
- **20,492개 상품 이미지 전체 바이트를 읽거나 SHA를 전수 대조하지 않았다. 표본 밖 객체 손상 여부는 미확인이다.**

## 4. 기존 gateway 조회

각 표본에 `GET http://127.0.0.1:8000/api/images/{item_id}?size=original` 및 `size=thumb`를 요청했다. 총6응답 HTTP200, 모두 직접 MinIO 조회와 바이트 SHA 동일, 재디코딩 성공.
`X-Request-ID`, `X-Catalog-Version=v20261116-0441`, `X-Trace` 존재를 기록했다. 정확한 ID·크기·해시·메타데이터는 `samples.json`에 있다.
고객 브라우저를 열거나 image_error 이벤트를 전송하지 않았다. API 바이트 성공을 실제 화면 렌더링 검수로 확대하지 않는다.

## 5. 보존·호출 범위

- S3 허용 API를 HeadBucket/ListObjectsV2/GetObject/GetBucketLifecycleConfiguration으로 제한하는 검사 guard를 적용했다. 업로드·삭제·동기화·bucket/lifecycle/권한 수정 없음.
- 서비스 재시작/재생성, 볼륨 변경/복구, 재수집, 파이프라인, AWS 작업 없음.
- assets/items/current/.env/registry의 시작→종료 해시 동일. 운영 MinIO 컨테이너/시작시각/마운트 동일.
- 실제 AI 공급자 호출0. 운영 누적 공급자 A3 3→3, A4 3→3, A5 10→10으로 각각 차분0. 로컬 생성 원장9→9. 로컬 embedding 원장키는 전후 미존재로 null 유지하며0으로 채우지 않았다. 기존 누적값 초기화 없음.
- GET 요청으로 서비스 접근로그·지연 관측은 추가될 수 있다. 이를 사용자 이벤트나 객체 변경으로 혼동하지 않는다.
- 연결/인증 문제·잘못된 볼륨·객체 누락은 이번 검사에서 발견되지 않았다. 표본6개 파일 손상도 발견되지 않았다. 복구 조치는 필요하지 않았으며 수행하지 않았다.

## 증거·실행

명령: `.\.venv\Scripts\python.exe -B -X utf8 evaluation/reports/v1_minio_verify_20261119/minio_verify.py`

- `inventory.json`: 전체21페이지/20,528객체 목록.
- `inventory_comparison.json`: V1 대조, prefix별 수, 양방향 차집합,0바이트,수명규칙.
- `samples.json`: 3상품×2크기의 MinIO/gateway 별 바이트 SHA·디코딩·요청 식별자.
- `preservation.json`: 파일/컨테이너/원장 종료 대조와 검증 범위.

추가 복구나 설정 변경 없이 검증을 종료한다.
