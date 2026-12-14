import time
import requests
import pandas as pd

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import DATA_DIR
from issue_parser import government_terms, extract_keyword_groups


# =====================================
# 1. Federal Register API 설정
# =====================================

API_URL = (
    "https://www.federalregister.gov"
    "/api/v1/documents.json"
)

AGENCY = "industry-and-security-bureau"

REQUEST_INTERVAL = 2

US_TIME = ZoneInfo("America/New_York")

DOCUMENT_TYPES = {
    "Rule": "최종 규정",
    "Proposed Rule": "규정 제안",
    "Notice": "공식 공지",
    "Presidential Document": "대통령 문서"
}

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
    "document_number",
    "document_type",
    "effective_on",
    "action",
    "search_keyword",
    "analysis_issue"
]


# =====================================
# 2. 검색 키워드 설정
# =====================================

KEYWORD_MAP = {
    "중국": [
        "China"
    ],

    "수출": [
        "export controls",
        "export restrictions"
    ],

    "반도체": [
        "semiconductor",
        "advanced computing"
    ],

    "규제": [
        "export administration regulations"
    ],

    "인공지능": [
        "artificial intelligence"
    ],

    "공급망": [
        "supply chain"
    ]
}


def extract_government_keywords(issue):
    return government_terms(issue)

# =====================================
# 3. 정부 문서 검색
# =====================================

