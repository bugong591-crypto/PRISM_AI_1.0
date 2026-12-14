# 개발 상태: 일시 보류
# 보류 사유: GDELT API HTTP 429 요청 제한
# 보류 일자: 2026-12-14
# 추후 서버 연결 재검증 예정

import hashlib
import requests
import pandas as pd

from urllib.parse import urlparse
from config import DATA_DIR


GDELT_URL = (
    "https://api.gdeltproject.org/api/v2/doc/doc"
)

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
    "content_level"
]


# =====================================
# 1. 글로벌 뉴스 수집 함수
# =====================================

def collect_gdelt_news(
    days=7,
    max_records=100,
    query="(Nvidia OR NVDA)"
):

    params = {
        "query": query,
        "mode": "ArtList",
        "format": "json",
        "maxrecords": max_records,
        "timespan": f"{days}d",
        "sort": "DateDesc"
    }

    print("GDELT 글로벌 뉴스 수집을 시작합니다.")

    response = requests.get(
        GDELT_URL,
        params=params,
        timeout=60
    )

    if response.status_code == 429:
        print("GDELT 서버 요청 제한 발생")
        print("재시도 제한:", response.headers.get("Retry-After"))
        print("서버 응답:", response.text[:500])

    response.raise_for_status()

    try:
        data = response.json()

    except ValueError:
        raise ValueError(
            "GDELT가 정상적인 JSON 응답을 "
            "반환하지 않았습니다."
        )

    articles = data.get("articles", [])

    results = []


    # =================================
    # 2. 데이터 형식 통일
    # =================================

    for article in articles:

        url = str(
            article.get("url", "")
        ).strip()

        headline = str(
            article.get("title", "")
        ).strip()

        if not url.startswith(
            ("https://", "http://")
        ):
            continue

        if not headline:
            continue

        # URL 기반 고유 ID 생성
        article_id = "gdelt_" + hashlib.sha256(
            url.encode("utf-8")
        ).hexdigest()[:20]

        # 실제 기사 도메인
        domain = article.get("domain")

        if not domain:
            domain = urlparse(url).netloc

        # GDELT 탐지 시간을 한국 시간으로 변환
        seen_date = pd.to_datetime(
            article.get("seendate", ""),
            format="%Y%m%dT%H%M%SZ",
            errors="coerce",
            utc=True
        )

        if pd.isna(seen_date):
            continue

        korean_time = (
            seen_date
            .tz_convert("Asia/Seoul")
            .strftime("%Y-%m-%d %H:%M:%S")
        )

        results.append({
            "id": article_id,
            "ticker": "NVDA",
            "source": domain,
            "headline": headline,
            "summary": "",
            "datetime": korean_time,
            "url": url,
            "provider": "GDELT",
            "source_country": article.get(
                "sourcecountry", "불명"
            ),
            "language": article.get(
                "language", "불명"
            ),
            "source_type": "news",
            "datetime_type": "gdelt_seen_time",
            "content_level": "headline_only"
        })


    # =================================
    # 3. 데이터프레임 생성 및 중복 제거
    # =================================

    df = pd.DataFrame(
        results,
        columns=COLUMNS
    )

    if df.empty:
        print("수집된 뉴스가 없습니다.")
        return df

    df = df.drop_duplicates(
        subset=["url"]
    )

    df = df.sort_values(
        "datetime",
        ascending=False
    ).reset_index(drop=True)

    return df


# =====================================
# 4. GDELT 수집 테스트
# =====================================

if __name__ == "__main__":

    try:

        df = collect_gdelt_news(
            days=7,
            max_records=100
        )

        print("\n===== 글로벌 뉴스 수집 결과 =====")

        print("전체 뉴스:", len(df), "개")

        if not df.empty:

            print(
                "출처 도메인:",
                df["source"].nunique(),
                "개"
            )

            print(
                "출처 국가:",
                df["source_country"].nunique(),
                "개"
            )

            print("\n[출처별 기사 수]")
            print(
                df["source"].value_counts()
            )

            print("\n[국가별 기사 수]")
            print(
                df["source_country"].value_counts()
            )

            print("\n[언어별 기사 수]")
            print(
                df["language"].value_counts()
            )

            print("\n[수집 기사 예시]")

            for _, article in df.head(5).iterrows():

                print("\n--------------------")
                print("제목:", article["headline"])
                print("출처:", article["source"])
                print("국가:", article["source_country"])
                print("언어:", article["language"])

            # 기존 Finnhub 파일과 별도 저장
            file_path = (
                DATA_DIR / "gdelt_news.csv"
            )

            df.to_csv(
                file_path,
                index=False,
                encoding="utf-8-sig"
            )

            print("\n글로벌 뉴스 저장 완료!")
            print("추가 AI API 사용량: 0 토큰")

    except requests.exceptions.RequestException as e:

        print("뉴스 수집 실패:", type(e).__name__)
        print("오류 내용:", str(e))

    except ValueError as e:

        print("데이터 처리 실패:", str(e))
