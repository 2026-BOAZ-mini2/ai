"""
app/agents/search/embed_store.py

복지서비스·법령 JSON → bge-m3 임베딩 → ChromaDB 저장 스크립트.

실행 방법 (프로젝트 루트에서):
    python -m app.agents.search.embed_store

사전 조건:
    app/data/filtered/central_welfare.json
    app/data/filtered/local_welfare.json
    app/data/filtered/laws.json

출력:
    app/data/chroma/
"""

from __future__ import annotations

import json
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer
from tqdm import tqdm


# ------------------------------------------------------------------ #
# 경로 설정
# ------------------------------------------------------------------ #

_BASE_DIR       = Path(__file__).resolve().parent.parent.parent  # app/
FILTERED_DIR    = _BASE_DIR / "data" / "filtered"
CHROMA_PATH     = str(_BASE_DIR / "data" / "chroma")
COLLECTION_NAME = "doumi"
EMBED_MODEL     = "BAAI/bge-m3"
BATCH_SIZE      = 32


# ------------------------------------------------------------------ #
# 문서 변환 함수
# ------------------------------------------------------------------ #

def welfare_to_text(item: dict) -> str:
    """복지서비스 JSON 항목 → 검색용 텍스트."""
    parts = []
    if item.get("servNm"):
        parts.append(f"서비스명: {item['servNm']}")
    if item.get("jurMnofNm"):
        parts.append(f"소관부처: {item['jurMnofNm']}")
    if item.get("bizChrDeptNm"):
        parts.append(f"담당기관: {item['bizChrDeptNm']}")
    if item.get("ctpvNm"):
        sido = item["ctpvNm"]
        sgg  = item.get("sggNm", "")
        parts.append(f"지역: {sido} {sgg}".strip())
    if item.get("servDgst"):
        parts.append(f"내용: {item['servDgst']}")
    tgt = item.get("trgterIndvdlArray") or item.get("trgterIndvdlNmArray", "")
    if tgt:
        parts.append(f"지원대상: {tgt}")
    life = item.get("lifeArray") or item.get("lifeNmArray", "")
    if life:
        parts.append(f"생애주기: {life}")
    if item.get("srvPvsnNm"):
        parts.append(f"지원유형: {item['srvPvsnNm']}")
    if item.get("aplyMtdNm"):
        parts.append(f"신청방법: {item['aplyMtdNm']}")
    return "\n".join(parts)


def law_to_text(item: dict) -> str:
    """법령 조문 JSON → 검색용 텍스트."""
    title = f"제{item['조문번호']}조" if item.get("조문번호") else ""
    if item.get("조문제목"):
        title += f"({item['조문제목']})"
    return f"법령명: {item.get('법령명', '')}\n조문: {title}\n내용: {item.get('내용', '')}"


# ------------------------------------------------------------------ #
# 메인 실행
# ------------------------------------------------------------------ #

def build_vector_db() -> None:
    print("🤖 bge-m3 모델 로딩 중... (첫 실행 시 ~570MB 다운로드)")
    model = SentenceTransformer(EMBED_MODEL)
    print("✅ 모델 로드 완료\n")

    Path(CHROMA_PATH).mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=CHROMA_PATH)

    try:
        client.delete_collection(COLLECTION_NAME)
        print("🗑️  기존 컬렉션 삭제 완료")
    except Exception:
        pass

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    docs:  list[str]  = []
    metas: list[dict] = []
    ids:   list[str]  = []

    # 중앙부처 복지서비스
    with open(FILTERED_DIR / "central_welfare.json", encoding="utf-8") as f:
        central = json.load(f)
    for item in central:
        docs.append(welfare_to_text(item))
        metas.append({
            "source": "중앙부처",
            "servId": item.get("servId", ""),
            "servNm": item.get("servNm", ""),
            "link":   item.get("servDtlLink", ""),
        })
        ids.append(f"central_{item.get('servId', len(ids))}")
    print(f"📄 중앙부처: {len(central)}개")

    # 지자체 복지서비스
    with open(FILTERED_DIR / "local_welfare.json", encoding="utf-8") as f:
        local = json.load(f)
    for item in local:
        docs.append(welfare_to_text(item))
        metas.append({
            "source": "지자체",
            "servId": item.get("servId", ""),
            "servNm": item.get("servNm", ""),
            "ctpvNm": item.get("ctpvNm", ""),
            "sggNm":  item.get("sggNm", ""),
            "link":   item.get("servDtlLink", ""),
        })
        ids.append(f"local_{item.get('servId', len(ids))}")
    print(f"📄 지자체: {len(local)}개")

    # 법령 조문
    with open(FILTERED_DIR / "laws.json", encoding="utf-8") as f:
        laws = json.load(f)
    for i, item in enumerate(laws):
        docs.append(law_to_text(item))
        metas.append({
            "source":   "법령",
            "법령명":   item.get("법령명", ""),
            "조문번호": item.get("조문번호", ""),
            "조문제목": item.get("조문제목", ""),
        })
        ids.append(f"law_{i}")
    print(f"📄 법령: {len(laws)}개 조문")
    print(f"\n📦 총 {len(docs)}개 문서 임베딩 시작...\n")

    for i in tqdm(range(0, len(docs), BATCH_SIZE), desc="임베딩"):
        batch_docs  = docs[i : i + BATCH_SIZE]
        batch_metas = metas[i : i + BATCH_SIZE]
        batch_ids   = ids[i : i + BATCH_SIZE]

        embeddings = model.encode(
            batch_docs,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()

        collection.add(
            embeddings=embeddings,
            documents=batch_docs,
            metadatas=batch_metas,
            ids=batch_ids,
        )

    print(f"\n✅ ChromaDB 저장 완료!")
    print(f"   저장 위치: {CHROMA_PATH}/")
    print(f"   총 벡터 수: {collection.count()}개")

    # 검색 테스트
    print("\n🔍 검색 테스트: '소년소녀가장 생계 지원'")
    test_emb = model.encode(["소년소녀가장 생계 지원"], normalize_embeddings=True).tolist()
    results  = collection.query(query_embeddings=test_emb, n_results=3)
    for i, (doc, meta) in enumerate(zip(results["documents"][0], results["metadatas"][0])):
        name = meta.get("servNm") or meta.get("조문번호", "")
        print(f"\n  [{i+1}] {name} ({meta['source']})")
        print(f"       {doc[:80]}...")


if __name__ == "__main__":
    build_vector_db()
