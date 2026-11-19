"""Read-only source audit: before/after rules, raw frequencies, source hashes."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sqlite3

from common.category_l2 import RULES, TOLERANCE, match_rule
from data_pipeline.state import write_json

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evaluation/reports"


def legacy_match(category, text):
    text = (text or "").casefold()
    for order, (label, keywords, _) in enumerate(RULES[category], start=1):
        keyword = next((word for word in keywords if word in text), None)
        if keyword or not keywords:
            return {"label": label, "keyword": keyword, "order": order}


def audit():
    db = ROOT / "data/raw/catalog_candidate.sqlite"
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
        rows = connection.execute("SELECT id, category, sub_category FROM products ORDER BY id").fetchall()
        sql_counts = {}
        for category, rules in RULES.items():
            clauses, params = [], []
            for label, keywords, _ in rules:
                if not keywords:
                    clauses.append("ELSE ?")
                    params.append(label)
                    continue
                conditions = []
                for word in keywords:
                    source = "replace(sub_category,'점퍼','')" if word == "퍼" else "sub_category"
                    conditions.append(f"instr({source}, ?) > 0")
                    params.append(word)
                clauses.append("WHEN (" + " OR ".join(conditions) + ") THEN ?")
                params.append(label)
            query = "SELECT label,count(*) FROM (SELECT CASE " + " ".join(clauses)
            query += " END label FROM products WHERE category=?) GROUP BY label"
            sql_counts[category] = dict(connection.execute(query, [*params, category]).fetchall())
        candidates = connection.execute(
            "SELECT id,category,sub_category,name FROM products WHERE sub_category IN ('츄리닝 팬츠','퍼')").fetchall()
        candidate_provenance = connection.execute(
            "SELECT product_id,original_value,cleaned_value,status FROM attribute_provenance "
            "WHERE product_id IN ('7376476','5492383') AND attribute='sub_category'").fetchall()
    before, after, raw = Counter(), Counter(), Counter()
    changed = []
    for item_id, category, text in rows:
        old, new = legacy_match(category, text), match_rule(category, text)
        before[category, old["label"]] += 1
        after[category, new["label"]] += 1
        raw[category, text] += 1
        if old != new:
            changed.append({"item_id": item_id, "category": category, "sub_category": text,
                            "before": old, "after": new})
    comparisons = []
    for category, rules in RULES.items():
        for label, _, expected in rules:
            old, new = before[category, label], after[category, label]
            comparisons.append({"category": category, "label": label, "expected": expected,
                                "before": old, "after": new, "before_difference": old-expected,
                                "after_difference": new-expected,
                                "before_percent": (old-expected)/expected*100,
                                "after_percent": (new-expected)/expected*100,
                                "exact": new == expected,
                                "within_2_percent": abs(new-expected) <= expected*TOLERANCE})
    frequencies = [{"category": category, "sub_category": text, "count": count,
                    "before": legacy_match(category, text), "after": match_rule(category, text)}
                   for (category, text), count in sorted(raw.items())]
    preservation = []
    sources = json.loads((REPORTS / "m0_handoff_hashes.json").read_text(encoding="utf-8-sig"))
    copies = json.loads((REPORTS / "m0_copy_hashes.json").read_text(encoding="utf-8-sig"))
    for row in sources:
        path = ROOT / "data/raw/handoff" / row["path"]
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        preservation.append({"path": str(path), "sha256": actual, "match": actual == row["sha256"]})
    for row in copies:
        path = Path(row["copy"])
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        preservation.append({"path": str(path), "sha256": actual, "match": actual == row["sha256"]})
    result = {"source_rows": len(rows), "distinct_raw_subcategories": len({r[2] for r in rows}),
              "comparisons": comparisons, "raw_frequencies": frequencies,
              "changed_products": changed, "source_preservation": preservation,
              "independent_sql_counts": sql_counts,
              "independent_sql_matches": all(sql_counts[r['category']][r['label']] == r['after'] for r in comparisons),
              "investigation_candidates_not_reclassified": candidates,
              "candidate_provenance": candidate_provenance}
    write_json(REPORTS / "recovery_category_audit.json", result)
    lines = ["중분류 원천 전체 감사: 26개 그룹 + 상의 기타 = 27개 라벨", "",
             "대분류 | 라벨 | 기준 | 수정 전 | 수정 후 | 전 차이(%) | 후 차이(%) | 정확 | ±2%"]
    for row in comparisons:
        lines.append(f"{row['category']} | {row['label']} | {row['expected']} | {row['before']} | "
                     f"{row['after']} | {row['before_difference']:+d} ({row['before_percent']:+.4f}%) | "
                     f"{row['after_difference']:+d} ({row['after_percent']:+.4f}%) | "
                     f"{'PASS' if row['exact'] else 'FAIL'} | {'PASS' if row['within_2_percent'] else 'FAIL'}")
    lines += ["", "원문별 빈도 및 실제 매칭 순서 (fallback은 keyword=None)"]
    for row in frequencies:
        lines.append(json.dumps(row, ensure_ascii=False))
    (REPORTS / "RECOVERY_CATEGORY_AUDIT.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "changed_products": len(changed),
                      "exact": sum(r["exact"] for r in comparisons),
                      "within_2_percent": sum(r["within_2_percent"] for r in comparisons),
                      "source_files": len(preservation), "preserved": all(r["match"] for r in preservation)},
                     ensure_ascii=False))


if __name__ == "__main__":
    audit()