def search_government_documents(
    keyword,
    days=90,
    max_records=30,
    agency=AGENCY
):

    today = datetime.now(US_TIME).date()

    start_date = (
        today - timedelta(days=days)
    )

    params = [
        ("conditions[term]", keyword),


        (
            "conditions[publication_date][gte]",
            start_date.isoformat()
        ),

        (
            "conditions[publication_date][lte]",
            today.isoformat()
        ),

        ("order", "newest"),

        ("per_page", max_records)
    ]

    if agency:
        params.append(("conditions[agencies][]", agency))

    fields = [
        "title",
        "abstract",
        "document_number",
        "type",
        "publication_date",
        "effective_on",
        "action",
        "agencies",
        "html_url"
    ]

    for field in fields:

        params.append(
            ("fields[]", field)
        )

    print("\n검색 키워드:", keyword)

    response = requests.get(
        API_URL,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    documents = data.get(
        "results", []
    )

    print(
        "검색 결과 전체:",
        data.get("count", 0),
        "개"
    )

    print(
        "이번 요청 수집:",
        len(documents),
        "개"
    )

    return documents


# =====================================
# 4. 전체 정부 자료 수집
# =====================================

def collect_government_news(
    issue,
    days=90,
    max_records=30
):

    keywords = extract_government_keywords(
        issue
    )

    print("미국 정부 공식 자료 수집을 시작합니다.")

    print("분석 이슈:", issue)

    print("검색 키워드:", keywords)

    if not keywords:
        return pd.DataFrame(columns=COLUMNS)

    groups = extract_keyword_groups(issue)
    agency = AGENCY if set(groups) & {"수출", "규제"} and set(groups) & {"중국", "반도체", "인공지능"} else None
    results = []

    failed_keywords = []

    completed_requests = 0

    for keyword in keywords:

        try:

            documents = search_government_documents(
                keyword,
                days=days,
                max_records=max_records,
                agency=agency
            )

            completed_requests += 1

            for document in documents:

                title = str(
                    document.get("title") or ""
                ).strip()

                summary = str(
                    document.get("abstract") or ""
                ).strip()

                url = str(
                    document.get("html_url") or ""
                ).strip()

                document_number = document.get(
                    "document_number"
                )

                if (
                    not title
                    or not url.startswith("https://")
                    or not document_number
                ):

                    continue

                agencies = document.get(
                    "agencies", []
                ) or []

                agency_names = []

                for agency in agencies:

                    name = (
                        agency.get("name")
                        or agency.get("raw_name")
                    )

                    if name:

                        agency_names.append(name)

                source = ", ".join(
                    dict.fromkeys(agency_names)
                )

                if not source:

                    source = "미국 정부 (기관 확인 필요)"

                doc_type = document.get(
                    "type"
                ) or "Unknown"

                results.append({

                    "id": f"gov_{document_number}",

                    "ticker": "NVDA",

                    "source": source,

                    "headline": title,

                    "summary": summary,

                    "datetime": document.get(
                        "publication_date"
                    ) or "",

                    "url": url,

                    "provider": "Federal Register",

                    "source_country": "United States",

                    "language": "English",

                    "source_type": "government_official",

                    "datetime_type": "publication_date_only",

                    "content_level": (
                        "headline_abstract"
                        if summary
                        else "headline_only"
                    ),

                    "document_number": document_number,

                    "document_type": doc_type,

                    "effective_on": document.get(
                        "effective_on"
                    ) or "",

                    "action": document.get(
                        "action"
                    ) or "",

                    "search_keyword": keyword,

                    "analysis_issue": issue
                })

        except requests.exceptions.HTTPError as e:

            failed_keywords.append(keyword)

            status = (
                e.response.status_code
                if e.response is not None
                else None
            )

            print("정부 자료 수집 실패:", status)

            if status in (403, 429):

                print("서버 접근 제한으로 수집 중단")

                break

        except (
            requests.exceptions.RequestException,
            ValueError
        ) as e:

            failed_keywords.append(keyword)

            print("수집 실패:", type(e).__name__)

        # 서버 요청 간격 유지
        time.sleep(REQUEST_INTERVAL)

    if completed_requests == 0:

        raise ValueError(
            "성공한 정부 자료 검색 요청이 없습니다."
        )

    # =================================
    # 5. 데이터 정리 및 중복 제거
    # =================================

    df = pd.DataFrame(
        results,
        columns=COLUMNS
    )

    print("\n중복 제거 전:", len(df), "개")

    if not df.empty:

        # 같은 문서에 일치한 검색어 통합
        df["search_keyword"] = (
            df.groupby("document_number")[
                "search_keyword"
            ].transform(
                lambda values: ", ".join(
                    dict.fromkeys(values)
                )
            )
        )

        df = df.drop_duplicates(
            subset=["document_number"]
        )

        df = df.sort_values(
            "datetime",
            ascending=False
        ).reset_index(drop=True)

    print("중복 제거 후:", len(df), "개")

    print("실패한 검색어:", failed_keywords)

    return df


# =====================================
# 6. 실행 테스트
# =====================================

if __name__ == "__main__":

    try:

        issue = input(
            "분석할 이슈를 입력하세요: "
        ).strip()

        if not issue:

            raise ValueError(
                "분석할 이슈를 입력해주세요."
            )

        df = collect_government_news(
            issue,
            days=90,
            max_records=30
        )

        print("\n===== 정부 공식 자료 수집 결과 =====")

        print("전체 수집 자료:", len(df), "개")

        if not df.empty:

            print("\n[문서 유형별 개수]")

            print(
                df["document_type"].value_counts()
            )

            print("\n[출처별 자료 수]")

            print(
                df["source"].value_counts()
            )

            for _, article in df.head(5).iterrows():

                print("\n---------------------------")

                print("제목:", article["headline"])

                print("출처:", article["source"])

                print(
                    "문서 유형:",
                    DOCUMENT_TYPES.get(
                        article["document_type"],
                        article["document_type"]
                    )
                )

                print("게시 날짜:", article["datetime"])

                print(
                    "시행일:",
                    article["effective_on"]
                    or "별도 확인 필요"
                )

                print(
                    "요약:",
                    article["summary"][:400]
                )

                print(
                    "검색 키워드:",
                    article["search_keyword"]
                )

                print("원문 링크:", article["url"])

            file_path = (
                DATA_DIR / "government_news.csv"
            )

            df.to_csv(
                file_path,
                index=False,
                encoding="utf-8-sig"
            )

            print("\n정부 공식 자료 저장 완료!")

        else:

            print("검색 조건에 맞는 자료가 없습니다.")

        print("추가 AI API 사용량: 0 토큰")

    except (
        ValueError,
        KeyError,
        TypeError,
        OSError
    ) as e:

        print("자료 수집 실패:", str(e))
