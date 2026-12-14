import os
from pathlib import Path
from dotenv import load_dotenv

# 프로젝트 기본 경로
BASE_DIR = Path(__file__).resolve().parent

# 환경 변수 불러오기
load_dotenv(BASE_DIR / ".env", override=True)

# API 인증키
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# 기본 분석 대상
DEFAULT_TICKER = "NVDA"

# 데이터 저장 경로
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# API 인증키 설정 확인
if __name__ == "__main__":

    if FINNHUB_API_KEY:
        print("Finnhub API Key 설정 성공!")
    else:
        print("Finnhub API Key 설정 실패")

    if OPENAI_API_KEY:
        print("OpenAI API Key 설정 성공!")
    else:
        print("OpenAI API Key 설정 실패")
