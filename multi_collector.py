import json
import sys
import subprocess
import pandas as pd

from datetime import datetime
from urllib.parse import urlsplit, urlunsplit

from config import DATA_DIR, BASE_DIR
from issue_parser import parse_issue

from nvidia_collector import collect_nvidia_news
from sec_collector import collect_sec_filings
from sec_parser import parse_sec_filings
from government_collector import collect_government_news


# =====================================
# 1. 기본 설정
# =====================================

VERSION = "1.1"

COLUMNS = [
    "id",
    "ticker",
    "source",
    "headline",
    "summary",
    "datetime",
    "url",
    "provider",
    "source_country",
    "language",
    "source_type",
    "datetime_type",
    "content_level",
    "parent_filing_id",
    "analysis_issue"
]

SOURCE_NAMES = {
    "news": "일반 언론 보도",
    "corporate_official": "기업 공식 발표",
    "regulatory_filing": "기업 공식 공시",
    "government_official": "정부 공식 자료"
}


# =====================================
# 2. Finnhub 뉴스 수집
# =====================================

def collect_finnhub_data():

    file_path = DATA_DIR / "nvda_news.csv"

    previous_time = (
        file_path.stat().st_mtime_ns
        if file_path.exists()
        else None
    )

    # 기존 collector.py 실행
    subprocess.run(
        [sys.executable, str(BASE_DIR / "collector.py")],
        cwd=str(BASE_DIR),
        check=True,
        timeout=120
    )

    if not file_path.exists():

        raise ValueError(
            "Finnhub 뉴스 파일이 생성되지 않았습니다."
        )

    if (
        previous_time is not None
        and file_path.stat().st_mtime_ns == previous_time
    ):

        raise ValueError(
            "Finnhub 뉴스 파일이 갱신되지 않았습니다."
        )

    df = pd.read_csv(
        file_path,
        dtype=str,
        keep_default_na=False
    )

    df["provider"] = "Finnhub"

    df["source_country"] = "Unknown"

    df["language"] = "Unknown"

    df["source_type"] = "news"

    df["datetime_type"] = "published_time"

    df["content_level"] = df["summary"].apply(
        lambda text: (
            "headline_summary"
            if str(text).strip()
            else "headline_only"
        )
    )

    return df


# =====================================
# 3. SEC 공시 수집 및 본문 분석
# =====================================

