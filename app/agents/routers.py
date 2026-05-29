"""
app/agents/routers.py

FastAPI 라우터.
각 에이전트를 독립적으로 호출하는 엔드포인트와
Orchestrator를 통한 통합 챗봇 엔드포인트를 제공합니다.

엔드포인트 목록:
  [Orchestrator]
    POST /chat             - 텍스트 챗봇 (자동 라우팅)
    POST /chat/image       - 이미지 포함 챗봇
    POST /chat/reset       - 대화 기록 초기화

  [Guide Agent]
    POST /guide/text       - 텍스트 혜택/용어 설명
    POST /guide/image      - 이미지 공문서 설명

  [Search Agent]
    POST /search           - RAG 기반 혜택 검색

  [Helper Agent]
    POST /helper           - 서류 안내 (단발성)
    POST /helper/chat      - 서류 준비 단계별 대화
    POST /helper/verify    - 서류 이미지 검증
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.agents.guide.guide_agent import GuideAgent
from app.agents.helper.helper_agent import HelperAgent
from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
from app.agents.schemas import (
    BaseResponse,
    ChatRequest,
    ChatResponse,
    GuideResponse,
    GuideTextRequest,
    HelperChatRequest,
    HelperDocVerifyResponse,
    HelperRequest,
    HelperResponse,
    ResetRequest,
    SearchRequest,
    SearchResponse,
)
from app.agents.search.search_agent import SearchAgent

api_router = APIRouter()

# ------------------------------------------------------------------ #
# 허용 이미지 타입
# ------------------------------------------------------------------ #

ALLOWED_IMAGE_TYPES = {
    "image/jpeg", "image/png", "image/webp", "image/gif", "image/heic",
}


def _validate_image(file: UploadFile) -> None:
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"지원하지 않는 파일 형식: {file.content_type}. 허용: {', '.join(ALLOWED_IMAGE_TYPES)}",
        )


# ------------------------------------------------------------------ #
# 싱글톤 에이전트
# ------------------------------------------------------------------ #

_guide_agent:  GuideAgent  | None = None
_search_agent: SearchAgent | None = None
_helper_agent: HelperAgent | None = None

# session_id → OrchestratorAgent
_sessions: dict[str, OrchestratorAgent] = {}


def get_guide_agent() -> GuideAgent:
    global _guide_agent
    if _guide_agent is None:
        _guide_agent = GuideAgent()
    return _guide_agent


def get_search_agent() -> SearchAgent:
    global _search_agent
    if _search_agent is None:
        _search_agent = SearchAgent()
    return _search_agent


def get_helper_agent() -> HelperAgent:
    global _helper_agent
    if _helper_agent is None:
        _helper_agent = HelperAgent()
    return _helper_agent


def get_or_create_session(session_id: str) -> OrchestratorAgent:
    """세션 ID로 Orchestrator를 가져오거나 새로 생성."""
    if session_id not in _sessions:
        _sessions[session_id] = OrchestratorAgent(
            search_agent=get_search_agent(),
            helper_agent=get_helper_agent(),
            guide_agent=get_guide_agent(),
        )
    return _sessions[session_id]


# ================================================================== #
# Orchestrator 엔드포인트
# ================================================================== #

@api_router.post(
    "/chat",
    response_model=ChatResponse,
    summary="챗봇 대화",
    description="사용자 메시지를 적절한 에이전트(guide/search/helper)로 자동 라우팅합니다.",
    tags=["Orchestrator"],
)
async def chat(body: ChatRequest):
    orchestrator = get_or_create_session(body.session_id)
    result       = orchestrator.chat(user_message=body.message)
    return ChatResponse(
        session_id=body.session_id,
        routed_agent=result["routed_agent"],
        answer=result["answer"],
    )


@api_router.post(
    "/chat/image",
    response_model=ChatResponse,
    summary="이미지 포함 챗봇 대화",
    description="이미지(공문서/안내문)와 질문을 함께 보내면 Guide Agent가 내용을 설명합니다.",
    tags=["Orchestrator"],
)
async def chat_with_image(
    session_id: str      = Form(default="default", description="세션 ID"),
    message:    str      = Form(default="이 문서 내용을 쉽게 설명해주세요.", description="질문"),
    file:       UploadFile = File(..., description="이미지 파일"),
):
    _validate_image(file)
    image_bytes  = await file.read()
    orchestrator = get_or_create_session(session_id)
    result       = orchestrator.chat(user_message=message, image=image_bytes)
    return ChatResponse(
        session_id=session_id,
        routed_agent=result["routed_agent"],
        answer=result["answer"],
    )


@api_router.post(
    "/chat/reset",
    response_model=BaseResponse,
    summary="대화 기록 초기화",
    description="지정한 세션의 대화 기록을 모두 지웁니다.",
    tags=["Orchestrator"],
)
async def reset_session(body: ResetRequest):
    if body.session_id in _sessions:
        _sessions[body.session_id].reset()
    return BaseResponse(message=f"세션 '{body.session_id}' 초기화 완료")


# ================================================================== #
# Guide Agent 엔드포인트
# ================================================================== #

@api_router.post(
    "/guide/text",
    response_model=GuideResponse,
    summary="텍스트 혜택/용어 설명",
    description="혜택 내용이나 행정 용어를 쉬운 말로 설명합니다.",
    tags=["Guide"],
)
async def guide_text(
    body:  GuideTextRequest,
    guide: GuideAgent = Depends(get_guide_agent),
):
    answer = guide.explain_text(question=body.question, context=body.context)
    return GuideResponse(answer=answer)


@api_router.post(
    "/guide/image",
    response_model=GuideResponse,
    summary="이미지 공문서 설명",
    description="공문서나 안내문 사진을 업로드하면 내용을 쉽게 설명합니다.",
    tags=["Guide"],
)
async def guide_image(
    question: str | None   = Form(default=None, description="추가 질문 (선택)"),
    file:     UploadFile   = File(..., description="이미지 파일"),
    guide:    GuideAgent   = Depends(get_guide_agent),
):
    _validate_image(file)
    image_bytes = await file.read()
    answer      = guide.explain_image(image_bytes, question=question)
    return GuideResponse(answer=answer)


# ================================================================== #
# Search Agent 엔드포인트
# ================================================================== #

@api_router.post(
    "/search",
    response_model=SearchResponse,
    summary="혜택 검색",
    description="사용자 조건을 입력하면 ChromaDB에서 관련 복지 혜택을 찾아 설명합니다.",
    tags=["Search"],
)
async def search(
    body:          SearchRequest,
    search_agent:  SearchAgent = Depends(get_search_agent),
):
    answer = search_agent.search(query=body.query, user_condition=body.user_condition)
    return SearchResponse(answer=answer)


# ================================================================== #
# Helper Agent 엔드포인트
# ================================================================== #

@api_router.post(
    "/helper",
    response_model=HelperResponse,
    summary="서류 안내 (단발성)",
    description="정책명이나 질문을 입력하면 필요한 서류와 신청 절차를 안내합니다.",
    tags=["Helper"],
)
async def helper_guide(
    body:   HelperRequest,
    helper: HelperAgent = Depends(get_helper_agent),
):
    answer = helper.guide_documents(query=body.query, benefit_name=body.benefit_name)
    return HelperResponse(answer=answer)


@api_router.post(
    "/helper/chat",
    response_model=ChatResponse,
    summary="서류 준비 단계별 대화",
    description="세션을 유지하며 서류 준비 단계를 하나씩 안내합니다.",
    tags=["Helper"],
)
async def helper_chat(
    body:   HelperChatRequest,
    helper: HelperAgent = Depends(get_helper_agent),
):
    answer = helper.chat(session_id=body.session_id, message=body.message)
    return ChatResponse(
        session_id=body.session_id,
        routed_agent="helper",
        answer=answer,
    )


@api_router.post(
    "/helper/verify",
    response_model=HelperDocVerifyResponse,
    summary="서류 이미지 검증",
    description="서류 이미지를 업로드하면 해당 정책 신청에 적합한지 확인합니다.",
    tags=["Helper"],
)
async def helper_verify_document(
    policy_name: str | None  = Form(default=None, description="어떤 정책 신청용 서류인지 (선택)"),
    question:    str | None  = Form(default=None, description="추가 질문 (선택)"),
    file:        UploadFile  = File(..., description="서류 이미지 파일"),
    helper:      HelperAgent = Depends(get_helper_agent),
):
    _validate_image(file)
    image_bytes = await file.read()
    answer      = helper.verify_document_image(
        image_input=image_bytes,
        policy_name=policy_name,
        question=question,
    )
    return HelperDocVerifyResponse(answer=answer)


# ================================================================== #
# 헬스체크
# ================================================================== #

@api_router.get(
    "/health",
    summary="서버 상태 확인",
    tags=["System"],
)
async def health():
    return {"status": "ok", "active_sessions": len(_sessions)}
