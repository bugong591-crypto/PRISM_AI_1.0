import finnhub
import pandas as pd
from datetime import datetime, timedelta
from config import FINNHUB_API_KEY, DEFAULT_TICKER, DATA_DIR


def collect_news(ticker=DEFAULT_TICKER, days=7):

    # API 인증키 확인
    if not FINNHUB_API_KEY:
        raise ValueError("Finnhub API Key가 설정되지 않았습니다.")

    # Finnhub 서버 연결
    client = finnhub.Client(api_key=FINNHUB_API_KEY)

    # 뉴스 수집 기간 설정
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)

    # 기업 관련 뉴스 요청
    news = client.company_news(
        ticker,
        _from=start_date.strftime("%Y-%m-%d"),
        to=end_date.strftime("%Y-%m-%d")
    )

    # 뉴스 데이터 정리
    articles = []

    for item in news:
        articles.append({
            "id": item.get("id"),
            "ticker": ticker,
            "source": item.get("source"),
            "headline": item.get("headline"),
            "summary": item.get("summary"),
            "datetime": datetime.fromtimestamp(
                item.get("datetime", 0)
            ).strftime("%Y-%m-%d %H:%M:%S"),
            "url": item.get("url")
        })

    # 데이터프레임 생성
    df = pd.DataFrame(articles)

    if not df.empty:
        # 중복 기사 제거
        df = df.drop_duplicates(subset=["headline"])

        # 최신 기사부터 정렬
        df = df.sort_values("datetime", ascending=False)

    return df


# 뉴스 수집 테스트
if __name__ == "__main__":

    print("엔비디아 뉴스 수집을 시작합니다.")

    try:
        df = collect_news("NVDA", days=7)

        print(f"수집된 뉴스: {len(df)}개")

        if not df.empty:
            print(df[["datetime", "source", "headline"]].head(10))

            # CSV 파일 저장
            file_path = DATA_DIR / "nvda_news.csv"
            df.to_csv(file_path, index=False, encoding="utf-8-sig")

            print(f"저장 완료: {file_path}")
        else:
            print("수집된 뉴스가 없습니다.")

    except Exception:
        print("뉴스 수집 실패: API 인증 및 네트워크 상태를 확인하세요.")
