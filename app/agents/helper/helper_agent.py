"""
app/agents/helper/helper_agent.py

신청 서류 준비를 도와주는 에이전트.

── 두 가지 사용 경로 ──────────────────────────────────────────────
1. Orchestrator 경유 (/chat 라우팅)
   orchestrator → helper_agent.guide_documents(query, benefit_name)
   단발성 응답: 정책 검색 결과 + 체크리스트 + 서류 안내를 한 번에 반환

2. 이미지 서류 검증
   helper_agent.verify_document_image(image, policy_name)
   서류 이미지가 해당 정책 신청에 적합한지 LLM으로 판단

── 상태 흐름 (직접 대화 시) ──────────────────────────────────────
   SEARCH → SELECT → CHECKLIST → DOC_VERIFY → COMPLETE
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from google.genai import types

from app.core.llm import LLMClient, get_llm_client
from app.data.data_loader import load_all_policies, search_policies


# ------------------------------------------------------------------ #
# 상태 정의
# ------------------------------------------------------------------ #

class HelperState(str, Enum):
    SEARCH     = "search"
    SELECT     = "select"
    CHECKLIST  = "checklist"
    DOC_VERIFY = "doc_verify"
    COMPLETE   = "complete"


# ------------------------------------------------------------------ #
# 세션 데이터
# ------------------------------------------------------------------ #

@dataclass
class HelperSession:
    state:           HelperState    = HelperState.SEARCH
    search_results:  list[dict]     = field(default_factory=list)
    selected_policy: Optional[dict] = None
    checklist_idx:   int            = 0
    checked_items:   list[bool]     = field(default_factory=list)
    user_docs:       list[str]      = field(default_factory=list)

    def reset(self) -> None:
        self.state           = HelperState.SEARCH
        self.search_results  = []
        self.selected_policy = None
        self.checklist_idx   = 0
        self.checked_items   = []
        self.user_docs       = []


# ------------------------------------------------------------------ #
# Helper Agent
# ------------------------------------------------------------------ #

class HelperAgent:
    """
    복지 서비스 신청 서류 준비 도우미 에이전트.

    사용 예시:
        agent = HelperAgent()

        # 1. Orchestrator 경유 (단발성)
        answer = agent.guide_documents("생계급여 신청하려면 뭘 준비해야 해요?")

        # 2. 이미지 서류 검증
        answer = agent.verify_document_image(image_bytes, "생계급여")

        # 3. 직접 대화 (상태 유지)
        answer = agent.chat(session_id="user-123", message="생계급여")
    """

    def __init__(self, llm_client: LLMClient | None = None):
        self.llm      = llm_client or get_llm_client()
        self.policies = load_all_policies(use_api=False)
        self._sessions: dict[str, HelperSession] = {}

    # ------------------------------------------------------------------ #
    # Orchestrator 인터페이스 (단발성 응답)
    # ------------------------------------------------------------------ #

    def guide_documents(self, query: str, benefit_name: str | None = None) -> str:
        """
        단발성으로 정책 검색 + 체크리스트 + 서류 안내를 한 번에 반환.

        Args:
            query:        사용자 원문 메시지
            benefit_name: Orchestrator가 추출한 혜택 이름 (있으면 우선 검색)
        """
        search_term = benefit_name or query
        results     = search_policies(search_term, self.policies)

        if not results:
            return self._llm_general_guide(query)

        return self._format_full_guide(results[0])

    # ------------------------------------------------------------------ #
    # 이미지 서류 검증
    # ------------------------------------------------------------------ #

    def verify_document_image(
        self,
        image_input: str | bytes,
        policy_name: str | None = None,
        question: str | None = None,
    ) -> str:
        """
        서류 이미지를 받아 해당 정책 신청에 적합한지 확인합니다.

        Args:
            image_input:  이미지 파일 경로(str) 또는 바이트(bytes)
            policy_name:  (선택) 어떤 정책 신청용 서류인지
            question:     (선택) 추가 질문

        Returns:
            서류 검토 결과 텍스트
        """
        image_bytes, mime_type = self._load_image(image_input)
        base64_image = base64.b64encode(image_bytes).decode("utf-8")

        # 정책에 맞는 필요 서류 조회
        required_docs = ""
        if policy_name:
            results = search_policies(policy_name, self.policies)
            if results:
                required_docs = results[0].get("제출서류", "")

        if question:
            user_text = question
        elif policy_name and required_docs:
            user_text = (
                f"이 서류 이미지가 '{policy_name}' 신청에 필요한 서류인지 확인해주세요.\n"
                f"해당 정책에 필요한 서류 목록: {required_docs}\n\n"
                "다음을 판단해주세요:\n"
                "1. 이 서류가 어떤 종류의 서류인지\n"
                "2. 해당 정책 신청에 적합한 서류인지\n"
                "3. 서류가 올바르게 작성/발급되었는지 (날짜, 도장, 기재 사항 등)\n"
                "4. 부족하거나 추가로 필요한 서류가 있다면 안내해주세요."
            )
        else:
            user_text = (
                "이 서류 이미지를 확인해주세요.\n"
                "1. 어떤 종류의 서류인지 알려주세요.\n"
                "2. 복지 혜택 신청에 사용할 수 있는 서류인지 확인해주세요.\n"
                "3. 서류가 올바르게 작성/발급되었는지 검토해주세요."
            )

        system_prompt = """당신은 복지 혜택 신청 서류 전문가입니다.
