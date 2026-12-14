import hashlib
import requests
import pandas as pd
import xml.etree.ElementTree as ET

from html.parser import HTMLParser
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import DATA_DIR


# =====================================
# 1. NVIDIA 공식 RSS 설정
# =====================================

RSS_URL = (
    "https://nvidianews.nvidia.com/cats/press_release.xml"
)

KST = ZoneInfo("Asia/Seoul")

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
# 2. HTML 태그 제거
# =====================================

class TextExtractor(HTMLParser):

    def __init__(self):

        super().__init__()

        self.parts = []

    def handle_data(self, data):

        self.parts.append(data)


def clean_html(text):

    parser = TextExtractor()

    parser.feed(text or "")

    return " ".join(
        " ".join(parser.parts).split()
    )


# =====================================
# 3. NVIDIA 공식 보도자료 수집
# =====================================

def collect_nvidia_news(days=30):

    print("NVIDIA 공식 보도자료 수집을 시작합니다.")

    response = requests.get(
        RSS_URL,
        timeout=30
    )

    response.raise_for_status()

    root = ET.fromstring(
        response.content
    )

    items = root.findall(".//item")

    print("RSS 전체 항목:", len(items))

    if not items:
        raise ValueError(
            "RSS에서 보도자료 항목을 찾지 못했습니다."
        )

    now = datetime.now(KST)

    cutoff = now - timedelta(days=days)

    results = []


    # =================================
    # 4. 개별 보도자료 처리
    # =================================

    for item in items:

        title = clean_html(
            item.findtext("title", "")
        )

        summary = clean_html(
            item.findtext("description", "")
        )

        url = item.findtext(
            "link", ""
        ).strip()

        pub_date = item.findtext(
            "pubDate", ""
        )

        if not title:
            continue

        if not url.startswith(
            ("https://", "http://")
        ):
            continue

        # 게시 시간 변환
        try:

            published = parsedate_to_datetime(
                pub_date
            )

            if published.tzinfo is None:
                continue

            published = published.astimezone(
                KST
            )

        except (ValueError, TypeError):
            continue

        # 수집 기간 제한
        if published < cutoff:
            continue

        if published > now:
            continue

        # 기사 고유 ID 생성
        article_id = (
            "nvidia_"
            + hashlib.sha256(
                url.encode("utf-8")
            ).hexdigest()[:20]
        )

        results.append({

            "id": article_id,

            "ticker": "NVDA",

            "source": "NVIDIA Newsroom",

            "headline": title,

            "summary": summary,

            "datetime": published.strftime(
                "%Y-%m-%d %H:%M:%S"
            ),

            "url": url,

            "provider": "NVIDIA RSS",

            "source_country": "United States",

            "language": "English",

            "source_type": "corporate_official",

            "datetime_type": "published_time",

            "content_level": (
                "headline_summary"
                if summary
                else "headline_only"
            )
        })


    # =================================
    # 5. 데이터 정리
    # =================================

    df = pd.DataFrame(
        results,
        columns=COLUMNS
    )

    if df.empty:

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
# 6. 실행 테스트
# =====================================

if __name__ == "__main__":

    try:

        df = collect_nvidia_news(
            days=30
        )

        print(
            "\n===== NVIDIA 공식 자료 수집 결과 ====="
        )

        print("수집 자료:", len(df), "개")

        if df.empty:

            print(
                "설정한 기간에 해당하는 "
                "공식 보도자료가 없습니다."
            )

        else:

            for _, article in df.head(5).iterrows():

                print("\n--------------------")

                print("제목:", article["headline"])

                print("출처:", article["source"])

                print("게시 날짜:", article["datetime"])

                print("요약:", article["summary"][:300])

                print("원문 링크:", article["url"])

                print(
                    "정보 유형:",
                    article["source_type"]
                )

            file_path = (
                DATA_DIR / "nvidia_news.csv"
            )

            df.to_csv(
                file_path,
                index=False,
                encoding="utf-8-sig"
            )

            print("\nNVIDIA 공식 자료 저장 완료!")

            print("추가 AI API 사용량: 0 토큰")

    except requests.exceptions.RequestException as e:

        print("RSS 서버 연결 실패:", type(e).__name__)

        print("오류 내용:", str(e))

    except ET.ParseError as e:

        print("RSS XML 분석 실패:", str(e))

    except (ValueError, OSError) as e:

        print("데이터 처리 실패:", str(e))
