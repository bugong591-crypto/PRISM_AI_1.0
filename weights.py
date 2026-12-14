import json
from datetime import datetime, timezone, timedelta
from collections import Counter
from urllib.parse import urldefrag
import math
import sys
from config import DATA_DIR


# =====================================
# 1. 알고리즘 버전 및 평가 항목
# =====================================

VERSION = "2.0"

METRICS = [
    "reliability",
    "expertise",
    "recency",
    "relevance",
    "evidence"
]

METRIC_NAMES = {
    "reliability": "신뢰성",
    "expertise": "전문성",
    "recency": "최신성",
    "relevance": "관련성",
    "evidence": "근거 충실도"
}


# =====================================
# 2. 이슈 유형별 가중치
# =====================================

WEIGHT_PROFILES = {
    "기업 실적": [30, 15, 10, 20, 25],
    "기술 및 신제품": [20, 30, 15, 15, 20],
    "정부 정책 및 규제": [35, 15, 15, 15, 20],
    "국제 정세": [25, 15, 25, 20, 15],
    "경쟁 기업": [20, 25, 15, 20, 20],
    "공급망": [25, 20, 15, 20, 20],
    "경영진 관련 이슈": [30, 10, 20, 20, 20],
    "거시경제": [25, 25, 20, 15, 15],
    "기타": [20, 20, 20, 20, 20]
}


def get_weights(category):

    profile = WEIGHT_PROFILES.get(
        category,
        WEIGHT_PROFILES["기타"]
    )

    return dict(zip(
        METRICS,
        [value / 100 for value in profile]
    ))


# =====================================
# 3. 신뢰성 평가
# =====================================

def _legacy_evaluate_reliability(article, claim):

    source = str(article.get("source", "")).strip()

    if not source:
        return 30, "정보 출처가 불명확함"

    if claim.get("type") == "unverified":
        return 30, "미확인 정보로 분류됨"

    # 현재는 출처의 실제 신뢰도를 검증하지 않으므로
    # 보수적인 임시 점수를 사용
    return 50, (
        f"출처: {source}. "
        "독립적인 출처 검증이 이루어지지 않음"
    )


# =====================================
# 4. 전문성 평가
# =====================================

def _legacy_evaluate_expertise(claim):

    speaker = str(claim.get("speaker", "")).strip()

    if speaker in ["", "불명", "알 수 없음"]:
        return 40, "발언 주체가 불명확함"

    # 발언자가 확인되더라도 실제 전문성은
    # 추가 검증이 필요함
    return 50, (
        f"발언 주체: {speaker}. "
        "전문성에 대한 추가 검증 필요"
    )


# =====================================
# 5. 최신성 평가
# =====================================

def _legacy_evaluate_recency(article, reference_time):

    try:

        published = datetime.fromisoformat(
            str(article["datetime"])
        )

        hours = (
            reference_time - published
        ).total_seconds() / 3600

        if hours < 0:
            return 30, "게시 시간 확인 필요"

        if hours <= 24:
            score = 100

        elif hours <= 72:
            score = 90

        elif hours <= 168:
            score = 80

        elif hours <= 336:
            score = 65

        elif hours <= 720:
            score = 50

        else:
            score = 30

        return score, (
            f"게시 후 {hours:.1f}시간 경과"
        )

    except (ValueError, TypeError, KeyError):

        return 30, "게시 날짜를 확인할 수 없음"


# =====================================
# 6. 관련성 평가
# =====================================

def evaluate_relevance(article):

    score = article.get("relevance_score")

    if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score):
        return 0, "AI 관련성 평가 데이터 없음"

    if not 0 <= score <= 100:
        return 0, "관련성 점수 범위 오류"

    return score, (
        "개별 기사 AI 문맥 분석 결과 사용"
    )


# =====================================
# 7. 근거 충실도 평가
# =====================================

def _legacy_evaluate_evidence(claim):

    evidence = str(
        claim.get("evidence", "")
    ).strip()

    if not evidence:
        return 0, "원문 근거 없음"

    if not claim.get("evidence_matched"):
        return 0, "제공된 기사와 원문 근거 불일치"

    if claim.get("type") == "unverified":
        return 40, (
            "원문은 일치하지만 미확인 정보임"
        )

    return 75, (
        "기사 제목 또는 요약문과 인용문 일치. "
        "기사 전문 및 외부 사실 검증은 미실시"
    )


# =====================================
# 8. 개별 정보 평가
# =====================================

