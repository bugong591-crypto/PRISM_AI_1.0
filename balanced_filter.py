import re
import json
import math
import pandas as pd

from datetime import datetime
from zoneinfo import ZoneInfo

from config import DATA_DIR
from issue_parser import parse_issue, extract_keyword_groups, contains_keyword


# =====================================
# 1. 기본 설정
# =====================================

VERSION = "1.1"

KST = ZoneInfo("Asia/Seoul")

SOURCE_RATIOS = {
    "news": 0.40,
    "corporate_official": 0.20,
    "regulatory_filing": 0.20,
    "government_official": 0.20
}

SOURCE_NAMES = {
    "news": "일반 언론 보도",
    "corporate_official": "기업 공식 발표",
    "regulatory_filing": "기업 공식 공시",
    "government_official": "정부 공식 자료"
}

CONTENT_SCORES = {
    "headline_only": 20,
    "headline_summary": 70,
    "headline_abstract": 75,
    "filing_excerpt": 85,
    "filing_metadata_only": 10,
    "full_text": 100
}

KEYWORD_GROUPS = {
    "중국": [
        "중국",
        "china",
        "chinese",
        "hong kong"
    ],
    "반도체": [
        "반도체",
        "semiconductor",
        "chip",
        "chips",
        "gpu",
        "advanced computing"
    ],
    "수출": [
        "수출",
        "export",
        "exports",
        "export controls",
        "export restrictions",
        "export licensing"
    ],
    "규제": [
        "규제",
        "regulation",
        "regulations",
        "restrictions",
        "licensing requirements",
        "export controls"
    ],
    "실적": [
        "실적",
        "earnings",
        "revenue",
        "net income",
        "profit",
        "gross margin"
    ],
    "공급망": [
        "공급망",
        "supply chain",
        "manufacturing",
        "inventory",
        "suppliers"
    ],
    "인공지능": [
        "인공지능",
        "artificial intelligence",
        "ai",
        "ai accelerator"
    ],
    "경쟁": [
        "경쟁",
        "competition",
        "competitor",
        "market share"
    ]
}


# =====================================
# 2. 이슈별 검색어 추출
# =====================================

# =====================================
# 3. 키워드 일치 여부
# =====================================

# =====================================
# 4. 이슈 관련성 평가
# =====================================

def calculate_relevance(
    headline,
    summary,
    groups
):

    matched_groups = []

    matched_keywords = []

    headline_matches = 0

    for group, keywords in groups.items():

        group_matched = False

        headline_matched = False

        for keyword in keywords:

            in_headline = contains_keyword(
                headline, keyword
            )

            in_summary = contains_keyword(
                summary, keyword
            )

            if in_headline or in_summary:

                group_matched = True

                matched_keywords.append(keyword)

            if in_headline:

                headline_matched = True

        if group_matched:

            matched_groups.append(group)

        if headline_matched:

            headline_matches += 1

    coverage = (
        len(matched_groups)
        / len(groups)
    )

    headline_coverage = (
        headline_matches
        / len(groups)
    )

    relevance_score = min(
        100,
        coverage * 85
        + headline_coverage * 15
    )

    return {
        "score": round(relevance_score, 2),
        "matched_groups": matched_groups,
        "matched_keywords": list(
            dict.fromkeys(matched_keywords)
        )
    }


# =====================================
# 5. 데이터 충실도 평가
# =====================================

def calculate_content_score(row):

    content_level = row.get(
        "content_level", ""
    )

    summary = str(
        row.get("summary", "")
    ).strip()

    score = CONTENT_SCORES.get(
        content_level, 20
    )

    if not summary:

        score = min(score, 20)

    return score


# =====================================
# 6. 최신성 평가
# =====================================

def calculate_timeliness(
    date_value,
    datetime_type
):

    try:

        timestamp = pd.Timestamp(
            date_value
        )

        if pd.isna(timestamp):

            return 0

        if timestamp.tzinfo is None:

            timestamp = timestamp.tz_localize(
                KST
            )

        now = pd.Timestamp(
            datetime.now(KST)
        )

        age_days = (
            now - timestamp
        ).total_seconds() / 86400

        # 날짜만 존재하는 자료의
        # 시간 오차를 일부 허용
        if age_days < -1:

            return 0

        age_days = max(age_days, 0)

        if age_days <= 3:

            score = 100

        elif age_days <= 7:

            score = 90

        elif age_days <= 14:

            score = 80

        elif age_days <= 30:

            score = 65

        elif age_days <= 60:

            score = 45

        elif age_days <= 90:

            score = 30

        else:

            score = 10

        # 탐지 시간은 게시 시간과 다름
        if datetime_type == "gdelt_seen_time":

            score = min(score, 60)

        return score

    except (ValueError, TypeError):

        return 0


