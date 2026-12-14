"""PRISM AI integration engine. Local calculations only."""
import json
import math
import sys
from collections import defaultdict, Counter
from datetime import datetime
from statistics import mean
from urllib.parse import urldefrag
from pathlib import Path
from tempfile import NamedTemporaryFile

VERSION = "2.0"
STANCE_NAMES = {"positive": "긍정적", "negative": "부정적", "neutral": "중립적", "mixed": "복합적", "unknown": "판단 불가"}
VIEW_TYPE_NAMES = {"reported": "자료에서 확인된 입장", "inferred": "AI 추론", "insufficient": "정보 부족"}
SOURCE_NAMES = {"news": "일반 언론 보도", "corporate_official": "기업 공식 발표", "regulatory_filing": "기업 공식 공시", "government_official": "정부 공식 자료"}


def evaluate_sufficiency(article_count, source_count, view_type):
    if view_type == "insufficient":
        return "판단 보류"
    if article_count == 0:
        return "평가 가능한 근거 없음"
    if article_count == 1:
        return "제한적인 근거"
    if source_count <= 1:
        return "출처 다양성 부족"
    if article_count >= 3 and source_count >= 3:
        return "비교적 다양한 자료 확보"
    return "복수 출처 확보"


def document_key(item):
    return (str(item.get("parent_filing_id") or "").strip()
            or str(item.get("document_key") or "").strip()
            or urldefrag(str(item.get("url") or "").strip())[0])


def calculate_article_scores(evidence_list):
    # Preserve the existing dashboard fields while grouping by original document.
    groups = defaultdict(list)
    for item in evidence_list:
        key = document_key(item)
        if not key:
            continue
        groups[key].append(item)
    output = []
    for key, items in groups.items():
        ids = list(dict.fromkeys(item["article_id"] for item in items))
        output.append({"article_id": ids[0], "article_ids": ids,
                       "document_key": key, "claim_count": len(items),
                       "article_score": round(mean(item["final_score"] for item in items), 2),
                       "evidence_ids": [item["evidence_id"] for item in items]})
    return output


def evaluate_perspective(view, evidence_map):
    ids = list(dict.fromkeys(view.get("evidence_ids", [])))
    originals = {item["evidence_id"]: item for item in view.get("evidence_details", [])}
    matched, unmatched = [], []
    for eid in ids:
        weighted, original = evidence_map.get(eid), originals.get(eid)
        if (weighted is None or original is None
                or weighted.get("article_id") != original.get("article_id")
                or weighted.get("url") != original.get("url")
                or weighted.get("content") != original.get("content")
                or not str(weighted.get("evidence") or "").strip()
                or weighted.get("evidence") != original.get("original_evidence")
                or weighted.get("claim_type") != original.get("type")
                or weighted.get("source") != original.get("source")
                or weighted.get("source_type", "news") != original.get("source_type", "news")
                or (document_key(weighted) and document_key(original) and document_key(weighted) != document_key(original))):
            unmatched.append(eid)
            continue
        matched.append(weighted)
    groups = calculate_article_scores(matched)
    sources = sorted({str(i.get("source") or "").strip().lower() for i in matched if str(i.get("source") or "").strip()})
    unknown_documents = sum(not document_key(i) for i in matched)
    view_type = view.get("view_type", "insufficient")
    stance = view.get("stance", "unknown")
    insufficient = view_type not in ("reported", "inferred") or stance not in ("positive", "negative", "neutral", "mixed")
    sufficiency = evaluate_sufficiency(len(groups), len(sources), "insufficient" if insufficient else view_type)
    score = None
    if unmatched:
        sufficiency = "근거 연결 불일치 확인 필요"
    elif unknown_documents:
        sufficiency = "원문 식별 정보 부족"
    elif groups and not insufficient:
        score = round(mean(g["article_score"] for g in groups), 2)
    return {
        "stakeholder": view["stakeholder"], "stance": stance, "view_type": view_type,
        "main_interest": view.get("main_interest", ""), "interpretation": view.get("interpretation", ""),
        "benefits": view.get("benefits", []), "risks": view.get("risks", []),
        "counterargument": view.get("counterargument", ""), "uncertainty": view.get("uncertainty", ""),
        "support_score": score, "sufficiency": sufficiency,
        "evaluation_status": "provisional" if score is not None else "withheld",
        "requested_evidence_count": len(ids), "matched_evidence_count": len(matched),
        "article_count": len(groups), "source_count": len(sources), "sources": sources,
        "article_scores": groups, "matched_evidence": matched, "unmatched_evidence_ids": unmatched,
        "unique_documents": len(groups), "distinct_article_count": len({i["article_id"] for i in matched}),
        "source_type_counts": dict(Counter(i.get("source_type", "news") for i in matched)),
        "unknown_document_claims": unknown_documents, "independence_verified": False,
        "verification_status": "not_verified"
    }


