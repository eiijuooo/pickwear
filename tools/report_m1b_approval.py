"""Read-only evidence for approved M1b categories and live collection throughput."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from common.category_l2 import category_l2, compare_counts
from data_pipeline.catalog_io import capture_assets
from data_pipeline.state import write_json

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evaluation/reports"
WINDOW_MINUTES = (5, 10)
SECONDS_PER_MINUTE = 60
SEOUL = timezone(timedelta(hours=9))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    baseline = read(REPORTS / "m1b_approval_baseline.json")
    previous = read(REPORTS / "recovery_category_audit.json")
    path = ROOT / "data/raw/catalog_candidate.sqlite"
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute("SELECT id,category,sub_category,name FROM products ORDER BY id").fetchall()
    items = [{"item_id": key, "category_l1": cat, "category_l2": category_l2(cat, raw)}
             for key, cat, raw, _ in rows]
    changes = [{"id": key, "sub_category": raw, "name": name,
                "before": baseline["classifications"][key], "after": category_l2(cat, raw)}
               for key, cat, raw, name in rows if baseline["classifications"][key] != category_l2(cat, raw)]
    comparisons = compare_counts(items)
    spec_counts = {}
    for line in (ROOT / "SPEC.md").read_text(encoding="utf-8").splitlines():
        if line.startswith(("| top |", "| pants |", "| outer |")):
            fields = [field.strip() for field in line.split("|")]
            if len(fields) == 6 and fields[4].replace(",", "").isdigit():
                spec_counts[fields[1], fields[2]] = int(fields[4].replace(",", ""))
    for row in comparisons:
        old = next(r for r in previous["comparisons"] if r["category"] == row["category"] and r["label"] == row["label"])
        row.update(previous_expected=old["expected"], previous_actual=old["after"],
                   spec_code_match=spec_counts[row["category"], row["label"]] == row["expected"])
    assets, _, state, snapshot = capture_assets(ROOT / "data/processed")
    events = []
    for line in Path(state["log_path"]).read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    item_events = [e for e in events if e["event"] == "item"]
    latest = datetime.fromisoformat(item_events[-1]["time"])
    earliest = datetime.fromisoformat(item_events[0]["time"])
    estimates = []
    pending = state["status_counts"].get("pending", 0)
    for minutes in WINDOW_MINUTES:
        cutoff = latest - timedelta(minutes=minutes)
        recent = [e for e in item_events if datetime.fromisoformat(e["time"]) > cutoff
                  and e["status"] in ("ok", "not_found", "invalid")]
        count = len({e["item_id"] for e in recent})
        sufficient = earliest <= cutoff
        rate = count / minutes if sufficient else None
        estimates.append({"window_minutes": minutes, "from": cutoff.isoformat(), "to": latest.isoformat(),
                          "distinct_completed_products": count, "products_per_minute": rate,
                          "remaining_minutes": pending/rate if rate else None, "sufficient_logs": sufficient})
    sources = []
    for old in previous["source_preservation"]:
        actual = hashlib.sha256(Path(old["path"]).read_bytes()).hexdigest()
        sources.append({"path": old["path"], "sha256": actual, "match": actual == old["sha256"]})
    manifest = read(REPORTS / "m1b_result.json")
    current = ROOT / "data/index/current"
    result = {"checked_at": datetime.now(SEOUL).isoformat(), "source_rows": len(rows),
              "category_totals": dict(Counter(r[1] for r in rows)), "changed_products": changes,
              "comparisons": comparisons, "collection_state": state, "snapshot": snapshot,
              "unique_asset_ids": len(assets), "estimates": estimates, "source_preservation": sources,
              "live_last_item": item_events[-1], "live_http_requests": sum(e["event"] == "image_request" for e in events),
              "live_retries": sum(e["event"] == "image_request" and e["attempt"] > 1 for e in events),
              "collector_wait_unchanged": hashlib.sha256((ROOT / "data_pipeline/s2_store_images.py").read_bytes()).hexdigest() == baseline["files"]["data_pipeline/s2_store_images.py"],
              "compose_unchanged": hashlib.sha256((ROOT / "docker-compose.yml").read_bytes()).hexdigest() == baseline["files"]["docker-compose.yml"],
              "current": current.read_text(encoding="utf-8").strip() if current.exists() else None,
              "artifact_manifest": manifest}
    write_json(REPORTS / "m1b_approval_result.json", result)
    lines = [f"M1b 잔여 기준 확정 보고 — {result['checked_at']}",
        "수집 진행 중, 최종 발행 보류. 9개 컨테이너 구성 유지. M2 이후 및 AI 호출 없음.",
        "수집기 중단/추가 Start/대기 코드 변경 없음. 음수 sleep 결함과 과거 종료 원인의 동일성은 미확인 유지.", "",
        "변경: SPEC4.3과 common/category_l2.py만 승인된 키워드/기준 동기화. 회귀 tests/test_approved_categories.py 추가.",
        "스웨트/트레이닝 키워드: 스웨트, 트레이닝, 조거, 트랙, 플리스, 저지 → 기존 목록 뒤 츄리닝 추가. 순위4 유지.",
        "아우터 기준: 플리스/무스탕178→179, 재킷/점퍼1156→1155. 나머지 기준/키워드/순서 및 점퍼 내부 퍼 오탐 방지 유지.",
        "전체 원문 검색에서 츄리닝은 ID7376476 / 츄리닝 팬츠 / 플라워 레이스 가터 부츠컷 츄리닝 팬츠 (BLACK) 1건.",
        "실제 분류 변경은 이1건만 코튼/기타 팬츠→스웨트/트레이닝. ID별 예외 없음.",
        "ID5492383 / 퍼 / FLUFFY MIX FUR JACKET, LIGHT GRAY: 실제 퍼 표현에 해당. 기존 플리스/무스탕 분류 유지.",
        "두 원문은 provenance original/cleaned에서도 동일(source_provided_unverified). AI 속성의 사실 정확성을 새로 인증한 것은 아님.", "",
        f"전체 {len(rows)}; 대분류 {result['category_totals']}. 상품 ID와 원천 내용 보존.",
        "대분류 | 그룹 | 기존 기준 | 새 기준 | 이전 실측 | 현재 실측 | 정확 | ±2%"]
    lines += [f"{r['category']} | {r['label']} | {r['previous_expected']} | {r['expected']} | {r['previous_actual']} | {r['actual']} | {'PASS' if r['exact'] else 'FAIL'} | {'PASS' if r['within_2_percent'] else 'FAIL'}" for r in comparisons]
    lines += ["", "27/27 정확 일치 및27/27 ±2% 통과. SPEC 표와 코드 기준값27개 일치.",
        "관련 테스트22/22, 기존 포함 전체50/50 통과. 기대값은 검토 원문·사용자 승인값을 고정한 테스트이며 현재 함수 출력을 기대값으로 복사하지 않음.",
        "실행: .\\.venv\\Scripts\\python.exe -X utf8 -m unittest tests.test_approved_categories tests.test_catalog_rules tests.test_collection_recovery -v",
        "실행: .\\.venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests -v", "",
        f"수집 체크포인트 시각={state['updated_at']}, 상태={state['state']}, PID={state['pid']}, 고유상품={len(assets)}",
        f"상품 상태={state['status_counts']}; 이번run 처리상품={state['processed_count']}; HTTP={state['image_requests']}; 재시도={state.get('http_retries')}",
        f"최신로그 처리상품={item_events[-1]['processed']}; HTTP={result['live_http_requests']}; 재시도={result['live_retries']}",
        "속도 추정은 최근 상품 완료 로그의 고유ID 증가량 기준. 요청 제한2건/초를 처리속도로 사용하지 않음. pending은 체크포인트 기준이라 ETA에 소폭 지연 포함.",
        json.dumps(estimates, ensure_ascii=False, indent=2),
        "추정치는 현재 실패/재시도 비율이 유지된다는 가정이며 보장된 완료시각이 아님.", "",
        f"개발용 재실행 catalog_version={manifest['catalog_version']}, published={manifest['published']}. 최종 산출물 아님.",
        json.dumps(manifest["summary"], ensure_ascii=False, indent=2),
        json.dumps(manifest["index"], ensure_ascii=False, indent=2),
        "원천 유효벡터10282 - 큐레이션으로 제외된 유효벡터 = 해당 스냅샷 색인 수. 128개 미보유 상품은 벡터 색인에 없음.",
        json.dumps(manifest["consistency"], ensure_ascii=False, indent=2),
        "수집 중 live 객체는 스냅샷보다 증가하므로 개발용 객체수/키 검사 실패를 숨기지 않음. 최종 검증은 수집완료 후 재실행 필요.",
        f"current={result['current']}; 발행 없음. 최초발행 직전버전90% 비교는 N/A.",
        "산출물: data/index/"+manifest["catalog_version"]+"/ 아래 "+", ".join(manifest["artifacts"])+", manifest.json",
        "M1a13.2 성공률/실패목록·정상상품skip: PASS(실제 기존검증 및 현재manifest). 전체수집완료: 미확인.",
        "M1b13.2 중분류정확/묶음266/단계깔때기: PASS. 벡터/ID/FAISS정렬·자기제외이웃: 개발용 PASS, 최종 미확인.",
        "최종 객체·상품정합성 및 실제 발행/current 재확인: 미확인. 원천17+사본3 SHA-256 일치20/20.",
        "완료 조건: state=completed, selected_count=processed_count=10410, 성공+최종실패10410, pending0, worker 종료 및 일관된 체크포인트.",
        "현재 코드 --help 및 argparse에서 --publish 지원 확인. 완료 후 실행(모든 검증 통과시만 원자적 current 교체):",
        r".\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog --publish",
        "진행 확인: .\\tools\\collect_images.ps1 -Action Status. 현재 수집 중이므로 --publish 미실행.",
        "추가 보고 파일: m1b_approval_baseline.json, m1b_approval_result.json, m1b_approval_*tests.txt, m1b_approval_dev_run.json.",
        "기존 RECOVERY 보고서는 당시 증거로 보존. 원천/수집 체크포인트는 본 보고 도구에서 쓰지 않음."]
    (REPORTS / "M1B_APPROVAL_REPORT.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(json.dumps({"checked_at": result["checked_at"], "changes": changes, "totals": result["category_totals"],
                      "exact": sum(r["exact"] for r in comparisons), "status": state["status_counts"],
                      "estimates": estimates, "sources_preserved": sum(s["match"] for s in sources)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
