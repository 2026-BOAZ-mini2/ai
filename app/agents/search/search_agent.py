"""
app/agents/search/search_agent.py

RAG 기반 복지 혜택 검색 에이전트.
ChromaDB + bge-m3 임베딩으로 관련 복지서비스·법령을 검색하고
Gemini LLM으로 사용자 친화적 답변을 생성합니다.

사전 조건:
    embed_store.py 실행으로 app/data/chroma/ 벡터 DB가 구축되어 있어야 합니다.
"""

from __future__ import annotations

from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

from app.core.llm import LLMClient, get_llm_client


# ------------------------------------------------------------------ #
# 설정
# ------------------------------------------------------------------ #

_BASE_DIR   = Path(__file__).resolve().parent.parent.parent  # app/
CHROMA_PATH = str(_BASE_DIR / "data" / "chroma")
COLLECTION  = "doumi"
EMBED_MODEL = "BAAI/bge-m3"
TOP_K       = 5

SEARCH_SYSTEM_PROMPT = """당신은 기초생활수급자·취약계층을 위한 복지 혜택 검색 전문가입니다.

역할:
- 아래 [검색 결과]에서 사용자 조건에 맞는 혜택만 추려서 안내합니다.
- [검색 결과]에 없는 내용은 절대 지어내지 마세요. 없으면 "관련 정보를 찾지 못했어요"라고 말하세요.
- 어렵고 딱딱한 표현 대신 따뜻하고 친근한 말투를 사용하세요.

응답 형식 (해당 항목만 포함):
📋 **찾은 혜택 요약** - 몇 가지 찾았는지 한 줄 요약

각 혜택마다:
✅ **[혜택 이름]**
- 어떤 혜택인지: (한두 문장)
- 신청 방법: (방문/인터넷 등)
- 담당 기관: (지자체명 또는 부처명)
- 자세히 보기: (링크가 있으면 포함)

마지막에:
💡 더 궁금한 점이 있으면 편하게 물어보세요!
"""


# ------------------------------------------------------------------ #
# Search Agent
# ------------------------------------------------------------------ #

class SearchAgent:
    """
    ChromaDB + bge-m3 임베딩으로 복지 혜택을 검색하고
    Gemini LLM으로 사용자 친화적 답변을 생성하는 에이전트.

    사용 예시:
        agent = SearchAgent()
        result = agent.search("65세 혼자 사는데 받을 수 있는 혜택이 뭔가요?")
    """

    def __init__(self, llm_client: LLMClient | None = None):
        self.llm              = llm_client or get_llm_client()
        self._embed_model: SentenceTransformer | None = None
        self._collection: chromadb.Collection | None  = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def search(self, query: str, user_condition: str | None = None) -> str:
        """
        사용자 질문으로 복지 혜택을 검색하고 쉬운 말로 설명합니다.

        Args:
            query:          사용자 자연어 질문
            user_condition: (선택) Orchestrator가 추출한 사용자 상황 요약
        """
        self._ensure_loaded()

        search_text = f"{query} {user_condition}".strip() if user_condition else query
        retrieved   = self._retrieve(search_text)

        if not retrieved:
            return (
                "🔍 관련 혜택 정보를 찾지 못했어요.\n\n"
                "조건을 조금 더 구체적으로 알려주시면 다시 찾아볼게요.\n"
                "예) 나이, 가족 구성, 소득 수준 등"
            )

        return self._generate_answer(query, retrieved)

    # ------------------------------------------------------------------ #
    # 내부 - 검색
    # ------------------------------------------------------------------ #

    def _retrieve(self, query: str) -> list[dict]:
        query_emb = self._embed_model.encode(
            [query], normalize_embeddings=True
        ).tolist()

        results = self._collection.query(
            query_embeddings=query_emb,
            n_results=TOP_K,
        )

        return [
            {"text": d, "meta": m, "score": s}
            for d, m, s in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]

    # ------------------------------------------------------------------ #
    # 내부 - LLM 답변 생성
    # ------------------------------------------------------------------ #

    def _generate_answer(self, query: str, retrieved: list[dict]) -> str:
        context_parts = []
        for i, r in enumerate(retrieved, 1):
            meta   = r["meta"]
            source = meta.get("source", "")
            name   = meta.get("servNm") or meta.get("조문번호", "")
            link   = meta.get("link", "")
            part   = f"[{i}] ({source}) {name}\n{r['text']}"
            if link:
                part += f"\n신청링크: {link}"
            context_parts.append(part)

        prompt = f"[검색 결과]\n{chr(10).join(context_parts)}\n\n[사용자 질문]\n{query}"
        return self.llm.chat([{"role": "user", "content": prompt}], system=SEARCH_SYSTEM_PROMPT)

    # ------------------------------------------------------------------ #
    # 내부 - 지연 초기화
    # ------------------------------------------------------------------ #

    def _ensure_loaded(self) -> None:
        if self._embed_model is not None:
            return

        try:
            self._embed_model = SentenceTransformer(EMBED_MODEL)
        except Exception as e:
            raise RuntimeError(
                f"임베딩 모델 로드 실패: {e}\n"
                "pip install sentence-transformers"
            ) from e

        try:
            self._collection = chromadb.PersistentClient(path=CHROMA_PATH).get_collection(COLLECTION)
        except Exception as e:
            raise RuntimeError(
                f"ChromaDB 로드 실패: {e}\n"
                f"경로 '{CHROMA_PATH}' 에 ChromaDB가 존재하는지 확인하세요.\n"
                "embed_store.py를 먼저 실행해 벡터 DB를 구축해야 합니다."
            ) from e
