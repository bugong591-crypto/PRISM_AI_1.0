import os
import requests
import pandas as pd

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from config import DATA_DIR


# =====================================
# 1. SEC API 설정
# =====================================

load_dotenv()

SEC_EMAIL = os.getenv("SEC_EMAIL", "").strip()

CIK = "0001045810"

SEC_URL = (
    f"https://data.sec.gov/submissions/CIK{CIK}.json"
)

KST = ZoneInfo("Asia/Seoul")
EST = ZoneInfo("America/New_York")

FORM_NAMES = {
    "10-K": "연간 사업보고서",
    "10-Q": "분기 사업보고서",
    "8-K": "주요 경영 사항",
    "10-K/A": "연간 사업보고서 수정본",
    "10-Q/A": "분기 사업보고서 수정본",
    "8-K/A": "주요 경영 사항 수정본"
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
    "form_type",
    "accession_number",
    "report_date",
    "filing_date",
    "filing_items"
]


# =====================================
# 2. SEC 공식 공시 수집
# =====================================

def collect_sec_filings(days=90):

    if (
        not SEC_EMAIL
        or SEC_EMAIL == "your_email@example.com"
    ):

        raise ValueError(
            ".env 파일에 실제 SEC_EMAIL을 설정하세요."
        )

    headers = {
        "User-Agent": f"PRISM AI Research {SEC_EMAIL}",
        "Accept": "application/json"
    }

    print("SEC EDGAR 공시 수집을 시작합니다.")

    response = requests.get(
        SEC_URL,
        headers=headers,
        timeout=30
    )

    if response.status_code in [403, 429]:

        print("SEC 서버 접근 제한 발생")
        print("상태 코드:", response.status_code)
        print("재시도 안내:", response.headers.get("Retry-After"))

    response.raise_for_status()

    data = response.json()

    company_name = data.get("name", "NVIDIA")

    recent = data["filings"]["recent"]

    now = datetime.now(KST)

    cutoff = (
        now.astimezone(EST).date()
        - timedelta(days=days)
    )

    results = []

    print("기업명:", company_name)

    print(
        "전체 최근 공시:",
        len(recent["form"]),
        "개"
    )


    # =================================
    # 3. 필요한 공시 유형 선별
    # =================================

    for i, form in enumerate(recent["form"]):

        if form not in FORM_NAMES:

            continue

        filing_date = recent["filingDate"][i]

        filed_day = datetime.strptime(
            filing_date,
            "%Y-%m-%d"
        ).date()

        if filed_day < cutoff:

            continue

        accession = recent["accessionNumber"][i]

        document = recent["primaryDocument"][i]

        report_date = recent["reportDate"][i]

        filing_items = recent["items"][i]

        description = recent[
            "primaryDocDescription"
        ][i]

        accepted_at = recent[
            "acceptanceDateTime"
        ][i]


        # =================================
        # 4. 공시 시간 변환
        # =================================

        published = pd.to_datetime(
            accepted_at,
            errors="coerce"
        )

        if pd.isna(published):

            date_value = filing_date

            datetime_type = "filing_date_only"

        else:

            if published.tzinfo is None:

                published = published.tz_localize(
                    EST
                )

            date_value = published.tz_convert(
                KST
            ).strftime("%Y-%m-%d %H:%M:%S")

            datetime_type = "sec_acceptance_time"


        # =================================
        # 5. 공시 원문 URL 생성
        # =================================

        accession_clean = accession.replace(
            "-", ""
        )

        url = (
            "https://www.sec.gov/Archives/edgar/data/"
            f"{int(CIK)}/"
            f"{accession_clean}/"
            f"{document}"
        )

        headline = (
            f"{company_name} - Form {form}"
        )

        if description:

            headline += f" - {description}"


        # =================================
        # 6. 데이터 형식 통일
        # =================================

        results.append({

            "id": f"sec_{accession}",

            "ticker": "NVDA",

            "source": "NVIDIA Corporation",

            "headline": headline,

            "summary": "",

            "datetime": date_value,

            "url": url,

            "provider": "SEC EDGAR",

            "source_country": "United States",

            "language": "English",

            "source_type": "regulatory_filing",

            "datetime_type": datetime_type,

            "content_level": "filing_metadata_only",

            "form_type": form,

            "accession_number": accession,

            "report_date": report_date,

            "filing_date": filing_date,

            "filing_items": filing_items
        })


    # =================================
    # 7. 데이터 정리
    # =================================

    df = pd.DataFrame(
        results,
        columns=COLUMNS
    )

    if df.empty:

        return df

    df = df.drop_duplicates(
        subset=["accession_number"]
    )

    df = df.sort_values(
        "datetime",
        ascending=False
    ).reset_index(drop=True)

    return df


# =====================================
# 8. SEC 공시 수집 테스트
# =====================================

if __name__ == "__main__":

    try:

        df = collect_sec_filings(
            days=90
        )

        print("\n===== SEC 공시 수집 결과 =====")

        print("수집 공시:", len(df), "개")

        if df.empty:

            print("해당 기간에 수집된 공시가 없습니다.")

        else:

            print("\n[공시 유형별 개수]")

            print(df["form_type"].value_counts())

            for _, article in df.head(10).iterrows():

                print("\n--------------------")

                print("제목:", article["headline"])

                print(
                    "공시 유형:",
                    FORM_NAMES[article["form_type"]]
                )

                print("제출 날짜:", article["filing_date"])

                print("보고 기준일:", article["report_date"])

                print("공시 항목:", article["filing_items"])

                print("원문 링크:", article["url"])

                print("수집 범위:", article["content_level"])


            file_path = DATA_DIR / "sec_filings.csv"

            df.to_csv(
                file_path,
                index=False,
                encoding="utf-8-sig"
            )

            print("\nSEC 공식 공시 저장 완료!")

            print("추가 AI API 사용량: 0 토큰")

    except requests.exceptions.RequestException as e:

        print("SEC 서버 연결 실패:", type(e).__name__)

        print("오류 내용:", str(e))

    except (ValueError, KeyError, TypeError, OSError) as e:

        print("데이터 처리 실패:", str(e))