def integrate_analysis(perspective_result, weight_result, save=True):
    if perspective_result["issue"] != weight_result["issue"]:
        raise ValueError("두 분석 결과의 이슈가 서로 다릅니다.")
    pm = perspective_result.get("analysis_mode", "legacy")
    wm = weight_result.get("analysis_mode", "legacy")
    if pm != wm or pm not in ("legacy", "multi_source"):
        raise ValueError("분석 모드 불일치")
    pk = perspective_result.get("source_analysis_key")
    wk = weight_result.get("source_analysis_key")
    if (pm == "multi_source" and (not pk or not wk)) or ((pk or wk) and pk != wk):
        raise ValueError("원본 분석 식별키 누락 또는 불일치")
    evidence_map = {}
    seen_ids = set()
    for item in weight_result.get("evaluated_claims", []):
        eid = item["evidence_id"]
        if eid in seen_ids:
            raise ValueError(f"중복 근거 ID: {eid}")
        seen_ids.add(eid)
        score = item.get("final_score")
        if score is None:
            continue
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 100:
            raise ValueError(f"잘못된 근거 점수: {eid}")
        evidence_map[eid] = item
    views = perspective_result.get("perspectives", [])
    if not views or len({v["stakeholder"] for v in views}) != len(views):
        raise ValueError("이해관계자 누락 또는 중복")
    integrated = [evaluate_perspective(v, evidence_map) for v in views]
    evaluated = sum(v["support_score"] is not None for v in integrated)
    stance_counts = dict.fromkeys(STANCE_NAMES.values(), 0)
    for v in integrated:
        stance_counts[STANCE_NAMES.get(v["stance"], "판단 불가")] += 1
    result = {
        "algorithm_version": VERSION, "issue": perspective_result["issue"],
        "category": perspective_result["category"], "integrated_at": datetime.now().astimezone().isoformat(),
        "weight_profile_category": weight_result.get("weight_profile_category", weight_result.get("category", "기타")),
        "applied_weights": weight_result["applied_weights"], "stakeholder_count": len(integrated),
        "evaluated_count": evaluated, "withheld_count": len(integrated) - evaluated,
        "stance_counts": stance_counts, "integrated_views": integrated,
        "overall_summary": perspective_result.get("overall_summary", ""),
        "key_conflicts": perspective_result.get("key_conflicts", []),
        "missing_information": perspective_result.get("missing_information", []),
        "analysis_mode": pm, "source_analysis_key": pk or "", "additional_api_tokens": 0,
        "independence_verified": False, "verification_status": "not_verified",
        "score_meaning": "원문별 평균 기반 근거 활용 적합도. 사실 확률이나 관점의 정당성 점수가 아님",
        "validation_warnings": (["기존 분석은 원본 식별키가 없어 개별 근거 일치 검사만 적용"] if not pk else []),
        "withheld_stakeholders": [v["stakeholder"] for v in integrated if v["support_score"] is None]
    }
    if save:
        from config import DATA_DIR
        path = Path(DATA_DIR) / ("multi_integrated_result.json" if pm == "multi_source" else "integrated_result.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
                tmp = Path(f.name)
                json.dump(result, f, ensure_ascii=False, indent=4, allow_nan=False)
            tmp.replace(path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    return result


def self_test():
    from copy import deepcopy
    def claim(eid, article, url, score, parent=""):
        return {"evidence_id": eid, "article_id": article, "url": url, "source": "SEC" if parent else "News", "source_type": "regulatory_filing" if parent else "news", "content": eid, "evidence": "quote", "claim_type": "fact_claim", "final_score": score, "document_key": parent or url}
    claims = [claim("A1-C1", 1, "https://example.org/1", 80, "filing1"), claim("A2-C1", 2, "https://example.org/2", 60, "filing1"), claim("A3-C1", 3, "https://example.org/3", 50)]
    originals = [dict(c, original_evidence=c["evidence"], type=c["claim_type"], parent_filing_id="filing1" if i < 2 else "") for i,c in enumerate(claims)]
    view = {"stakeholder": "test", "stance": "mixed", "view_type": "inferred", "evidence_ids": [c["evidence_id"] for c in claims], "evidence_details": originals}
    p = {"issue": "test", "category": "기타", "analysis_mode": "multi_source", "source_analysis_key": "abc", "perspectives": [view]}
    w = {"issue": "test", "category": "기타", "analysis_mode": "multi_source", "source_analysis_key": "abc", "evaluated_claims": claims, "applied_weights": {}}
    r = integrate_analysis(p,w,save=False)
    assert r["integrated_views"][0]["support_score"] == 60
    assert r["integrated_views"][0]["unique_documents"] == 2
    for field, value in [("source_analysis_key", "different"), ("analysis_mode", "legacy")]:
        bad = dict(w, **{field:value})
        try: integrate_analysis(p,bad,save=False)
        except ValueError: pass
        else: raise AssertionError(field)
    bad = deepcopy(w); bad["evaluated_claims"][0]["content"] = "wrong"
    assert integrate_analysis(p,bad,save=False)["withheld_count"] == 1
    badp = deepcopy(p); badp["perspectives"][0]["view_type"] = "insufficient"
    assert integrate_analysis(badp,w,save=False)["withheld_count"] == 1
    changed = deepcopy(w); changed["evaluated_claims"][2]["final_score"] = 90
    assert integrate_analysis(p,changed,save=False)["integrated_views"][0]["support_score"] == 80
    # Legacy schema has neither mode nor analysis key nor explicit document key.
    lp, lw = deepcopy(p), deepcopy(w)
    for obj in (lp,lw):
        obj.pop("analysis_mode"); obj.pop("source_analysis_key")
    for c in lw["evaluated_claims"]: c.pop("document_key")
    for c in lp["perspectives"][0]["evidence_details"]: c.pop("parent_filing_id"); c.pop("document_key")
    assert integrate_analysis(lp,lw,save=False)["evaluated_count"] == 1
    print("SELF TEST PASS - API calls: 0")


def main():
    from config import DATA_DIR
    print("1. 기존 뉴스 기반 통합 평가\n2. 다중 출처 기반 통합 평가")
    mode = input("분석 방식을 선택하세요 (1/2): ").strip()
    if mode not in ("1", "2"):
        raise ValueError("1 또는 2를 입력하세요.")
    prefix = "multi_" if mode == "2" else ""
    def load(name):
        return json.loads((Path(DATA_DIR) / (prefix + name)).read_text(encoding="utf-8-sig"))
    result = integrate_analysis(load("perspective_result.json"), load("weight_result.json"))
    print("\n===== PRISM AI 통합 분석 =====")
    for key in ("issue", "category", "analysis_mode", "stakeholder_count", "evaluated_count", "withheld_count"):
        print(key, ":", result[key])
    for view in result["integrated_views"]:
        print("\n---------------------------")
        print("이해관계자:", view["stakeholder"])
        print("입장:", STANCE_NAMES.get(view["stance"], "판단 불가"))
        print("입장 유형:", VIEW_TYPE_NAMES.get(view["view_type"], "정보 부족"))
        print("관점별 근거 평가 점수:", view["support_score"] if view["support_score"] is not None else "평가 보류")
        print("자료 충분성:", view["sufficiency"])
        print("연결된 근거:", view["matched_evidence_count"])
        print("서로 다른 원문:", view["unique_documents"])
        print("출처 수:", view["source_count"])
        print("출처 유형별 근거:", view["source_type_counts"])
        print("원문별 평가:", view["article_scores"])
        print("연결 불가 근거:", view["unmatched_evidence_ids"])
        print("검증 상태: 외부 검증 전")
    print("\n===== 종합 분석 =====\n", result["overall_summary"])
    print("입장 분포:", result["stance_counts"])
    print("저장 완료:", prefix + "integrated_result.json")
    print("추가 AI API 사용량: 0 토큰")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        try:
            main()
        except (ValueError, KeyError, TypeError, OSError) as e:
            print("통합 분석 실패:", str(e))
            sys.exit(1)