def collect_sec_data(issue):

    filings = collect_sec_filings(
        days=90
    )

    # 새 공시 목록 저장
    filings.to_csv(
        DATA_DIR / "sec_filings.csv",
        index=False,
        encoding="utf-8-sig"
    )

    if filings.empty:

        return pd.DataFrame(columns=COLUMNS)

    # 공시 관련 문단 추출
    df = parse_sec_filings(
        issue,
        max_filings=5,
        max_paragraphs=5
    )

    df.to_csv(
        DATA_DIR / "sec_parsed.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return df


# =====================================
# 4. URL 정규화
# =====================================

def normalize_url(url):

    url = str(url).strip()

    try:

        parsed = urlsplit(url)

        if parsed.scheme not in ("http", "https"):
            return ""

        if not parsed.hostname:
            return ""

        normalized = urlunsplit((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path,
            parsed.query,
            ""
        ))

        return normalized

    except ValueError:

        return ""


# =====================================
# 5. 데이터 형식 통일
# =====================================

def normalize_dataframe(df, issue):

    df = df.copy()

    for column in COLUMNS:

        if column not in df.columns:

            df[column] = ""

    df = df.fillna("")

    # 모든 필수 항목 문자열 변환
    for column in COLUMNS:

        df[column] = df[column].astype(str)

    df["headline"] = df["headline"].str.strip()

    df["summary"] = df["summary"].str.strip()

    df["url"] = df["url"].str.strip()

    df["id"] = df["id"].str.strip()

    df["url_key"] = df["url"].apply(
        normalize_url
    )

    # 유효하지 않은 자료 제거
    df = df[
        (df["headline"] != "")
        & (df["url_key"] != "")
        & (df["id"] != "")
    ].copy()

    # 기존 분석 이슈 보존
    # 서로 다른 이슈의 자료가 혼입되지 않도록 처리
    df = df[
        (df["analysis_issue"] == "")
        | (df["analysis_issue"] == issue)
    ].copy()

    # 일반 자료는 아직 이슈 관련성을
    # 검증하지 않았으므로 analysis_issue를
    # 임의로 변경하지 않음
    df["collection_issue"] = issue

    return df


# =====================================
# 6. 중복 자료 제거
# =====================================

def remove_duplicates(df):

    df = df.copy()

    before = len(df)

    # 동일 공시의 여러 문단은 각각 유지
    def make_duplicate_key(row):

        if row["content_level"] == "filing_excerpt":

            return "filing:" + row["id"]

        return "url:" + row["url_key"]

    df["duplicate_key"] = df.apply(
        make_duplicate_key,
        axis=1
    )

    # 동일 URL 중복 시 본문이 풍부한 자료 우선
    content_priority = {
        "filing_excerpt": 4,
        "headline_abstract": 3,
        "headline_summary": 3,
        "headline_only": 1,
        "filing_metadata_only": 0
    }

    df["content_priority"] = (
        df["content_level"]
        .map(content_priority)
        .fillna(0)
    )

    df["summary_length"] = (
        df["summary"].str.len()
    )

    df = df.sort_values(
        ["content_priority", "summary_length"],
        ascending=False
    )

    df = df.drop_duplicates(
        subset=["duplicate_key"],
        keep="first"
    )

    # 수집 서비스별 고유 ID 중복 제거
    df = df.drop_duplicates(
        subset=["provider", "id"],
        keep="first"
    )

    df = df.drop(
        columns=[
            "duplicate_key",
            "content_priority",
            "summary_length",
            "url_key"
        ]
    )

    print("\n중복 제거 전:", before, "개")

    print("중복 제거 후:", len(df), "개")

    print("제거된 중복:", before - len(df), "개")

    return df


# =====================================
# 7. 다중 출처 통합 수집 엔진
# =====================================

def collect_all_sources(issue):

    if not issue.strip():

        raise ValueError(
            "분석 이슈를 입력해주세요."
        )

    issue = issue.strip()

    print("\n===== PRISM AI 통합 수집 시작 =====")

    print("분석 이슈:", issue)

    collected_frames = []

    collection_status = []

    collectors = [
        (
            "Finnhub",
            collect_finnhub_data
        ),
        (
            "NVIDIA RSS",
            lambda: collect_nvidia_news(days=30)
        ),
        (
            "SEC EDGAR",
            lambda: collect_sec_data(issue)
        ),
        (
            "Federal Register",
            lambda: collect_government_news(
                issue,
                days=90,
                max_records=30
            )
        )
    ]

    # 각 수집 경로 독립적으로 실행
    for provider, collector in collectors:

        print("\n================================")

        print("수집 경로:", provider)

        try:

            df = collector()

            if not isinstance(df, pd.DataFrame):

                raise TypeError(
                    "수집 결과 형식이 올바르지 않습니다."
                )

            if df.empty:

                print("수집 자료 없음")

                collection_status.append({
                    "provider": provider,
                    "status": "empty",
                    "count": 0
                })

                continue

            df = normalize_dataframe(
                df,
                issue
            )

            if df.empty:

                collection_status.append({
                    "provider": provider,
                    "status": "empty",
                    "count": 0
                })

                continue

            collected_frames.append(df)

            collection_status.append({
                "provider": provider,
                "status": "success",
                "count": len(df)
            })

            print("수집 완료:", len(df), "개")

        except Exception as e:

            # 한 수집 경로가 실패하더라도
            # 전체 프로그램은 중단하지 않음
            print("수집 실패:", type(e).__name__)

            print("오류 내용:", str(e))

            collection_status.append({
                "provider": provider,
                "status": "failed",
                "count": 0,
                "error_type": type(e).__name__
            })


    # =================================
    # 8. 모든 자료 통합
    # =================================

    if collected_frames:

        combined = pd.concat(
            collected_frames,
            ignore_index=True,
            sort=False
        )

        combined = combined.astype(object).fillna("")

        combined = remove_duplicates(
            combined
        )

        combined = combined.sort_values(
            "datetime",
            ascending=False
        ).reset_index(drop=True)

    else:

        combined = pd.DataFrame(
            columns=COLUMNS
        )


    # =================================
    # 9. 수집 결과 통계
    # =================================

    provider_counts = {
        str(key): int(value)
        for key, value in
        combined["provider"].value_counts().items()
    }

    source_type_counts = {
        str(key): int(value)
        for key, value in
        combined["source_type"].value_counts().items()
    }

    unique_documents = combined.apply(
        lambda row: (
            row["parent_filing_id"]
            if row["parent_filing_id"]
            else row["url"]
        ),
        axis=1
    ).nunique() if not combined.empty else 0

    report = {
        "algorithm_version": VERSION,
        "issue": issue,
        "collected_at": datetime.now().isoformat(),
        "total_records": len(combined),
        "unique_documents": int(unique_documents),
        "unique_source_names": int(
            combined["source"].nunique()
        ),
        "provider_counts": provider_counts,
        "source_type_counts": source_type_counts,
        "collection_status": collection_status,
        "keyword_analysis": parse_issue(issue),
        "additional_api_tokens": 0
    }


    # =================================
    # 10. 통합 데이터 저장
    # =================================

    combined.to_csv(
        DATA_DIR / "combined_news.csv",
        index=False,
        encoding="utf-8-sig"
    )

    with open(
        DATA_DIR / "collection_report.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            ensure_ascii=False,
            indent=4
        )

    return combined, report


# =====================================
# 11. 실행 테스트
# =====================================

if __name__ == "__main__":

    try:

        issue = input(
            "분석할 이슈를 입력하세요: "
        ).strip()

        df, report = collect_all_sources(
            issue
        )

        print("\n===== 통합 수집 결과 =====")

        print(
            "전체 자료:",
            report["total_records"],
            "개"
        )

        print(
            "서로 다른 원문:",
            report["unique_documents"],
            "개"
        )

        print(
            "출처 이름:",
            report["unique_source_names"],
            "개"
        )

        print("\n[수집 경로별 자료 수]")

        for provider, count in report[
            "provider_counts"
        ].items():

            print(provider, ":", count, "개")

        print("\n[정보 유형별 자료 수]")

        for source_type, count in report[
            "source_type_counts"
        ].items():

            print(
                SOURCE_NAMES.get(
                    source_type,
                    source_type
                ),
                ":",
                count,
                "개"
            )

        print("\n[수집 경로별 실행 상태]")

        for item in report["collection_status"]:

            print(
                item["provider"],
                ":",
                item["status"],
                "/",
                item["count"],
                "개"
            )

        if df.empty:

            print("\n수집된 자료가 없습니다.")

        else:

            print("\n통합 데이터 저장 완료!")

        print("수집 보고서 저장 완료!")

        print("추가 AI API 사용량: 0 토큰")

    except Exception as e:

        print("통합 수집 실패:", type(e).__name__)

        print("오류 내용:", str(e))