def evaluate_claim(
    article,
    claim,
    category,
    reference_time
):

    weights = get_weights(category)

    evaluations = {
        "reliability": evaluate_reliability(
            article, claim
        ),
        "expertise": evaluate_expertise(claim, article),
        "recency": evaluate_recency(
            article, reference_time, claim
        ),
        "relevance": evaluate_relevance(article),
        "evidence": evaluate_evidence(claim, article)
    }

    scores = {}
    reasons = {}
    contributions = {}

    for metric in METRICS:

        score, reason = evaluations[metric]

        scores[metric] = score
        reasons[metric] = reason

        contributions[metric] = round(
            score * weights[metric], 2
        )

    # 가중평균 계산
    final_score = round(
        sum(contributions.values()), 2
    )

    # 원문 근거가 불일치하면 평가 보류
    if not claim.get("evidence_matched") or not str(claim.get("evidence", "")).strip():

        evaluation_status = "excluded"
        final_score = None

    else:

        evaluation_status = "provisional"

    return {
        "scores": scores,
        "weights": weights,
        "reasons": reasons,
        "contributions": contributions,
        "final_score": final_score,
        "evaluation_status": evaluation_status,
        "verification_status": "not_verified"
    }


# =====================================
# 9. 전체 정보 평가
# =====================================

def evaluate_analysis(
    analysis_result,
    category_override=None
):

    issue = analysis_result["issue"]

    category = (
        category_override
        or get_category(analysis_result)
    )

    reference_time = datetime.now(KST)

    evaluated_claims = []

    for article in analysis_result.get(
        "accepted_articles", []
    ):

        for number, claim in enumerate(
            article.get("claims", []), start=1
        ):

            evidence_id = (claim.get("evidence_id") or claim.get("claim_id")
                           or f"A{article['article_id']}-C{number}")

            evaluation = evaluate_claim(
                article,
                claim,
                category,
                reference_time
            )

            evaluated_claims.append({
                "evidence_id": evidence_id,
                "article_id": article["article_id"],
                "title": article["translated_title"],
                "source": article["source"],
                "url": article["url"],
                "claim_type": claim["type"],
                "content": claim["content"],
                "speaker": claim["speaker"],
                "evidence": claim["evidence"],
                "source_type": article.get("source_type", "news"),
                "provider": article.get("provider", ""),
                "content_level": article.get("content_level", "unknown"),
                "datetime": article.get("datetime", ""),
                "event_date": claim.get("event_date") or "",
                "document_key": document_key(article),
                **evaluation
            })

    ids = [item["evidence_id"] for item in evaluated_claims]
    if len(ids) != len(set(ids)):
        raise ValueError("중복 근거 ID")

    # 평가 가능한 정보만 집계
    valid_claims = [
        claim for claim in evaluated_claims
        if claim["final_score"] is not None
    ]

    valid_claims.sort(
        key=lambda x: x["final_score"],
        reverse=True
    )

    excluded_claims = [
        claim for claim in evaluated_claims
        if claim["final_score"] is None
    ]

    if valid_claims:

        average_score = round(
            sum(
                claim["final_score"]
                for claim in valid_claims
            ) / len(valid_claims),
            2
        )

    else:

        average_score = None

    result = {
        "algorithm_version": VERSION,
        "issue": issue,
        "category": category,
        "evaluated_at": reference_time.isoformat(),
        "applied_weights": get_weights(category),
        "total_claims": len(evaluated_claims),
        "evaluated_count": len(valid_claims),
        "excluded_count": len(excluded_claims),
        "average_score": average_score,
        "evaluated_claims": valid_claims,
        "excluded_claims": excluded_claims
    }

    multi = is_multi(analysis_result)
    result["analysis_mode"] = "multi_source" if multi else "legacy"
    result["source_analysis_key"] = analysis_result.get("analysis_key", "")
    result["additional_api_tokens"] = 0
    result["independence"] = independence_summary(valid_claims)
    result["score_meaning"] = "규칙 기반 근거 활용 적합도; 사실 확률 아님"
    file_path = DATA_DIR / ("multi_weight_result.json" if multi else "weight_result.json")

    temp_path = file_path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:

        json.dump(
            result,
            f,
            ensure_ascii=False,
            indent=4
        )

    temp_path.replace(file_path)
    return result


# =====================================
# 10. 동적 가중치 실행 테스트
# =====================================

# =====================================
# 11. 사용자 가중치 정규화
# =====================================

