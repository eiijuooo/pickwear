# 카키 바지 검색 신고 확인 · 2026-12-09

## 확인 결과

- 고객 신고: `카키 바지` 검색에서 상품이 나오지 않음. 당시 화면이 빈 목록/오류/로딩 중이었는지는 추가 확인 중이다.
- 현재 운영 검색 서버, AI 차단 규칙/키워드 경로: 전체·여성·남성·공용 각각 HTTP 200, 30개 반환. 카탈로그의 검색 적격 카키 하의는 235개(남성124/여성53/공용58)다. 전체 카탈로그와 최초 검색 후보 수를 혼동하지 않는다.
- 실제 고객 화면: 기존 검수 계정의 남성·스트릿 설정에서 `카키 바지`를 직접 제출. 12개 카드와 카키/바지/남성·공용 조건이 표시됐다. 요청 ID `70362f30-cc0b-44cb-9583-25f76dd98500`, 카탈로그 `v20261209-0224`. 첫 상품 `7122619`, 다음 `7074182`, `7297222`. 현재 한 번의 성공이 사용자의 실패를 부정하거나 간헐 장애 부재를 증명하지 않는다.
- 응답 처리 기록: Q4 텍스트 임베딩1회, Q3 보조 해석 생략, Q5 187후보→Q6 12개. 처음 규칙 검사4건은 공급자0회다. 전체 원장은 임베딩26→28, 생성28→28이다. 본 작업의 직접 확인 요청은 임베딩1회이며 나머지 증가1회의 귀속은 확인하지 않았다. 기존 상한은 유지했다.

## 별도로 확인한 운영 결함

- Railway DNS는 gateway에 IPv4와 IPv6 주소를 모두 반환한다. gateway 실행 인자는 `--host 0.0.0.0`; IPv4 리스너만 있다.
- 실제 주소별 GET: IPv4 `/health`200, IPv6 연결 거부. nginx 로그에서도 같은 IPv6의 연결 거부가 설정/목록/코디/이미지 경로에서 확인됐다.
- 중요한 구분: nginx upstream 연결 오류 로그가 있어도 다른 주소로 연결해 최종 요청이 성공할 수 있다. 최근 검색 경로 최종 응답은200, 과거 설정 불일치409도 존재한다. **이 결함을 사용자의 해당 빈 검색 결과 원인으로 확정하지 않았다.**

## 준비한 좁은 수정

- `infra/railway/frontend.conf.template`: 플랫폼 DNS를 유지하면서 `resolver ... ipv6=off`를 추가. 실제 gateway IPv4 리스너와 프록시 주소 선택을 일치시킨다.
- 검색·추천·조건·라벨·가격·회원 인증·API를 변경하지 않는다. 신규 시작 화면은 포함하지 않는다.
- `tests/test_railway_platform.py`: gateway 리스너와 프록시 주소군 정합성 및 private-hop·URL 보존 검사.
- `tests/test_railway_public_entry.py`: Mac에서 복구된 Windows nginx.exe를 실행하지 않도록 OS 경계 수정.

## 검사와 정확한 한계

- 관련 Python13건 통과, Windows 전용 nginx1건은Mac에서건너뜀. pytest 패키지는 없었고 기존 unittest 실행기로 확인했다.
- 최초 테스트는 복구된 Windows 실행파일을 Mac에서 실행해 Exec format error가 났다. OS 경계를 고친 뒤 재검수했다. 앱 기능 실패로 기록하지 않는다.
- stdin을 nginx 설정으로 사용한 첫2회 검사는 전체 검증에 실패했다. 이를 통과로 세지 않는다.
- 실제 nginx1.28.3으로 접근 제한0600 임시 파일의 `nginx -t` 통과. 검사가 끝나면 임시파일을 삭제했고 운영 설정·worker·서비스를 재시작하지 않았다.
- 수정된 nginx를 실제 운영 연결에 적용한 검사는 아직 아니다. 운영은 기존 상태다.

## 반영 준비와 복귀

- 기준 소스 `bf611e36fec44140b0579e28362224bc9c00335f`의 배포 파일을 Git에서 읽어 기존 전송 해시와 대조했다. 현재 미승인 시작 화면·다른 미커밋 작업을 묶지 않았다.
- 후보 전송물은 기존 기준 대비 nginx template1파일만 다르다. `deployment-candidate.json`에 파일별 해시와 묶음 해시를 고정했다.
- 정확한 후보 묶음 해시: `52899f612e9a1eb34b68d7311e4109979194ec62839a2490d7b18b09db716fa7`.
- 기존 제공 번들 `index-BF5WYhF4.js`/`index-m5Ts5Ys0.css`를 유지하는 frontend 단독 재배포 범위다. 현재 업로드·배포하지 않았다.
- 복귀 기준 frontend deployment `d9393cd2-018e-49ca-9e9c-070a7bdc5f78`, 이미지 `sha256:ef71c61844b392eee04cf67c82e00ef3c9be1bb23ebed0d41f96c645c7bce237`. 실제 배포 직전 상태가 여전히 같은지 재확인한다. 설정·회원자료·볼륨·backend는 변경하지 않는다.

자료: `output/search-khaki-20261209/initial-diagnostic.json`, `upstream-diagnostic.json`, `search-route-history.json`, `browser-result.txt`, `customer-result.jpg`, `tests.txt`, `nginx-validation-regular-file.json`, `deployment-candidate.json`.

## 사용자 후속 확인

사용자가 “지금은 상품이 나옴”이라고 답했다. 현재 결과 표시는 사용자도 확인했으나 당시 실패의 정확한 원인은 확정하지 않았다. nginx 수정 후보는 운영에 반영하지 않았고 현재 성공을 해당 미배포 수정의 효과로 기록하지 않는다.
