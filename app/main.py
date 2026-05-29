"""
app/main.py

FastAPI 앱 진입점.
"""

from fastapi import FastAPI

from app.agents.routers import api_router

app = FastAPI(
    title="복지 혜택 안내 AI",
    description="""
기초생활수급자(소년소녀가장 포함)를 위한 복지 혜택 멀티에이전트 AI 서비스입니다.

## 주요 기능

### 🤖 Orchestrator (통합 챗봇)
- `POST /chat` - 텍스트 질문 → guide / search / helper 자동 라우팅
- `POST /chat/image` - 이미지(공문서/안내문) 업로드 → Guide Agent 설명
- `POST /chat/reset` - 대화 기록 초기화

### 📖 Guide Agent (혜택 설명)
- `POST /guide/text` - 어려운 혜택 내용·행정 용어를 쉽게 설명
- `POST /guide/image` - 공문서 사진을 쉽게 설명

### 🔍 Search Agent (혜택 검색, RAG)
- `POST /search` - 사용자 조건에 맞는 복지 혜택 검색

### 📁 Helper Agent (서류 준비)
- `POST /helper` - 정책에 필요한 서류 안내 (단발성)
- `POST /helper/chat` - 서류 준비 단계별 대화
- `POST /helper/verify` - 서류 이미지가 올바른지 검증
    """,
    version="2.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.include_router(api_router, prefix="")


@app.get("/", tags=["System"])
def read_root():
    return {
        "service": "복지 혜택 안내 AI",
        "version": "2.0.0",
        "docs":    "/docs",
    }