# =====================================
# 7. 출처 유형별 목표 배분
# =====================================

def calculate_quotas(max_articles):

    quotas = {}

    fractions = {}

    for source_type, ratio in SOURCE_RATIOS.items():

        target = max_articles * ratio

        quotas[source_type] = math.floor(target)

        fractions[source_type] = (
            target - quotas[source_type]
        )

    remaining = (
        max_articles - sum(quotas.values())
    )

    ordered = sorted(
        fractions,
        key=lambda key: fractions[key],
        reverse=True
    )

    for source_type in ordered[:remaining]:

        quotas[source_type] += 1

    return quotas


# =====================================
# 8. 동일 원문 식별
# =====================================

def get_document_key(row):

    parent_id = str(
        row.get("parent_filing_id", "")
    ).strip()

    if parent_id:

        return parent_id

    return str(
        row.get("url", "")
    ).split("#")[0].strip()


# =====================================
# 9. 전체 자료 평가
# =====================================

def evaluate_candidates(df, issue):

    groups = extract_keyword_groups(issue)

    print("\n[검색 키워드 그룹]")
    print(groups)

    candidates = []

    min_groups = min(2, len(groups))

    for _, row in df.iterrows():

        record = row.to_dict()

        source_type = record.get(
            "source_type", ""
        )

        if source_type not in SOURCE_RATIOS:

            continue

        # 이전 이슈에서 수집한 자료 혼입 방지
        if record.get(
            "collection_issue", ""
        ) not in ("", issue):

            continue

        if record.get(
            "analysis_issue", ""
        ) not in ("", issue):

            continue

        # 공시 목록만 있는 자료는 제외
        if record.get("content_level") == (
            "filing_metadata_only"
        ):

            continue

        relevance = calculate_relevance(
            str(record.get("headline", "")),
            str(record.get("summary", "")),
            groups
        )

        relevance_score = relevance["score"]

        # 관련성 최소 조건
        if relevance_score < 40:

            continue

        if len(
            relevance["matched_groups"]
        ) < min_groups:

            continue

        content_score = calculate_content_score(
            record
        )

        timeliness_score = calculate_timeliness(
            record.get("datetime", ""),
            record.get("datetime_type", "")
        )

        selection_score = round(
            relevance_score * 0.70
            + content_score * 0.20
            + timeliness_score * 0.10,
            2
        )

        document_key = get_document_key(
            record
        )

        if not document_key:

            continue

        record.update({

            "relevance_score": relevance_score,

            "content_score": content_score,

            "timeliness_score": timeliness_score,

            "selection_score": selection_score,

            "matched_groups": ", ".join(
                relevance["matched_groups"]
            ),

            "matched_keywords": ", ".join(
                relevance["matched_keywords"]
            ),

            "document_key": document_key
        })

        candidates.append(record)

    candidates.sort(
        key=lambda item: item["selection_score"],
        reverse=True
    )

    return candidates


# =====================================
# 10. 출처 다양성 고려 자료 선택
# =====================================

