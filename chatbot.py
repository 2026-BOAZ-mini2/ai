"""
3단계: RAG 챗봇 (ChromaDB 검색 + Gemini 응답)
실행: python chatbot.py
"""
import os
from pathlib import Path
import chromadb
from dotenv import load_dotenv
from google import genai
from google.genai import types
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

# ── API 키 설정 ───────────────────────────────────────────────────
GEMINI_API_KEY  = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL    = "gemini-2.5-flash"
CHROMA_PATH     = str(BASE_DIR / "data" / "chroma")
COLLECTION_NAME = "doumi"
TOP_K = 5

# ── 모델 & DB 초기화 ──────────────────────────────────────────────
print("🤖 초기화 중...")
gemini = genai.Client(api_key=GEMINI_API_KEY)

embed_model = SentenceTransformer("BAAI/bge-m3")

client = chromadb.PersistentClient(path=CHROMA_PATH)
collection = client.get_collection(COLLECTION_NAME)
print(f"✅ 준비 완료 (벡터 {collection.count()}개)\n")

# ── 시스템 프롬프트 ───────────────────────────────────────────────
SYSTEM_PROMPT = """당신은 소년소녀가장을 돕는 복지 상담 챗봇 '도우미'입니다.

역할:
- 소년소녀가장(아동가장)이 받을 수 있는 복지서비스와 관련 법령을 안내합니다.
- 아래 제공된 [참고 자료]만을 근거로 답변하세요.
- 참고 자료에 없는 내용은 "해당 정보를 찾지 못했어요"라고 솔직하게 말하세요.
- 어렵고 딱딱한 표현 대신 따뜻하고 친근한 말투를 사용하세요.
- 신청 방법, 지원 대상, 지원 내용을 구체적으로 안내하세요.
- 관련 서비스가 여러 개면 목록으로 정리해서 보여주세요.
"""

# ── RAG 검색 ─────────────────────────────────────────────────────
def retrieve(query: str) -> list[dict]:
    query_emb = embed_model.encode([query], normalize_embeddings=True).tolist()
    results = collection.query(
        query_embeddings=query_emb,
        n_results=TOP_K,
    )
    docs   = results["documents"][0]
    metas  = results["metadatas"][0]
    scores = results["distances"][0]   # cosine distance (낮을수록 유사)
    return [{"text": d, "meta": m, "score": s}
            for d, m, s in zip(docs, metas, scores)]


# ── Gemini 응답 생성 ──────────────────────────────────────────────
def ask(query: str) -> str:
    retrieved = retrieve(query)

    # context 구성
    context_parts = []
    for i, r in enumerate(retrieved, 1):
        source = r["meta"].get("source", "")
        name   = r["meta"].get("servNm") or r["meta"].get("조문번호", "")
        link   = r["meta"].get("link", "")
        text   = r["text"]
        context_parts.append(
            f"[{i}] ({source}) {name}\n{text}"
            + (f"\n신청링크: {link}" if link else "")
        )

    context = "\n\n".join(context_parts)

    prompt = f"""{SYSTEM_PROMPT}

[참고 자료]
{context}

[질문]
{query}

[답변]"""

    response = gemini.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
    )
    return response.text


# ── 대화 루프 ─────────────────────────────────────────────────────
def main():
    print("=" * 50)
    print("  도우미 챗봇 - 소년소녀가장 복지 안내")
    print("  종료: 'q' 또는 'quit' 입력")
    print("=" * 50)

    while True:
        print()
        user_input = input("💬 질문: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("q", "quit", "종료", "exit"):
            print("도움이 됐으면 좋겠어요. 이용해 주셔서 감사합니다! 👋")
            break

        print("\n🔍 검색 중...\n")
        answer = ask(user_input)
        print(f"🤖 도우미:\n{answer}")


if __name__ == "__main__":
    main()
