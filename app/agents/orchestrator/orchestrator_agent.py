"""
app/agents/orchestrator/orchestrator_agent.py

LangGraph 기반 멀티에이전트 오케스트레이터.

흐름:
  사용자 입력
    └─ route_node: LLM으로 어떤 에이전트를 쓸지 결정
         ├─ guide  → guide_node  → GuideAgent.explain_text / explain_image
         ├─ search → search_node → SearchAgent.search
         └─ helper → helper_node → HelperAgent.guide_documents

각 에이전트는 독립적으로도 호출 가능합니다 (routers.py 참조).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Annotated, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from app.agents.guide.guide_agent import GuideAgent
from app.agents.helper.helper_agent import HelperAgent
from app.agents.search.search_agent import SearchAgent
from app.core.llm import LLMClient, get_llm_client


# ------------------------------------------------------------------ #
# 에이전트 타입
# ------------------------------------------------------------------ #

class AgentType(str, Enum):
    GUIDE  = "guide"
    SEARCH = "search"
    HELPER = "helper"


# ------------------------------------------------------------------ #
# LangGraph 상태
# ------------------------------------------------------------------ #

class OrchestratorState(TypedDict):
    # add_messages reducer: 메시지를 append 방식으로 관리
    messages:       Annotated[list[dict], add_messages]
    image:          bytes | None          # 이미지 입력 (있으면 항상 guide)
    routed_agent:   str                   # 라우팅된 에이전트 이름
    extracted_info: dict                  # LLM이 추출한 부가 정보
    answer:         str                   # 최종 응답


# ------------------------------------------------------------------ #
# 라우팅 프롬프트
# ------------------------------------------------------------------ #

ROUTER_SYSTEM_PROMPT = """당신은 기초생활수급자를 위한 복지 혜택 안내 서비스의 오케스트레이터입니다.

사용자의 메시지를 분석하여 아래 JSON 형식으로만 응답하세요. 다른 텍스트는 절대 포함하지 마세요.

분류 기준:
- "guide": 특정 혜택/정책/공문서의 내용이 무엇인지 물어보거나, 어렵게 쓰인 내용 설명 요청
  예) "이 서류가 무슨 말인지 모르겠어요", "기초연금이 뭔가요?", "이 혜택 내용 설명해줘"
- "search": 본인이 받을 수 있는 혜택을 찾고 싶어하는 경우
  예) "제가 받을 수 있는 혜택이 뭔가요?", "65세 혼자 사는데 뭘 받을 수 있어요?"
- "helper": 신청 서류, 제출 서류, 준비물이 뭔지 또는 해당 서류가 맞는지 물어보는 경우
  예) "신청하려면 뭘 준비해야 하나요?", "어떤 서류가 필요한가요?", "이 서류를 올리면 되나요?"