def select_balanced_news(
    df,
    issue,
    max_articles=10
):

    issue = issue.strip()

    if not issue:

        raise ValueError(
            "분석 이슈를 입력해주세요."
        )

    if not 1 <= max_articles <= 50:

        raise ValueError(
            "최대 자료 수는 1~50개입니다."
        )

    df = df.fillna("").copy()

    quotas = calculate_quotas(
        max_articles
    )

    candidates = evaluate_candidates(
        df,
        issue
    )

    selected = []

    used_documents = set()

    used_sources = {}


    # ---------------------------------
    # 개별 자료 선택 함수
    # ---------------------------------

    def source_key(item):

        return (
            item["source_type"],
            str(item.get("source", "")).lower().strip()
        )


    def add_article(item, reason):

        article = item.copy()

        article["selection_reason"] = reason

        selected.append(article)

        used_documents.add(
            article["document_key"]
        )

        source = source_key(article)

        used_sources[source] = (
            used_sources.get(source, 0) + 1
        )


    def choose_best(pool):

        available = [
            item for item in pool
            if item["document_key"]
            not in used_documents
        ]

        if not available:

            return None

        # 동일 출처 반복 시
        # 선별 우선순위에 감점 적용
        return max(
            available,
            key=lambda item: (
                item["selection_score"]
                - 5 * used_sources.get(
                    source_key(item), 0
                )
            )
        )


    # =================================
    # 11. 출처 유형별 우선 선별
    # =================================

    for source_type, quota in quotas.items():

        pool = [
            item for item in candidates
            if item["source_type"] == source_type
        ]

        for _ in range(quota):

            best = choose_best(pool)

            if best is None:

                break

            add_article(
                best,
                "출처 유형별 목표 배분"
            )


    # =================================
    # 12. 남은 자리 동적 재배분
    # =================================

    while len(selected) < max_articles:

        best = choose_best(candidates)

        if best is None:

            break

        add_article(
            best,
            "관련 자료 부족에 따른 동적 재배분"
        )


    # =================================
    # 13. 최종 자료 정렬
    # =================================

    selected.sort(
        key=lambda item: item["selection_score"],
        reverse=True
    )

    for rank, item in enumerate(
        selected, start=1
    ):

        item["selection_rank"] = rank

    extra_columns = [
        "relevance_score",
        "content_score",
        "timeliness_score",
        "selection_score",
        "matched_groups",
        "matched_keywords",
        "document_key",
        "selection_reason",
        "selection_rank"
    ]

    columns = list(dict.fromkeys(
        list(df.columns) + extra_columns
    ))

    result_df = pd.DataFrame(
        selected,
        columns=columns
    )


    # =================================
    # 14. 선별 결과 보고서
    # =================================

    actual_counts = {
        source_type: 0
        for source_type in SOURCE_RATIOS
    }

    candidate_counts = actual_counts.copy()

    for item in candidates:

        candidate_counts[
            item["source_type"]
        ] += 1

    for item in selected:

        actual_counts[
            item["source_type"]
        ] += 1

    report = {

        "algorithm_version": VERSION,

        "issue": issue,

        "created_at": datetime.now(
            KST
        ).isoformat(),

        "total_records": len(df),

        "eligible_candidates": len(candidates),

        "target_count": max_articles,

        "selected_count": len(result_df),

        "target_quotas": quotas,

        "candidate_counts": candidate_counts,

        "actual_counts": actual_counts,

        "unique_documents": len(used_documents),

        "unique_source_names": (
            int(result_df["source"].nunique())
            if not result_df.empty
            else 0
        ),

        "keyword_analysis": parse_issue(issue),
        "additional_api_tokens": 0
    }

    return result_df, report


# =====================================
# 15. 실행 테스트
# =====================================

if __name__ == "__main__":

    try:

        file_path = DATA_DIR / "combined_news.csv"

        if not file_path.exists():

            raise ValueError(
                "combined_news.csv 파일이 없습니다."
            )

        df = pd.read_csv(
            file_path,
            dtype=str,
            keep_default_na=False
        )

        issue = input(
            "분석할 이슈를 입력하세요: "
        ).strip()

        max_articles = int(
            input(
                "최대 AI 분석 자료 수: "
            )
        )

        result, report = select_balanced_news(
            df,
            issue,
            max_articles=max_articles
        )

        print("\n===== 출처 균형 필터링 결과 =====")

        print("전체 자료:", report["total_records"])

        print(
            "관련성 통과 자료:",
            report["eligible_candidates"]
        )

        print(
            "최종 선별 자료:",
            report["selected_count"]
        )

        print("\n[출처 유형별 선별 결과]")

        for source_type in SOURCE_RATIOS:

            print(
                SOURCE_NAMES[source_type],
                "| 관련 후보:",
                report["candidate_counts"][source_type],
                "| 목표:",
                report["target_quotas"][source_type],
                "| 실제:",
                report["actual_counts"][source_type]
            )

        for _, article in result.iterrows():

            print("\n---------------------------")

            print("순위:", article["selection_rank"])

            print("제목:", article["headline"])

            print("출처:", article["source"])

            print(
                "정보 유형:",
                SOURCE_NAMES.get(
                    article["source_type"],
                    article["source_type"]
                )
            )

            print(
                "관련성:",
                article["relevance_score"]
            )

            print(
                "데이터 충실도:",
                article["content_score"]
            )

            print(
                "최신성:",
                article["timeliness_score"]
            )

            print(
                "최종 선별 점수:",
                article["selection_score"]
            )

            print(
                "일치 키워드:",
                article["matched_keywords"]
            )

            print(
                "선별 이유:",
                article["selection_reason"]
            )

        result.to_csv(
            DATA_DIR / "balanced_news.csv",
            index=False,
            encoding="utf-8-sig"
        )

        with open(
            DATA_DIR / "balanced_report.json",
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                report,
                f,
                ensure_ascii=False,
                indent=4
            )

        print("\n균형 필터링 결과 저장 완료!")

        print("추가 AI API 사용량: 0 토큰")

    except (
        ValueError,
        KeyError,
        TypeError,
        OSError
    ) as e:

        print("필터링 실패:", str(e))