def normalize_weights(custom_weights):

    values = {}

    for metric in METRICS:

        value = float(
            custom_weights.get(metric, 0)
        )

        if not 0 <= value <= 100:
            raise ValueError("가중치 범위 오류")

        values[metric] = value

    total = sum(values.values())

    if total <= 0:
        raise ValueError(
            "최소 하나 이상의 가중치가 필요합니다."
        )

    return {
        metric: value / total
        for metric, value in values.items()
    }


# =====================================
# 12. 기존 평가 결과 가중치 재계산
# =====================================

def recalculate_weights(
    weight_result,
    custom_weights
):

    from copy import deepcopy

    result = deepcopy(weight_result)

    weights = normalize_weights(
        custom_weights
    )

    evaluated_claims = result.get(
        "evaluated_claims", []
    )

    for item in evaluated_claims:

        # 최초 평가 점수 보존
        item["original_score"] = item.get(
            "original_score",
            item["final_score"]
        )

        contributions = {}

        for metric in METRICS:

            contributions[metric] = round(
                item["scores"][metric]
                * weights[metric],
                4
            )

        item["weights"] = weights

        item["contributions"] = contributions

        item["final_score"] = round(
            sum(contributions.values()),
            2
        )

        item["score_change"] = round(
            item["final_score"]
            - item["original_score"],
            2
        )

    # 변경된 점수 기준 재정렬
    evaluated_claims.sort(
        key=lambda x: x["final_score"],
        reverse=True
    )

    if evaluated_claims:

        result["average_score"] = round(
            sum(
                item["final_score"]
                for item in evaluated_claims
            ) / len(evaluated_claims),
            2
        )

    else:

        result["average_score"] = None

    result["algorithm_version"] = VERSION

    result["applied_weights"] = weights

    result["recalculated_at"] = (
        datetime.now().isoformat()
    )

    result["evaluated_claims"] = (
        evaluated_claims
    )

    return result

# =====================================
# 13. 다중 출처 평가 규칙
# =====================================
KST = timezone(timedelta(hours=9))
SOURCE_BASE = {"government_official": 80, "regulatory_filing": 75,
               "corporate_official": 65, "news": 50}
TYPE_CAP = {"opinion": 55, "forecast": 50, "inference": 45, "unverified": 30}
CONTENT_BASE = {"headline_only": 35, "headline_summary": 75,
                "headline_abstract": 75, "filing_excerpt": 85,
                "filing_metadata_only": 20, "full_text": 90}


def is_multi(result):
    return ("analysis_key" in result or "source_type_counts" in result
            or result.get("analysis_mode") == "multi_source")


def get_category(result):
    if result.get("category"):
        return result["category"]
    issue = str(result.get("issue", ""))
    for category, words in [("정부 정책 및 규제", ["규제", "수출", "정책", "관세", "제재"]),
                            ("기업 실적", ["실적", "매출", "이익", "어닝"]),
                            ("공급망", ["공급망"])]:
        if any(word in issue for word in words):
            return category
    return "기타"


def document_key(article):
    parent = str(article.get("parent_filing_id") or "").strip()
    url = urldefrag(str(article.get("url") or "").strip())[0]
    return parent or url or ""


def independence_summary(claims):
    keys = [item.get("document_key") for item in claims if item.get("document_key")]
    counts = Counter(keys)
    sources = Counter(item.get("source_type", "news") for item in claims)
    return {"unique_documents": len(counts), "document_counts": dict(counts),
            "repeated_document_claims": sum(n - 1 for n in counts.values()),
            "unknown_document_claims": len(claims) - len(keys),
            "source_type_counts": dict(sources),
            "independence_verified": False,
            "note": "동일 원문 식별용 지표. 재인용 및 출처 독립성은 미검증"}


def evaluate_reliability(article, claim):
    if not article.get("source_type"):
        return _legacy_evaluate_reliability(article, claim)
    source = str(article.get("source") or "").strip()
    kind = article.get("source_type")
    claim_type = claim.get("type", "unverified")
    score = SOURCE_BASE.get(kind, 30) if source else 30
    # 공식 자료라도 자신의 규정/공시 내용에 한정된 잠정 평가
    if kind in ("government_official", "regulatory_filing", "corporate_official"):
        if not str(claim.get("speaker") or "").strip() or claim.get("speaker") in ("불명", "알 수 없음"):
            score = min(score, 55)
    if claim_type != "fact_claim":
        score = min(score, TYPE_CAP.get(claim_type, 30))
    return score, f"출처 유형: {kind}; 주장 유형: {claim_type}. 출처의 실제 정확도 및 주장 적합성은 외부 검증 전"