응답 JSON 형식:
{
  "agent": "guide" | "search" | "helper",
  "reason": "라우팅 이유 (한 줄)",
  "extracted_info": {
    "benefit_name": "언급된 혜택 이름 (없으면 null)",
    "user_condition": "사용자 조건/상황 요약 (없으면 null)",
    "document_type": "문서 유형 (없으면 null)"
  }
}
"""


# ------------------------------------------------------------------ #
# Orchestrator Agent
# ------------------------------------------------------------------ #

class OrchestratorAgent:
    """
    LangGraph 기반 멀티에이전트 오케스트레이터.

    사용 예시:
        orchestrator = OrchestratorAgent()
        result = orchestrator.chat("기초연금이 뭔가요?")
        # result = {"answer": "...", "routed_agent": "guide"}
    """

    def __init__(
        self,
        llm_client:   LLMClient   | None = None,
        guide_agent:  GuideAgent  | None = None,
        search_agent: SearchAgent | None = None,
        helper_agent: HelperAgent | None = None,
    ):
        self.llm          = llm_client   or get_llm_client()
        self.guide_agent  = guide_agent  or GuideAgent(self.llm)
        self.search_agent = search_agent or SearchAgent(self.llm)
        self.helper_agent = helper_agent or HelperAgent(self.llm)

        # 대화 기록 (세션 내 유지)
        self._history: list[dict] = []

        # LangGraph 그래프 빌드
        self._graph = self._build_graph()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def chat(self, user_message: str, image: bytes | None = None) -> dict:
        """
        사용자 메시지(텍스트 또는 이미지)를 받아 최종 응답을 반환합니다.

        Args:
            user_message: 사용자 텍스트 입력
            image:        (선택) 이미지 바이트

        Returns:
            {"answer": str, "routed_agent": str}
        """
        self._history.append({"role": "user", "content": user_message})

        initial_state: OrchestratorState = {
            "messages":       list(self._history),
            "image":          image,
            "routed_agent":   "",
            "extracted_info": {},
            "answer":         "",
        }

        result = self._graph.invoke(initial_state)

        self._history.append({"role": "assistant", "content": result["answer"]})

        return {
            "answer":       result["answer"],
            "routed_agent": result["routed_agent"],
        }

    def reset(self) -> None:
        """대화 기록을 초기화합니다."""
        self._history.clear()

    # ------------------------------------------------------------------ #
    # LangGraph 그래프 구성
    # ------------------------------------------------------------------ #

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(OrchestratorState)

        # 노드 등록
        graph.add_node("route",  self._route_node)
        graph.add_node("guide",  self._guide_node)
        graph.add_node("search", self._search_node)
        graph.add_node("helper", self._helper_node)

        # 진입점
        graph.set_entry_point("route")

        # 조건부 엣지: route 결과에 따라 분기
        graph.add_conditional_edges(
            "route",
            self._route_condition,
            {
                AgentType.GUIDE:  "guide",
                AgentType.SEARCH: "search",
                AgentType.HELPER: "helper",
            },
        )

        # 각 에이전트 노드 → END
        graph.add_edge("guide",  END)
        graph.add_edge("search", END)
        graph.add_edge("helper", END)

        return graph.compile()

    # ------------------------------------------------------------------ #
    # 노드 함수
    # ------------------------------------------------------------------ #

    def _route_node(self, state: OrchestratorState) -> OrchestratorState:
        """이미지가 있으면 guide, 없으면 LLM으로 라우팅 결정."""
        if state.get("image"):
            return {**state, "routed_agent": AgentType.GUIDE, "extracted_info": {}}

        user_message = self._last_user_message(state["messages"])
        routing      = self._llm_route(user_message, state["messages"])

        return {
            **state,
            "routed_agent":   routing["agent"],
            "extracted_info": routing["extracted_info"],
        }

    def _guide_node(self, state: OrchestratorState) -> OrchestratorState:
        user_message = self._last_user_message(state["messages"])
        image        = state.get("image")

        if image:
            answer = self.guide_agent.explain_image(image, question=user_message)
        else:
            info    = state.get("extracted_info", {})
            context = self._build_context_string(info)
            answer  = self.guide_agent.explain_text(question=user_message, context=context)

        return {**state, "answer": answer}

    def _search_node(self, state: OrchestratorState) -> OrchestratorState:
        user_message   = self._last_user_message(state["messages"])
        user_condition = state.get("extracted_info", {}).get("user_condition")
        answer         = self.search_agent.search(
            query=user_message,
            user_condition=user_condition,
        )
        return {**state, "answer": answer}

    def _helper_node(self, state: OrchestratorState) -> OrchestratorState:
        user_message = self._last_user_message(state["messages"])
        benefit_name = state.get("extracted_info", {}).get("benefit_name")
        answer       = self.helper_agent.guide_documents(
            query=user_message,
            benefit_name=benefit_name,
        )
        return {**state, "answer": answer}

    # ------------------------------------------------------------------ #
    # 조건부 엣지 함수
    # ------------------------------------------------------------------ #

    def _route_condition(self, state: OrchestratorState) -> str:
        return state["routed_agent"]

    # ------------------------------------------------------------------ #
    # LLM 라우팅
    # ------------------------------------------------------------------ #

    def _llm_route(self, user_message: str, messages: list[dict]) -> dict:
        """LLM으로 어떤 에이전트를 쓸지 결정하고 부가 정보를 추출합니다."""
        # 최근 대화 맥락 (현재 메시지 제외)
        context_str = "\n".join(
            f"[{m['role']}] {m['content']}" for m in messages[:-1][-6:]
        )

        routing_prompt = (
            f"이전 대화:\n{context_str if context_str else '(없음)'}\n\n"
            f"현재 사용자 메시지:\n{user_message}\n\n"
            "위 메시지를 분석하여 JSON으로만 응답하세요."
        )

        raw = self.llm.chat(
            [{"role": "user", "content": routing_prompt}],
            system=ROUTER_SYSTEM_PROMPT,
        )

        return self._parse_routing(raw)

    def _parse_routing(self, raw: str) -> dict:
        """LLM 라우팅 응답 파싱. 실패 시 guide로 폴백."""
        try:
            cleaned = (
                raw.strip()
                .removeprefix("```json")
                .removeprefix("```")
                .removesuffix("```")
                .strip()
            )
            data  = json.loads(cleaned)
            agent = data.get("agent", "guide")
            # 유효한 agent 값인지 검증
            if agent not in AgentType._value2member_map_:
                agent = AgentType.GUIDE
            return {
                "agent":          AgentType(agent),
                "reason":         data.get("reason", ""),
                "extracted_info": data.get("extracted_info", {}),
            }
        except (json.JSONDecodeError, ValueError):
            return {
                "agent":          AgentType.GUIDE,
                "reason":         "파싱 실패, guide로 폴백",
                "extracted_info": {},
            }

    # ------------------------------------------------------------------ #
    # 유틸리티
    # ------------------------------------------------------------------ #

    @staticmethod
    def _last_user_message(messages: list[dict]) -> str:
        for m in reversed(messages):
            if m.get("role") == "user":
                return m.get("content", "")
        return ""

    @staticmethod
    def _build_context_string(extracted_info: dict) -> str | None:
        parts = []
        if extracted_info.get("benefit_name"):
            parts.append(f"혜택 이름: {extracted_info['benefit_name']}")
        if extracted_info.get("user_condition"):
            parts.append(f"사용자 상황: {extracted_info['user_condition']}")
        if extracted_info.get("document_type"):
            parts.append(f"문서 유형: {extracted_info['document_type']}")
        return "\n".join(parts) if parts else None
