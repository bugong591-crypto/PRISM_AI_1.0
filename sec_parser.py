import os
import re
import time
import hashlib
import requests
import pandas as pd

from bs4 import BeautifulSoup
from dotenv import load_dotenv
from urllib.parse import urlparse

from config import DATA_DIR
from issue_parser import extract_keyword_groups, contains_keyword


# =====================================
# 1. 기본 설정
# =====================================

load_dotenv()

SEC_EMAIL = os.getenv("SEC_EMAIL", "").strip()

REQUEST_INTERVAL = 2

CACHE_DIR = DATA_DIR / "sec_cache"
CACHE_DIR.mkdir(exist_ok=True)


# =====================================
# 2. 이슈별 검색 키워드
# =====================================

KEYWORD_GROUPS = {
    "중국": {
        "china": 5,
        "chinese": 3,
        "hong kong": 2
    },
    "수출": {
        "export": 3,
        "export control": 8,
        "export restrictions": 8,
        "export license": 7,
        "export licensing": 7
    },
    "규제": {
        "regulation": 3,
        "restrictions": 4,
        "licensing requirements": 6,
        "bureau of industry and security": 8,
        "trade restrictions": 6
    },
    "반도체": {
        "semiconductor": 3,
        "chip": 2,
        "advanced computing": 5,
        "gpu": 2
    },
    "실적": {
        "revenue": 5,
        "net income": 5,
        "gross margin": 5,
        "operating income": 4
    },
    "공급망": {
        "supply chain": 8,
        "manufacturing": 4,
        "inventory": 3,
        "suppliers": 4
    },
    "위험": {
        "risk factors": 6,
        "material adverse effect": 6,
        "uncertainty": 3
    }
}


# =====================================
# 3. 검색 키워드 추출
# =====================================

def extract_sec_keywords(issue):
    keywords = {}
    for label, terms in extract_keyword_groups(issue).items():
        old = KEYWORD_GROUPS.get(label, {})
        for term in terms:
            if not re.search(r"[가-힣]", term):
                keywords[term] = old.get(term, 5 if " " in term else 3)
    return keywords

# =====================================
# 4. SEC 공시 원문 다운로드
# =====================================

def download_filing(url):

    parsed_url = urlparse(url)

    if (
        parsed_url.scheme != "https"
        or parsed_url.hostname != "www.sec.gov"
        or not parsed_url.path.startswith(
            "/Archives/edgar/data/"
        )
    ):

        raise ValueError("SEC 공식 공시 주소가 아닙니다.")

    cache_name = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest() + ".html"

    cache_path = CACHE_DIR / cache_name

    # 이전에 다운로드한 파일 재사용
    if cache_path.exists():

        print("저장된 공시 원문 재사용")

        return cache_path.read_bytes()

    if (
        not SEC_EMAIL
        or SEC_EMAIL == "your_email@example.com"
    ):

        raise ValueError("SEC_EMAIL 설정이 필요합니다.")

    headers = {
        "User-Agent": f"PRISM AI Research {SEC_EMAIL}",
        "Accept": "text/html,application/xhtml+xml"
    }

    time.sleep(REQUEST_INTERVAL)

    response = requests.get(
        url,
        headers=headers,
        timeout=45,
        allow_redirects=False
    )

    if response.status_code in (403, 429):

        print("SEC 서버 접근 제한 발생")
        print("상태 코드:", response.status_code)

    response.raise_for_status()

    if response.status_code != 200:

        raise ValueError("정상적인 공시 응답이 아닙니다.")

    html = response.content

    cache_path.write_bytes(html)

    return html


# =====================================
# 5. 공시 본문 및 문단 추출
# =====================================

def extract_paragraphs(html):

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    # 불필요한 요소 제거
    for tag in soup.find_all([
        "script",
        "style",
        "noscript",
        "ix:header",
        "ix:hidden",
        "head"
    ]):

        tag.decompose()

    # 숨겨진 HTML 요소 제거
    for tag in list(soup.find_all(True)):

        if tag.attrs is None:
            continue

        style = str(
            tag.get("style", "")
        ).replace(" ", "").lower()

        if (
            tag.has_attr("hidden")
            or "display:none" in style
            or "visibility:hidden" in style
        ):

            tag.decompose()

    # 표 데이터는 이번 버전에서 제외
    for table in soup.find_all("table"):

        table.decompose()

    paragraphs = []

    seen = set()

    # 문단 단위 추출
    for tag in soup.find_all(["p", "div"]):

        # 상위 컨테이너 중복 제거
        if tag.find(["p", "div"]):

            continue

        text = tag.get_text(
            separator=" ",
            strip=True
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        ).strip()

        # 짧은 메뉴 및 페이지 번호 제외
        if len(text) < 80:

            continue

        normalized = text.lower()

        if normalized in seen:

            continue

        seen.add(normalized)

        paragraphs.append(text)

    return paragraphs


# =====================================
# 6. 문단 관련성 점수 계산
# =====================================

def score_paragraph(text, keywords):

    text_lower = text.lower()

    score = 0

    matched_keywords = []

    for keyword, weight in keywords.items():

        pattern = (
            r"(?<!\w)"
            + re.escape(keyword.lower())
            + r"(?!\w)"
        )

        matches = re.findall(
            pattern,
            text_lower
        )

        if matches:

            # 같은 단어의 지나친 반복 방지
            count = min(len(matches), 3)

            score += count * weight

            matched_keywords.append(keyword)

    return score, matched_keywords


