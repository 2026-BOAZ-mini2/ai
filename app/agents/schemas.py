"""
app/agents/schemas.py

API 요청/응답 Pydantic 모델 정의.
"""

from pydantic import BaseModel, Field


# ------------------------------------------------------------------ #
# 공통 응답
# ------------------------------------------------------------------ #

class BaseResponse(BaseModel):
    success: bool = True
    message: str  = "ok"


# ------------------------------------------------------------------ #
# Chat (Orchestrator)
# ------------------------------------------------------------------ #

class ChatRequest(BaseModel):
    session_id: str = Field(
        default="default",
        description="대화 세션 ID (같은 ID면 이전 대화 맥락 유지)",
        examples=["user-123"],
    )
    message: str = Field(
        description="사용자 메시지",
        examples=["기초연금이 뭔가요?"],
    )


class ChatResponse(BaseModel):
    session_id:   str = Field(description="세션 ID")
    routed_agent: str = Field(description="라우팅된 에이전트 (guide/search/helper)")
    answer:       str = Field(description="최종 응답 텍스트")


class ResetRequest(BaseModel):
    session_id: str = Field(default="default", description="초기화할 세션 ID")


# ------------------------------------------------------------------ #
# Guide Agent
# ------------------------------------------------------------------ #

class GuideTextRequest(BaseModel):
    question: str = Field(
        description="설명을 원하는 혜택 내용 또는 질문",
        examples=["의료급여 1종과 2종의 차이가 뭔가요?"],
    )
    context: str | None = Field(
        default=None,
        description="(선택) 추가 맥락 정보",
    )


class GuideResponse(BaseModel):
    answer: str = Field(description="쉽게 풀어 쓴 설명")


# ------------------------------------------------------------------ #
# Search Agent
# ------------------------------------------------------------------ #

class SearchRequest(BaseModel):
    query: str = Field(
        description="받을 수 있는 혜택을 찾기 위한 질문",
        examples=["65세 혼자 사는 노인인데 받을 수 있는 혜택이 뭔가요?"],
    )
    user_condition: str | None = Field(
        default=None,
        description="(선택) 사용자 조건 요약",
        examples=["65세, 1인 가구, 저소득"],
    )


class SearchResponse(BaseModel):
    answer: str = Field(description="검색된 혜택 안내 텍스트")


# ------------------------------------------------------------------ #
# Helper Agent
# ------------------------------------------------------------------ #

class HelperRequest(BaseModel):
    query: str = Field(
        description="서류 준비 관련 질문",
        examples=["생계급여 신청에 어떤 서류가 필요한가요?"],
    )
    benefit_name: str | None = Field(
        default=None,
        description="(선택) 혜택 이름",
        examples=["생계급여"],
    )


class HelperResponse(BaseModel):
    answer: str = Field(description="서류 안내 텍스트")


class HelperChatRequest(BaseModel):
    session_id: str = Field(
        default="default",
        description="대화 세션 ID",
    )
    message: str = Field(description="사용자 메시지")


class HelperDocVerifyResponse(BaseModel):
    answer: str = Field(description="서류 검토 결과")
