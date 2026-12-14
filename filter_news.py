import pandas as pd
import re
from config import DATA_DIR


# 한글-영어 키워드 사전
KEYWORD_MAP = {
    "엔비디아": ["nvidia", "nvda"],
    "중국": ["china", "chinese"],
    "미국": ["united states", "u.s.", "us"],
    "반도체": ["semiconductor", "chip", "gpu"],
    "수출": ["export"],
    "규제": ["restriction", "regulation", "ban", "control"],
    "실적": ["earnings", "revenue", "profit", "eps"],
    "매출": ["revenue", "sales"],
    "금리": ["interest rate", "fed", "federal reserve"],
    "인공지능": ["artificial intelligence", "ai"],
    "데이터센터": ["data center", "datacenter"],
    "공급망": ["supply chain", "supply"],
    "경쟁": ["competition", "competitor"],
    "관세": ["tariff"],
    "신제품": ["launch", "new product", "release"],
    "젠슨 황": ["jensen huang"],
    "투자": ["investment", "investor"],
    "주가": ["stock price", "share price"],
    "블랙웰": ["blackwell"],
    "루빈": ["rubin"]
}


# 검색어에서 영어 키워드 추출
def extract_keywords(issue):

    keywords = []

    for korean, english_list in KEYWORD_MAP.items():
        if korean in issue:
            keywords.extend(english_list)

    # 사용자가 직접 입력한 영어 키워드 추가
    english_words = re.findall(
        r"[a-zA-Z0-9]+", issue
    )

    keywords.extend(english_words)

    # 소문자 변환 및 중복 제거
    return sorted(set(
        word.lower() for word in keywords
    ))


# 기사별 관련성 점수 계산
def calculate_relevance(headline, summary, keywords):

    headline = str(headline).lower()
    summary = str(summary).lower()

    score = 0
    matched = []

    for keyword in keywords:

        pattern = (
            r"\b" + re.escape(keyword) + r"s?\b"
        )

        title_match = re.search(pattern, headline)
        summary_match = re.search(pattern, summary)

        if title_match:
            score += 10

        if summary_match:
            score += 5

        if title_match or summary_match:
            matched.append(keyword)

    return score, matched


# 관련 뉴스 필터링
def filter_news(df, issue, top_n=10):

    keywords = extract_keywords(issue)

    if not keywords or df.empty:
        return df.iloc[0:0].copy()

    results = df.copy()

    scores = []
    matched_keywords = []

    for _, article in results.iterrows():

        score, matched = calculate_relevance(
            article["headline"],
            article["summary"],
            keywords
        )

        scores.append(score)
        matched_keywords.append(", ".join(matched))

    results["relevance_score"] = scores
    results["matched_keywords"] = matched_keywords

    # 관련성 점수가 0점인 기사 제외
    results = results[
        results["relevance_score"] > 0
    ]

    # 관련성 점수가 높은 기사부터 정렬
    results = results.sort_values(
        ["relevance_score", "datetime"],
        ascending=[False, False]
    )

    return results.head(top_n)


# 필터링 테스트
if __name__ == "__main__":

    file_path = DATA_DIR / "nvda_news.csv"

    df = pd.read_csv(file_path)

    issue = input("분석할 이슈를 입력하세요: ")

    filtered = filter_news(df, issue, top_n=10)

    print("\n추출된 키워드:")
    print(extract_keywords(issue))

    print(f"\n전체 뉴스: {len(df)}개")
    print(f"선별된 뉴스: {len(filtered)}개")

    for rank, (_, article) in enumerate(
        filtered.iterrows(), start=1
    ):
        print(f"\n[{rank}위]")
        print("제목:", article["headline"])
        print("관련성:", article["relevance_score"], "점")
        print("일치 키워드:", article["matched_keywords"])
        print("출처:", article["source"])

    print("\n뉴스 필터링 완료!")