def evaluate_expertise(claim, article=None):
    score, reason = _legacy_evaluate_expertise(claim)
    # 직함/전문분야가 검증되지 않았으므로 출처 유형만으로 가산하지 않음
    return score, reason


def parse_date(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.replace(tzinfo=KST) if dt.tzinfo is None else dt.astimezone(KST)


def evaluate_recency(article, reference_time, claim=None):
    try:
        reference = parse_date(reference_time)
        published = parse_date(article["datetime"])
        if published > reference:
            return 30, "게시 시간 확인 필요"
        event = (claim or {}).get("event_date") or article.get("event_date")
        if event:
            event_time = parse_date(event)
            if event_time > reference:
                return 30, "사건 발생일 확인 필요 또는 미래 예정 사건"
            target = min(published, event_time)
            note = "게시일과 제공된 사건 발생일 중 오래된 날짜 기준"
        else:
            target = published
            note = "게시일 기준; 사건 발생일 미확인"
        hours = (reference - target).total_seconds() / 3600
        score = next((v for h, v in [(24,100),(72,90),(168,80),(336,65),(720,50)] if hours <= h),30)
        if article.get("datetime_type") == "gdelt_seen_time":
            score = min(score, 60)
            note += "; 탐지 시각"
        return score, f"{note}: {hours:.1f}시간 경과"
    except (ValueError, TypeError, KeyError, OverflowError):
        return 30, "날짜 확인 불가"


def evaluate_evidence(claim, article=None):
    score, reason = _legacy_evaluate_evidence(claim)
    if not score or not article or not article.get("source_type"):
        return score, reason
    level = article.get("content_level", "unknown")
    score = CONTENT_BASE.get(level, 40)
    if article.get("body_truncated"):
        score = min(score, 75)
    if claim.get("type") == "unverified":
        score = min(score, 40)
    return score, f"수집 범위: {level}; 입력 원문 일치 확인. 주장 해석 및 외부 사실은 미검증"


def self_test():
    ref = datetime(2026, 12, 14, tzinfo=KST)
    article = {"article_id": 1, "source": "test", "source_type": "government_official",
               "datetime": "2026-12-13T12:00:00+09:00", "relevance_score": 90,
               "content_level": "headline_abstract", "url": "https://example.org/a#x"}
    claim = {"type": "fact_claim", "speaker": "test", "evidence": "test", "evidence_matched": True}
    item = evaluate_claim(article, claim, "정부 정책 및 규제", ref)
    assert item["scores"]["reliability"] == 80
    assert item["scores"]["recency"] == 100
    assert item["final_score"] is not None
    assert evaluate_claim(article, dict(claim, evidence_matched=False), "기타", ref)["final_score"] is None
    assert evaluate_claim(article, dict(claim, evidence=""), "기타", ref)["final_score"] is None
    assert evaluate_recency(article, ref, dict(claim, event_date="2022-08-01"))[0] == 30
    assert evaluate_reliability(article, dict(claim, type="forecast"))[0] <= 50
    assert document_key(article) == "https://example.org/a"
    assert independence_summary([{"document_key":"x"},{"document_key":"x"}])["unique_documents"] == 1
    r = recalculate_weights({"evaluated_claims":[item]}, {"reliability":100})
    assert r["evaluated_claims"][0]["final_score"] == 80
    assert math.isclose(sum(normalize_weights(dict(zip(METRICS,[35,15,15,15,20]))).values()),1)
    print("SELF TEST PASS - API calls: 0")


def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    print("1. 기존 뉴스 기반 평가\n2. 다중 출처 기반 평가")
    mode = input("분석 방식을 선택하세요 (1/2): ").strip()
    if mode not in ("1", "2"):
        raise ValueError("1 또는 2를 입력하세요.")
    path = DATA_DIR / ("multi_analysis_result.json" if mode == "2" else "analysis_result.json")
    result = evaluate_analysis(json.loads(path.read_text(encoding="utf-8")))
    print("\n===== 동적 가중치 분석 결과 =====")
    for k in ("issue", "category", "analysis_mode", "total_claims", "evaluated_count", "excluded_count", "average_score"):
        print(k, ":", result[k])
    for item in result["evaluated_claims"]:
        print("\n", item["evidence_id"], item["source"], item["source_type"])
        for k in METRICS:
            print(METRIC_NAMES[k], item["scores"][k], "점", item["reasons"][k])
        print("최종 평가 점수:", item["final_score"])
    print("원문 분포:", result["independence"])
    print("저장 완료! 추가 AI API 사용량: 0 토큰")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as e:
        print("평가 실패:", str(e))
        sys.exit(1)
