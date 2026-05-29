"""
app/agents/guide/guide_agent.py

정책·혜택 문서를 쉬운 말로 설명해주는 에이전트.
- 텍스트 질문: 혜택 내용, 행정 용어를 쉽게 풀어서 설명
- 이미지 입력: 공문서/안내문 사진을 인식하여 내용 설명
"""

from __future__ import annotations

import base64
from pathlib import Path

from google.genai import types

from app.core.llm import LLMClient, get_llm_client


GUIDE_SYSTEM_PROMPT = """당신은 기초생활수급자를 위한 복지 혜택 안내 전문가입니다.

역할:
- 복지 혜택 공문서, 안내문, 정책 내용을 누구나 이해하기 쉬운 말로 설명합니다.
- 어려운 행정 용어나 법령 문구를 일상적인 언어로 풀어서 설명합니다.
- 이미지로 전달된 문서도 내용을 정확히 인식하여 설명합니다.

응답 원칙:
1. 초등학생도 이해할 수 있는 쉬운 단어를 사용하세요.
2. 핵심 내용(대상, 금액/혜택, 신청 방법, 기한)을 먼저 요약하세요.
3. 어려운 용어가 있으면 괄호 안에 쉬운 말로 풀어쓰세요. 예) 소득인정액(한 달에 버는 돈)
4. 신청자가 바로 실행할 수 있도록 구체적인 다음 단계를 안내하세요.
5. 항상 따뜻하고 친절한 어조를 유지하세요.

응답 형식:
📋 **핵심 요약** - 3줄 이내로 이 혜택이 무엇인지 설명
👥 **받을 수 있는 분** - 지원 대상
💰 **받을 수 있는 혜택** - 금액 또는 서비스 내용
📝 **신청 방법** - 어디서, 어떻게 신청하는지
⏰ **신청 기한** - 마감일 또는 상시 신청 여부
❓ **자주 묻는 질문** - 헷갈릴 수 있는 부분 미리 안내
"""


class GuideAgent:
    """
    복지 혜택 문서를 쉽게 설명해주는 에이전트.

    사용 예시:
        agent = GuideAgent()
        # 텍스트 질문
        answer = agent.explain_text("기초연금이 뭔가요?")
        # 이미지 설명
        answer = agent.explain_image("/path/to/document.jpg")
    """

    def __init__(self, llm_client: LLMClient | None = None):
        self.llm = llm_client or get_llm_client()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def explain_text(self, question: str, context: str | None = None) -> str:
        """
        텍스트 질문을 받아 혜택 내용을 쉽게 설명합니다.

        Args:
            question: 사용자 질문 또는 설명을 원하는 혜택 내용
            context:  (선택) 이전 대화 맥락이나 추가 정보

        Returns:
            쉽게 풀어 쓴 설명 텍스트
        """
        user_content = question
        if context:
            user_content = f"[참고 정보]\n{context}\n\n[질문]\n{question}"

        messages = [{"role": "user", "content": user_content}]
        return self.llm.chat(messages, system=GUIDE_SYSTEM_PROMPT)

    def explain_image(self, image_input: str | bytes, question: str | None = None) -> str:
        """
        이미지(공문서, 안내문 사진)를 받아 내용을 쉽게 설명합니다.

        Args:
            image_input: 이미지 파일 경로(str) 또는 바이트(bytes)
            question:    (선택) 이미지와 함께 전달할 추가 질문

        Returns:
            이미지 내용을 쉽게 풀어 쓴 설명 텍스트
        """
        image_bytes, mime_type = self._load_image(image_input)
        base64_image = base64.b64encode(image_bytes).decode("utf-8")

        user_text = (
            question
            if question
            else "이 문서의 내용을 쉽게 설명해주세요. 제가 받을 수 있는 혜택인지, 어떻게 신청하는지 알고 싶습니다."
        )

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
            system_instruction=GUIDE_SYSTEM_PROMPT,
        )

        response = self.llm.client.models.generate_content(
            model=self.llm.model,
            contents=contents,
            config=config,
        )
        return response.text

    # ------------------------------------------------------------------ #
    # Private helpers
    # ------------------------------------------------------------------ #

    def _load_image(self, image_input: str | bytes) -> tuple[bytes, str]:
        """파일 경로 또는 bytes를 받아 (bytes, mime_type) 반환."""
        if isinstance(image_input, bytes):
            return image_input, "image/jpeg"

        path = Path(image_input)
        if not path.exists():
            raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {image_input}")

        mime_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".heic": "image/heic",
            ".heif": "image/heif",
        }
        mime_type = mime_map.get(path.suffix.lower(), "image/jpeg")
        return path.read_bytes(), mime_type
