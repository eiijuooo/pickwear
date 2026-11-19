"""Capture recovery evidence without mutating the running collection checkpoint."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from data_pipeline.catalog_io import capture_assets
from data_pipeline.state import write_json

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evaluation/reports"
SEOUL = timezone(timedelta(hours=9))
RATE_WINDOW = 1.0


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def events(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # A live JSONL writer may not have finished its final line.
    return rows


def main():
    assets, _, state, snapshot = capture_assets(ROOT / "data/processed")
    checked = datetime.now(SEOUL).isoformat()
    live = events(state["log_path"])
    requests = [e for e in live if e["event"] == "image_request"]
    times = [e["monotonic"] for e in requests]
    max_window, end = 0, 0
    for start, value in enumerate(times):
        while end < len(times) and times[end] < value + RATE_WINDOW:
            end += 1
        max_window = max(max_window, end-start)
    old = read(ROOT / "data/runs/20261115-163625-bf970d0c/manifest.json")
    failed_ids = {r["item_id"] for r in old["failures"]}
    before = read(REPORTS / "recovery_objects_before.json")
    after = read(REPORTS / "recovery_objects_after_boundary.json")
    old_ok = {Path(key).stem for key in before["objects"] if key.startswith("images/original/")}
    skipped = {e["item_id"] for e in live if e["event"] == "item" and e["action"] == "skipped"}
    final_skips = {e["item_id"] for e in live if e["event"] == "item" and e["action"] == "skipped_final_failure"}
    requested = {e["item_id"] for e in requests}
    category = read(REPORTS / "recovery_category_audit.json")
    catalog = read(REPORTS / "m1b_result.json")
    boundary = events(REPORTS / "recovery_boundary_run.jsonl")
    repeat = events(REPORTS / "recovery_boundary_repeat.jsonl")
    evidence = {
        "checked_at": checked, "collection_snapshot": snapshot,
        "state": state, "total_rows": len(assets),
        "status_total_10410": sum(state["status_counts"].values()) == 10410,
        "live_logged_items": sum(e["event"] == "item" for e in live),
        "live_http_requests": len(requests), "live_http_retries": sum(e["attempt"] > 1 for e in requests),
        "minimum_request_interval": min((b-a for a,b in zip(times,times[1:])), default=None),
        "max_requests_per_second": max_window,
        "prior_600_skipped": len(old_ok & skipped), "prior_600_http_requests": len(old_ok & requested),
        "prior_8_final_404_skipped": len(failed_ids & final_skips),
        "prior_8_final_404_http_requests": len(failed_ids & requested),
        "prior_1200_objects_unchanged": all(after["objects"].get(k) == v for k,v in before["objects"].items()),
        "boundary_new_successes": [e["item_id"] for e in boundary if e["event"] == "item" and e["action"] == "success"],
        "boundary_repeat": repeat[-1], "category_sql_agrees": category["independent_sql_matches"],
        "source_files_preserved": sum(r["match"] for r in category["source_preservation"]),
        "current_exists": (ROOT / "data/index/current").exists(),
        "development_version": catalog["catalog_version"],
        "failure_list": [{"item_id": a["item_id"], "status": a["status"], "reason": a["failure_reason"],
                          "attempts": a["attempts"]} for a in assets.values() if a.get("failure_reason")],
    }
    write_json(REPORTS / "recovery_evidence.json", evidence)
    counts = state["status_counts"]
    lines = [f"수집 장애 복구 및 중분류 조사 보고 — {checked}",
        "상태: 전체 수집 진행 중. 최종 발행 보류, current 없음. 9개 컨테이너 설계 유지, M2 이후/AI/DB 수정 없음.", "",
        "1. 원인과 한계",
        "기존 run 20261115-163625-bf970d0c는 608건(성공600,404 8) 후 ValueError 종료. 미처리9802.",
        "마지막 완료 ID3463335. 원천 문자열 ID 순서의 다음 상품은3466549이며, 이 상품의 HTTP 요청 로그 전에 실패.",
        "역사 로그에는 error_type만 있고 traceback/메시지/현재 ID가 없으며 당시 stderr도 비어 있음. 원래 전체 traceback은 복구 불가.",
        "재현된 정확한 결함: s2_store_images.py의 기존45행 Downloader.wait가 while 조건과 sleep 계산에서 시계를 두 번 읽음.",
        "마감시각을 사이에 지나면 time.sleep(음수)가 ValueError: sleep length must be non-negative를 발생시킴.",
        "수정 전 테스트의 전체 traceback: recovery_red_test.txt. 수정 후 동일 테스트 통과. 당시 종료의 유력 원인이지만 역사 traceback 부재로 동일 원인임을 단정하지 않음.",
        "수정: 시각을 한 번 읽어 remaining을 계산하고 remaining<=0이면 종료. 예외를 삼키거나 상품을 invalid로 바꾸지 않음.",
        "실제3466549 이미지 수집/디코딩/썸네일 생성 성공. 이미지 불량으로 처리하지 않음.",
        "추가: 최종404 보존, 요청/재시도 별도 계수, --start-id 경계, 인프라 장애 종료 원인/상품/스택 위치 기록.",
        "감독 프로세스가 worker 종료를 회수해 오래된 running 상태를 failed로 보정. Status도 실제 잠금 확인 후 보정.",
        "예외 메시지·지역변수는 비밀 노출 방지를 위해 기록하지 않고 예외 종류와 프레임 위치만 남김.",
        "디스크 자체가 기록 불가능하면 어떤 상태 파일도 갱신할 수 없으므로 stderr/프로세스/잠금 확인이 필요.", "",
        "2. 실제 복구 검증",
        "600개 원본+600개 썸네일 전체를 읽어 SHA-256/크기/디코딩/WebP 대조: 이슈0.",
        "ID3463335부터12건 실행: 기존1건 skipped + 중단상품3466549 포함 신규11건 성공, HTTP11회, 재시도0.",
        "검증 후611 original/611 thumbnail, assets611ok+8not_found+9791pending. 객체/기록 이슈0.",
        "동일12건 재실행:12건 skipped, HTTP0회. 기존1200 객체 ETag/크기 동일.",
        f"전체 재개 로그: 기존600건 skip={evidence['prior_600_skipped']}, 해당 HTTP={evidence['prior_600_http_requests']}.",
        f"기존404 8건 최종실패 재사용={evidence['prior_8_final_404_skipped']}, 해당 HTTP={evidence['prior_8_final_404_http_requests']}.",
        f"실제 최소 요청 간격={evidence['minimum_request_interval']}초, 임의1초 구간 최대={max_window}회(재시도 포함).", "",
        "3. 현재 진행 (원자적 체크포인트 기준; 실시간 로그는 더 앞설 수 있음)",
        f"확인시각={checked}; checkpoint={state['updated_at']}; state={state['state']}",
        f"성공={counts.get('ok',0)}, 최종404={counts.get('not_found',0)}, invalid={counts.get('invalid',0)}, 미처리/pending={counts.get('pending',0)}, 합계={sum(counts.values())}",
        f"이번 run 처리상품={state['processed_count']}; checkpoint HTTP={state['image_requests']}; HTTP재시도={state.get('http_retries')}",
        f"로그까지 처리상품={evidence['live_logged_items']}; HTTP={len(requests)}; 재시도={evidence['live_http_retries']}",
        f"실제 worker PID={state['pid']}; supervisor PID={state.get('supervisor_pid')}; run={state['run_id']}",
        "Windows venv redirector 때문에 프로세스 트리에 wrapper와 실제 Python이 각각 보임. 단일 worker의 부모-자식 체인이며 중복 수집기가 아님.",
        f"진행로그={state['log_path']}",
        "stdout=data/logs/20261116-024016-614.stdout.jsonl; stderr=data/logs/20261116-024016-614.stderr.log",
        "실행 시작 후 여러 체크포인트에서 진행 증가 및 실제 worker 생존 확인. 수집 완료 아님.", "",
        "4. 중분류 전수 비교와 잔여 차이",
        "26개 그룹+상의 기타=27개. 10410건 전부 포함, 원문 수정/제외 없음. 독립 SQLite CASE 집계와 Python 결과 모두 일치.",
        "27개 전체 기준/수정전후/차이/차이율/정확/±2%와 모든 원문 빈도/키워드/순서는 RECOVERY_CATEGORY_AUDIT.txt 및 recovery_category_audit.json 참조.",
        "수정 후 정확23/27, ±2%27/27. 아래4개만 정확 불일치:",
        "스웨트/트레이닝:769→실제768(-1,-0.1300%). 코튼/기타 팬츠:876→877(+1,+0.1142%).",
        "플리스/무스탕:178→179(+1,+0.5618%). 재킷/점퍼:1156→1155(-1,-0.0865%).",
        "외투 수정 전360/974. 점퍼174, 항공점퍼2, 항공 점퍼2, 야구점퍼1, 야상 점퍼1, 야상점퍼1 총181건이6순위 퍼 오탐에서9순위 fallback으로 이동.",
        "남은 플리스/무스탕179=플리스144+무스탕21+실제퍼14(퍼 재킷13+퍼1). 실제퍼는 삭제하지 않음.",
        "단독퍼 ID5492383(FLUFFY MIX FUR JACKET, LIGHT GRAY)는 원문/provenance 모두 퍼, source_provided_unverified. 이것을 제외하면 표178이 되지만 근거 없는 제외이므로 하지 않음.",
        "바지768=스웨트375+트레이닝168+조거97+트랙113+플리스13+저지2. 나머지877은8순위 fallback.",
        "ID7376476 원문 츄리닝 팬츠1건은 현재6개 키워드에 없어서 fallback. 동의어를 추가하면769/876이 되지만 이번 허용 범위 밖이므로 변경하지 않음.",
        "해당 provenance 원문/정규화값 모두 츄리닝 팬츠, source_provided_unverified. 기준표 작성 시 이 동의어를 썼다는 역사 근거는 없어 원인으로 확정하지 않음.",
        "제안(미적용): 현재 명시 규칙을 유지한다면 기준값769→768,876→877,178→179,1156→1155로 정정 검토. 바지 동의어 추가안은 별도 승인/설계 결정 필요.",
        "기준표 숫자와13.2 수용 문구는 변경하지 않음. 정확 불일치가 있는 동안 발행 차단 검사를 추가.", "",
        "5. SPEC4.3 최소 설명 변경",
        '변경 전: 같은 대분류 안에서 표의 위에서 아래 순서로 키워드 포함 여부를 검사하고 처음 맞는 그룹을 쓴다. 순서가 중요하다("티셔츠"가 "셔츠"보다 먼저 걸려야 한다).',
        '변경 후: 위 문장 유지 + 단, 플리스/무스탕의 "퍼" 키워드는 "점퍼" 안의 "퍼"만으로는 매칭하지 않는다. "점퍼" 밖의 실제 "퍼" 표현 및 "플리스"·"무스탕" 키워드는 그대로 매칭하며, 다른 키워드의 우선순위는 바꾸지 않는다.',
        "이유: 사용자 승인한 단어 내부 오탐만 제거. 다른 우선순위/키워드/수치 변경 없음.", "",
        "6. 개발용 S4~S8 재실행 (최종 산출물 아님)",
        f"버전={catalog['catalog_version']}, mode={catalog['mode']}, published={catalog['published']}",
        json.dumps(catalog["summary"], ensure_ascii=False, indent=2),
        json.dumps(catalog["index"], ensure_ascii=False, indent=2),
        "벡터10282x768 float32 검증/정규화, 상품별 보유10282/미보유128. 모델 버전 검증 false 유지.",
        "필터 ID/NPY/FAISS 전행 정렬 및 자기 자신 제외 top40 통과. 기존 개발용10279를 목표로 고정하지 않음.",
        "개발 스냅샷 has_image789=assets ok789. 검증 시 MinIO는 이미814개로 증가: 객체 수/키 검사는 FAIL(동시 수집 중 다른 시점 비교), 최종 전체 검증은 미확인.",
        "직전 current가 없어 서비스90% 비교 N/A. 발행 실패 시 current 보존 테스트 통과. 실제 current는 계속 없음.",
        "단계별 입력→출력 (S1~S3은 수집 실행 체크포인트 출처, S4~S8은 이번 실행):"]
    lines += [f"{s['stage']} {s['in']}→{s['out']}, dropped={s['dropped']}, seconds={s['seconds']:.3f}, {s['execution']}"
              for s in catalog["stages"]]
    lines += ["산출물:", *[str(ROOT / "data/index" / catalog["catalog_version"] / name) for name in catalog["artifacts"]],
        str(ROOT / "data/index" / catalog["catalog_version"] / "manifest.json"), "",
        "7. 테스트와 수용 기준",
        "수정 전 재현1건 ERROR → 수정 후 통과. 기존40+추가6=46/46 통과(recovery_tests.txt).",
        "추가6: 음수대기,404재사용/URL변경,인프라·예상외ValueError전파,감독종료상태·체크포인트보존,퍼/점퍼/우선순위,저장소장애시pending보존.",
        "기존 정상/404/손상/작은이미지/재시도/속도/skip,분류/큐레이션/페르소나/벡터/이웃/발행실패보존 테스트 통과.",
        "M1a13.2 성공률·실패목록 manifest: PASS; 재실행 정상건 skip: PASS; 전체수집완료/최종성공률: 미확인(진행중).",
        "M1b13.2 중분류 정확일치: FAIL(23/27); 4.3 ±2%: PASS(27/27); 묶음266: PASS; 단계별깔때기: PASS.",
        "M1b 최종이미지/최종객체정합성/최종발행: 미확인 및 보류. 현재 개발 산출물 객체비교 FAIL을 통과로 바꾸지 않음.",
        "원천17+입력사본3=20개 SHA-256 모두 M0와 일치. 상세 해시는 recovery_category_audit.json source_preservation.",
        "8. 실제 실행 및 이후 명령 (프로젝트 루트 PowerShell)",
        r".\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_collection_recovery -v",
        r".\.venv\Scripts\python.exe -X utf8 -m tools.verify_image_assets",
        r".\.venv\Scripts\python.exe -X utf8 -u -m data_pipeline.collection_supervisor --start-id 3463335 --limit 12",
        "위 경계 명령은 두 번 실행. 첫 실행11신규, 재실행0HTTP.",
        r".\tools\collect_images.ps1 -Action Start",
        r".\tools\collect_images.ps1 -Action Status",
        r".\.venv\Scripts\python.exe -X utf8 -m tools.audit_recovery_categories",
        r".\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v",
        r".\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog",
        "안전중지: .\\tools\\collect_images.ps1 -Action Stop; Status에서 stopped/프로세스종료 확인 후 Start로 재개.",
        "이미 실행 중일 때 Start를 반복하지 않는다. 컴퓨터와 Docker를 켜 두면 대화 종료 후에도 진행.",
        "완료 후 위 run_catalog로 최신 assets 재검증. 기준표/규칙 결정과 모든 수용 기준 통과 후에만:",
        r".\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog --publish",
        "현재 --publish는 수집 잠금 또는 미완료/정확불일치로 차단됨. 이번 실제 최종발행 실행 없음.", "",
        "9. 변경 파일",
        "수정: data_pipeline/s2_store_images.py, run_images.py, run_catalog.py; common/category_l2.py; tools/collect_images.ps1; tests/test_catalog_rules.py; SPEC.md; README.md.",
        "추가: data_pipeline/collection_supervisor.py; tests/test_collection_recovery.py; tools/audit_recovery_categories.py; tools/report_collection_recovery.py.",
        "보고서: recovery_*.json/jsonl/txt, RECOVERY_REPORT.txt, RECOVERY_CATEGORY_AUDIT.txt 및 새 개발용 m1b_result.json.",
        "정상 진행 갱신: assets.parquet, m1a_assets/*.json, progress/manifest/로그, processed items/persona, 버전별 산출물, MinIO 이미지와 manifest.",
        "기존 M0/M1a/M1b 텍스트 보고와 이전 개발버전은 보존. 전체9컨테이너 설정/원천/벡터/.env 변경 없음."]
    (REPORTS / "RECOVERY_REPORT.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(json.dumps({k:evidence[k] for k in ("checked_at", "source_files_preserved", "prior_600_skipped",
          "prior_8_final_404_skipped", "minimum_request_interval", "max_requests_per_second", "current_exists")}, ensure_ascii=False))
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