# =====================================
# 7. 관련 문단 선별
# =====================================

def select_relevant_paragraphs(
    paragraphs,
    keywords,
    max_paragraphs=5
):

    selected = []

    for number, paragraph in enumerate(
        paragraphs, start=1
    ):

        score, matched = score_paragraph(
            paragraph,
            keywords
        )

        if score < 5:

            continue

        selected.append({
            "paragraph_number": number,
            "text": paragraph,
            "keyword_score": score,
            "matched_keywords": matched
        })

    selected.sort(
        key=lambda item: item["keyword_score"],
        reverse=True
    )

    return selected[:max_paragraphs]


# =====================================
# 8. 전체 SEC 공시 분석
# =====================================

def parse_sec_filings(
    issue,
    max_filings=5,
    max_paragraphs=5
):

    file_path = DATA_DIR / "sec_filings.csv"

    if not file_path.exists():

        raise ValueError(
            "sec_filings.csv 파일이 없습니다."
        )

    df = pd.read_csv(
        file_path,
        dtype=str,
        keep_default_na=False
    )

    keywords = extract_sec_keywords(issue)

    print("\n분석 이슈:", issue)

    print("\n[검색 키워드]")
    print(keywords)

    if not keywords:
        print("영어 검색어 없음: SEC 문단 검색 생략")
        return pd.DataFrame(columns=list(df.columns) + ["parent_filing_id", "analysis_issue"])

    results = []

    total_documents = 0

    failed_documents = 0

    for _, filing in df.head(max_filings).iterrows():

        print("\n============================")

        print("공시:", filing["headline"])

        print("제출일:", filing["filing_date"])

        try:

            html = download_filing(
                filing["url"]
            )

            paragraphs = extract_paragraphs(html)

            print(
                "추출된 전체 문단:",
                len(paragraphs)
            )

            if not paragraphs:

                raise ValueError(
                    "본문 문단을 추출하지 못했습니다."
                )

            selected = select_relevant_paragraphs(
                paragraphs,
                keywords,
                max_paragraphs=max_paragraphs
            )

            total_documents += 1

            print(
                "관련 문단:",
                len(selected)
            )

            for paragraph in selected:

                paragraph_id = (
                    filing["id"]
                    + "_P"
                    + str(paragraph["paragraph_number"])
                )

                result = filing.to_dict()

                result.update({

                    "id": paragraph_id,

                    "parent_filing_id": filing["id"],

                    "headline": (
                        filing["headline"]
                        + " | Paragraph "
                        + str(
                            paragraph["paragraph_number"]
                        )
                    ),

                    "summary": paragraph["text"],

                    "content_level": "filing_excerpt",

                    "paragraph_number": paragraph[
                        "paragraph_number"
                    ],

                    "keyword_score": paragraph[
                        "keyword_score"
                    ],

                    "matched_keywords": ", ".join(
                        paragraph["matched_keywords"]
                    ),

                    "analysis_issue": issue
                })

                results.append(result)

                print(
                    "\n문단 번호:",
                    paragraph["paragraph_number"]
                )

                print(
                    "관련성 점수:",
                    paragraph["keyword_score"]
                )

                print(
                    "일치 키워드:",
                    paragraph["matched_keywords"]
                )

                print(
                    "본문:",
                    paragraph["text"][:400]
                )

        except requests.exceptions.HTTPError as e:

            failed_documents += 1

            status = (
                e.response.status_code
                if e.response is not None
                else None
            )

            print("공시 다운로드 실패:", status)

            if status in (403, 429):

                print(
                    "접근 제한으로 추가 요청을 중단합니다."
                )

                break

        except (
            requests.exceptions.RequestException,
            ValueError,
            OSError
        ) as e:

            failed_documents += 1

            print("공시 처리 실패:", str(e))

    result_columns = list(df.columns) + [
        "parent_filing_id",
        "paragraph_number",
        "keyword_score",
        "matched_keywords",
        "analysis_issue"
    ]

    result_df = pd.DataFrame(
        results,
        columns=result_columns
    )

    if not result_df.empty:

        result_df = result_df.sort_values(
            "keyword_score",
            ascending=False
        ).reset_index(drop=True)

    print("\n===== SEC 본문 분석 결과 =====")

    print("본문 처리 완료:", total_documents)

    print("처리 실패:", failed_documents)

    print("추출된 관련 문단:", len(result_df))

    return result_df


# =====================================
# 9. 실행 테스트
# =====================================

if __name__ == "__main__":

    try:

        issue = input(
            "분석할 이슈를 입력하세요: "
        ).strip()

        df = parse_sec_filings(
            issue,
            max_filings=5,
            max_paragraphs=5
        )

        file_path = DATA_DIR / "sec_parsed.csv"

        df.to_csv(
            file_path,
            index=False,
            encoding="utf-8-sig"
        )

        if df.empty:

            print("저장된 관련 문단이 없습니다.")

        else:

            print("SEC 관련 문단 저장 완료!")

        print("추가 AI API 사용량: 0 토큰")

    except (
        ValueError,
        KeyError,
        OSError
    ) as e:

        print("분석 실패:", str(e))