서류 이미지를 보고 다음을 안내합니다:
- 서류 종류 식별
- 해당 정책 신청에 적합한지 여부
- 서류의 유효성 (날짜, 발급기관, 기재 사항)
- 부족한 서류 안내

항상 친절하고 구체적으로 답변하세요. 확인이 어려운 부분은 솔직하게 말씀해주세요."""

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part(
                        inline_data=types.Blob(mime_type=mime_type, data=base64_image)
                    ),
                    types.Part(text=user_text),
                ],
            )
        ]

        config = types.GenerateContentConfig(
            max_output_tokens=self.llm.max_tokens,
            system_instruction=system_prompt,
        )

        response = self.llm.client.models.generate_content(
            model=self.llm.model,
            contents=contents,
            config=config,
        )
        return response.text

    # ------------------------------------------------------------------ #
    # 직접 대화 인터페이스 (상태 유지)
    # ------------------------------------------------------------------ #

    def chat(self, session_id: str, message: str) -> str:
        """
        세션 단위 대화. /helper/chat 엔드포인트에서 사용.
        """
        session = self._get_or_create_session(session_id)
        message = message.strip()

        if message.lower() in ("처음", "reset", "다시", "초기화"):
            session.reset()
            return self._welcome_message()

        if session.state == HelperState.SEARCH:
            return self._handle_search(session, message)
        elif session.state == HelperState.SELECT:
            return self._handle_select(session, message)
        elif session.state == HelperState.CHECKLIST:
            return self._handle_checklist(session, message)
        elif session.state == HelperState.DOC_VERIFY:
            return self._handle_doc_verify(session, message)
        elif session.state == HelperState.COMPLETE:
            return self._handle_complete(session, message)

        session.reset()
        return self._welcome_message()

    def reset_session(self, session_id: str) -> None:
        if session_id in self._sessions:
            self._sessions[session_id].reset()

    # ------------------------------------------------------------------ #
    # 상태별 핸들러
    # ------------------------------------------------------------------ #

    def _handle_search(self, session: HelperSession, query: str) -> str:
        results = search_policies(query, self.policies)

        if not results:
            return (
                f"'{query}'에 해당하는 정책을 찾지 못했어요.\n\n"
                "다른 키워드로 검색해 보세요.\n"
                "예시: 생계, 의료, 주거, 교육, 장학금, 에너지, 문화, 통신, 자립"
            )

        session.search_results = results
        session.state          = HelperState.SELECT

        lines = [f"🔍 **검색 결과** ({len(results)}개)\n"]
        for i, p in enumerate(results, 1):
            tag = "소년소녀" if "소년소녀" in p.get("지원대상", "") else "기초수급"
            lines.append(
                f"**{i}.** {p['정책명']} [{tag}]\n"
                f"   기관: {p['기관']} | 분류: {p['정책분류']} | 지원: {p['지원형태']}\n"
                f"   대상: {p['나이']}\n"
            )
        lines.append("▶ 번호를 입력해 선택하세요.")
        return "\n".join(lines)

    def _handle_select(self, session: HelperSession, user_input: str) -> str:
        try:
            idx = int(user_input) - 1
            if not (0 <= idx < len(session.search_results)):
                raise ValueError
        except ValueError:
            matches = [p for p in session.search_results if user_input in p["정책명"]]
            if not matches:
                return f"올바른 번호(1~{len(session.search_results)})를 입력해 주세요."
            idx = session.search_results.index(matches[0])

        policy                  = session.search_results[idx]
        session.selected_policy = policy
        checklist               = policy.get("체크리스트", [])
        session.checked_items   = [False] * len(checklist)
        session.checklist_idx   = 0
        session.state           = HelperState.CHECKLIST

        content = policy["내용"]
        brief   = content[:80] + "..." if len(content) > 80 else content
        cond    = policy["조건"]
        cond_s  = cond[:60] + "..." if len(cond) > 60 else cond

        info = (
            f"📋 **{policy['정책명']}** 신청 안내\n"
            f"{'─' * 40}\n"
            f"기관: {policy['기관']}\n"
            f"내용: {brief}\n"
            f"대상: {policy['지원대상']} / {policy['나이']}\n"
            f"조건: {cond_s}\n"
            f"신청처: {policy.get('신청처', '주민센터')}\n"
            f"{'─' * 40}\n\n"
            f"총 **{len(checklist)}단계** 준비 과정을 안내해 드릴게요!\n\n"
        )
        return info + self._show_checklist_step(session)

    def _handle_checklist(self, session: HelperSession, user_input: str) -> str:
        checklist = session.selected_policy.get("체크리스트", [])
        cmd       = user_input.lower()

        if cmd in ("완료", "ok", "ㅇ", "예", "yes", "done", "체크", "넘어가"):
            session.checked_items[session.checklist_idx] = True
            session.checklist_idx += 1
            if session.checklist_idx >= len(checklist):
                session.state = HelperState.DOC_VERIFY
                return self._start_doc_verify(session)
            done = sum(session.checked_items)
            return f"✅ 완료! ({done}/{len(checklist)})\n\n" + self._show_checklist_step(session)

        elif cmd in ("건너뛰기", "skip", "다음"):
            session.checklist_idx += 1
            if session.checklist_idx >= len(checklist):
                session.state = HelperState.DOC_VERIFY
                return self._start_doc_verify(session)
            return "⏭ 다음 단계로 넘어갑니다.\n\n" + self._show_checklist_step(session)

        elif cmd in ("이전", "back", "뒤로"):
            if session.checklist_idx > 0:
                session.checklist_idx -= 1
            return "⬅ 이전 단계로 돌아갑니다.\n\n" + self._show_checklist_step(session)

        elif cmd in ("전체", "목록", "list"):
            return self._show_full_checklist(session)

        return (
            "💡 **안내**\n"
            "- 준비했으면 **완료** 를 입력하세요.\n"
            "- 다음으로 넘어가려면 **건너뛰기** 를 입력하세요.\n"
            "- 전체 목록 보려면 **전체** 를 입력하세요.\n\n"
            + self._show_checklist_step(session)
        )

    def _handle_doc_verify(self, session: HelperSession, user_input: str) -> str:
        if user_input.lower() in ("신청하기", "신청", "완료", "바로신청"):
            session.state = HelperState.COMPLETE
            return self._show_application_link(session)

        docs = [d.strip() for d in user_input.replace("·", ",").split(",") if d.strip()]
        if not docs:
            return "서류 목록을 쉼표로 구분해 입력해 주세요.\n예: 주민등록등본, 소득신고서"

        session.user_docs = docs
        verify_result     = self._verify_documents_text(session.selected_policy, docs)
        response          = f"🔍 **서류 검토 결과**\n{'─' * 40}\n{verify_result}\n{'─' * 40}\n\n"

        if "✅" in verify_result or "충분" in verify_result:
            session.state = HelperState.COMPLETE
            response += self._show_application_link(session)
        else:
            response += (
                "서류를 보완하신 후 **신청하기** 를 입력하면 신청 페이지로 안내해 드립니다.\n"
                "또는 준비된 서류 목록을 다시 입력해 주세요."
            )
        return response

    def _handle_complete(self, session: HelperSession, user_input: str) -> str:
        if user_input.lower() in ("처음", "reset", "다시"):
            session.reset()
            return self._welcome_message()
        url = session.selected_policy.get("url", "https://www.bokjiro.go.kr")
        return f"신청 페이지: {url}\n\n**처음** - 처음부터 다시 시작"

    # ------------------------------------------------------------------ #
    # 체크리스트 표시 헬퍼
    # ------------------------------------------------------------------ #

    def _show_checklist_step(self, session: HelperSession) -> str:
        checklist  = session.selected_policy.get("체크리스트", [])
        idx, total = session.checklist_idx, len(checklist)
        done       = sum(session.checked_items)
        bar_filled = int(20 * done / total) if total else 0
        bar        = "█" * bar_filled + "░" * (20 - bar_filled)

        return (
            f"진행도: [{bar}] {done}/{total}\n\n"
            f"[{idx + 1}/{total}단계] **{checklist[idx]}**\n\n"
            f"준비되셨으면 **완료** 를 입력해 주세요.\n"
            f"건너뛰려면 **건너뛰기**, 전체 보기는 **전체**"
        )

    def _show_full_checklist(self, session: HelperSession) -> str:
        checklist = session.selected_policy.get("체크리스트", [])
        lines     = ["📝 **전체 체크리스트**\n"]
        for i, item in enumerate(checklist):
            if session.checked_items[i]:
                mark = "✅"
            elif i == session.checklist_idx:
                mark = "▶"
            else:
                mark = "○"
            lines.append(f"{mark} {i + 1}. {item}")
        lines.append(f"\n현재 단계: {session.checklist_idx + 1}/{len(checklist)}")
        lines.append("**완료** 입력 시 다음 단계로 진행합니다.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 서류 검증 (텍스트 목록)
    # ------------------------------------------------------------------ #

    def _verify_documents_text(self, policy: dict, user_docs: list[str]) -> str:
        """LLM으로 제출 서류 목록이 충분한지 검증."""
        required = policy.get("제출서류", "")
        prompt = (
            f"정책명: {policy['정책명']}\n"
            f"필요 서류: {required}\n"
            f"사용자가 준비한 서류: {', '.join(user_docs)}\n\n"
            "사용자가 준비한 서류가 신청에 충분한지 간단히 분석해주세요.\n"
            "부족한 서류가 있으면 구체적으로, 어디서 발급받는지도 안내해주세요.\n"
            "200자 이내로 간결하게 답해주세요."
        )
        return self.llm.chat([{"role": "user", "content": prompt}])

    # ------------------------------------------------------------------ #
    # 포맷 헬퍼
    # ------------------------------------------------------------------ #

    def _start_doc_verify(self, session: HelperSession) -> str:
        p        = session.selected_policy
        required = p.get("제출서류", "")
        return (
            "🎉 **모든 단계 완료!**\n\n"
            f"📄 **서류 확인**\n"
            f"{'─' * 40}\n"
            f"{p['정책명']} 신청에 필요한 서류:\n"
            f"{required}\n"
            f"{'─' * 40}\n\n"
            "현재 준비하신 서류 목록을 입력해 주세요. (쉼표로 구분)\n"
            "예시: 주민등록등본, 소득신고서\n\n"
            "서류가 다 준비됐으면 바로 **신청하기** 를 입력하셔도 됩니다."
        )

    def _show_application_link(self, session: HelperSession) -> str:
        p         = session.selected_policy
        url       = p.get("url", "https://www.bokjiro.go.kr")
        checklist = p.get("체크리스트", [])
        done      = sum(session.checked_items)

        return (
            "🎊 **신청 준비 완료!**\n\n"
            f"정책명: **{p['정책명']}**\n"
            f"신청처: {p.get('신청처', '읍면동 주민센터')}\n"
            f"완료율: {done}/{len(checklist)} 단계\n\n"
            f"{'═' * 40}\n"
            "📌 **신청 방법**\n"
            f"{'─' * 40}\n"
            f"온라인: {url}\n"
            "오프라인: 가까운 읍면동 주민센터 방문\n"
            "전화상담: 보건복지상담센터 ☎ 129\n"
            f"{'═' * 40}\n\n"
            "다른 정책을 알아보려면 **처음** 을 입력하세요."
        )

    def _format_full_guide(self, policy: dict) -> str:
        """Orchestrator 경유 단발성 응답: 정책 전체 안내."""
        checklist = policy.get("체크리스트", [])
        steps     = "\n".join(f"  {i+1}. {step}" for i, step in enumerate(checklist))
        url       = policy.get("url", "https://www.bokjiro.go.kr")

        return (
            f"📋 **{policy['정책명']}** 신청 안내\n"
            f"{'─' * 40}\n"
            f"기관: {policy['기관']}\n"
            f"내용: {policy['내용']}\n"
            f"지원대상: {policy['지원대상']} / {policy['나이']}\n"
            f"조건: {policy['조건']}\n"
            f"제출서류: {policy['제출서류']}\n"
            f"신청처: {policy.get('신청처', '주민센터')}\n"
            f"{'─' * 40}\n\n"
            f"📝 **신청 체크리스트**\n{steps}\n\n"
            f"🔗 신청 링크: {url}\n\n"
            "더 자세한 단계별 안내가 필요하시면 **/helper/chat** 에서 대화해 보세요! 😊"
        )

    def _llm_general_guide(self, query: str) -> str:
        """검색 결과 없을 때 LLM으로 일반 서류 안내."""
        messages = [{
            "role": "user",
            "content": (
                f"사용자가 다음 복지 혜택 신청을 도움받고 싶어합니다: '{query}'\n\n"
                "일반적으로 복지 혜택 신청 시 필요한 서류와 절차를 친절하게 안내해주세요. "
                "구체적인 내용을 모르면 주민센터 방문이나 복지로(www.bokjiro.go.kr) 안내를 추천해주세요."
            ),
        }]
        return self.llm.chat(messages)

    def _welcome_message(self) -> str:
        return (
            "안녕하세요! 복지 서비스 신청 도우미입니다 🌱\n\n"
            "신청하고 싶은 복지 서비스 이름을 입력해 주세요.\n"
            "예시: 생계급여, 의료급여, 장학금, 주거, 에너지바우처 등\n\n"
            "언제든 **처음** 을 입력하면 처음부터 다시 시작합니다."
        )

    # ------------------------------------------------------------------ #
    # 세션 관리
    # ------------------------------------------------------------------ #

    def _get_or_create_session(self, session_id: str) -> HelperSession:
        if session_id not in self._sessions:
            self._sessions[session_id] = HelperSession()
        return self._sessions[session_id]

    def _load_image(self, image_input: str | bytes) -> tuple[bytes, str]:
        if isinstance(image_input, bytes):
            return image_input, "image/jpeg"
        path = Path(image_input)
        if not path.exists():
            raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {image_input}")
        mime_map = {
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".png": "image/png", ".webp": "image/webp",
            ".gif": "image/gif", ".heic": "image/heic",
        }
        return path.read_bytes(), mime_map.get(path.suffix.lower(), "image/jpeg")
