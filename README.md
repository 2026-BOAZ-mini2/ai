# 복지 혜택 안내 AI — Backend (Agent Server)

기초생활수급자 및 소년소녀가장을 위한 복지 혜택 안내 멀티에이전트 서버입니다.
FastAPI + LangGraph 기반으로 구성되며, Streamlit 프론트엔드와 HTTP로 통신합니다.

---

## 프로젝트 구조

```
backend/
├── app/
│   ├── main.py                          # FastAPI 진입점
│   ├── agents/
│   │   ├── orchestrator/
│   │   │   └── orchestrator_agent.py   # LangGraph 오케스트레이터
│   │   ├── guide/
│   │   │   └── guide_agent.py          # 정책 설명 에이전트
│   │   ├── search/
│   │   │   ├── search_agent.py         # RAG 혜택 검색 에이전트
│   │   │   └── embed_store.py          # 벡터 DB 구축 스크립트
│   │   ├── helper/
│   │   │   └── helper_agent.py         # 서류 준비 도우미 에이전트
│   │   ├── routers.py                  # FastAPI 라우터
│   │   └── schemas.py                  # 요청/응답 Pydantic 모델
│   ├── core/
│   │   └── llm.py                      # Gemini LLM 클라이언트
│   └── data/
│       ├── collect_data.py             # 공공데이터 수집
│       ├── filter_data.py              # 데이터 필터링
│       ├── data_loader.py              # 정책 데이터 로더
│       └── filtered/
│           ├── central_welfare.json    # 중앙부처 복지서비스
│           ├── local_welfare.json      # 지자체 복지서비스
│           └── laws.json               # 관련 법령 조문
├── requirements.txt
└── .env
```

---

## 에이전트 구조

```
사용자 요청
    └── OrchestratorAgent (LangGraph)
          ├── route 노드: LLM으로 어떤 에이전트를 쓸지 판단
          │
          ├── 📖 GuideAgent
          │     텍스트/이미지로 정책·용어를 쉽게 설명
          │
          ├── 🔍 SearchAgent
          │     ChromaDB + bge-m3 RAG로 맞춤 혜택 검색
          │
          └── 📁 HelperAgent
                단계별 서류 준비 안내 + 서류 이미지 검증
```

---

## 환경 설정

### 1. 패키지 설치

```bash
pip install -r requirements.txt
```

### 2. 환경변수 설정

프로젝트 루트에 `.env` 파일을 생성합니다.

```env
GEMINI_API_KEY=your_gemini_api_key
PUBLIC_DATA_API_KEY=your_public_data_api_key   # 공공데이터 수집 시 필요
```

---

## 데이터 준비 및 벡터 DB 구축

SearchAgent는 ChromaDB 벡터 DB를 사용합니다. 서버 실행 전에 아래 순서로 진행하세요.

### 1단계: 공공데이터 수집

```bash
python -m app.data.collect_data
```

`app/data/raw/` 에 아래 파일이 생성됩니다.
- `central_welfare.json` — 중앙부처 복지서비스
- `local_welfare.json` — 지자체 복지서비스
- `laws.json` — 관련 법령 조문

### 2단계: 데이터 필터링

```bash
python -m app.data.filter_data
```

`app/data/filtered/` 에 정제된 JSON이 저장됩니다.

### 3단계: 벡터 DB 구축

```bash
python -m app.agents.search.embed_store
```

`app/data/chroma/` 에 ChromaDB가 생성됩니다. 최초 실행 시 bge-m3 모델(약 570MB)이 자동 다운로드됩니다.

> 공공데이터를 새로 수집하지 않아도 `app/data/filtered/` 에 JSON 파일이 있으면 3단계부터 바로 실행할 수 있습니다.

---

## 서버 실행

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

서버 실행 후 아래 URL에서 API 문서를 확인할 수 있습니다.

- Swagger UI: `http://localhost:8000/docs`
- 상태 확인: `http://localhost:8000/health`

---

## API 엔드포인트

### Orchestrator (자동 라우팅)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/chat` | 텍스트 → guide / search / helper 자동 라우팅 |
| POST | `/chat/image` | 이미지 + 텍스트 → GuideAgent 설명 |
| POST | `/chat/reset` | 대화 기록 초기화 |

### Guide Agent

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/guide/text` | 혜택·용어 텍스트 설명 |
| POST | `/guide/image` | 공문서 사진 설명 |

### Search Agent

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/search` | 사용자 조건 기반 혜택 검색 (RAG) |

### Helper Agent

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/helper` | 서류 안내 단발성 응답 |
| POST | `/helper/chat` | 서류 준비 단계별 대화 |
| POST | `/helper/verify` | 서류 이미지 검증 |

### 요청/응답 예시

**POST /search**
```json
// 요청
{
  "query": "65세 혼자 사는 노인인데 받을 수 있는 혜택이 뭔가요?",
  "user_condition": "65세, 1인 가구, 기초생활수급자"
}

// 응답
{
  "answer": "📋 찾은 혜택 요약 ..."
}
```

**POST /helper/chat**
```json
// 요청
{
  "session_id": "user-123",
  "message": "생계급여"
}

// 응답
{
  "session_id": "user-123",
  "routed_agent": "helper",
  "answer": "🔍 검색 결과 (3개) ..."
}
```

---

## 에이전트 개별 사용

각 에이전트는 FastAPI 없이 Python 코드에서 직접 사용할 수도 있습니다.

```python
# Guide Agent
from app.agents.guide.guide_agent import GuideAgent
agent = GuideAgent()
print(agent.explain_text("기초연금이 뭔가요?"))

# Search Agent
from app.agents.search.search_agent import SearchAgent
agent = SearchAgent()
print(agent.search("65세 노인 혜택", user_condition="1인 가구"))

# Helper Agent
from app.agents.helper.helper_agent import HelperAgent
agent = HelperAgent()
print(agent.guide_documents("생계급여 신청하려면 뭘 준비해야 해요?"))

# Orchestrator
from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
agent = OrchestratorAgent()
result = agent.chat("기초연금이 뭔가요?")
print(result["answer"])
```

---

## 주요 기술 스택

| 항목 | 기술 |
|------|------|
| 웹 프레임워크 | FastAPI |
| LLM | Google Gemini 2.0 Flash |
| 에이전트 오케스트레이션 | LangGraph |
| 벡터 DB | ChromaDB |
| 임베딩 모델 | BAAI/bge-m3 (sentence-transformers) |
| 데이터 출처 | 복지로 공공데이터포털 API, 법제처 API |
