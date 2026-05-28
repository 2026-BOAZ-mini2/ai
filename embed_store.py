"""
2단계: 전처리 + 임베딩(bge-m3) + ChromaDB 저장
실행: python embed_store.py
"""
import json
import os
import chromadb
from sentence_transformers import SentenceTransformer
from tqdm import tqdm

# ── 설정 ──────────────────────────────────────────────────────────
CHROMA_PATH = "data/chroma"
COLLECTION_NAME = "doumi"
EMBED_MODEL = "BAAI/bge-m3"
BATCH_SIZE = 32

os.makedirs(CHROMA_PATH, exist_ok=True)

# ── 임베딩 모델 로드 ──────────────────────────────────────────────
print("🤖 bge-m3 모델 로딩 중... (첫 실행 시 ~570MB 다운로드)")
model = SentenceTransformer(EMBED_MODEL)
print("✅ 모델 로드 완료\n")

# ── ChromaDB 초기화 ───────────────────────────────────────────────
client = chromadb.PersistentClient(path=CHROMA_PATH)

# 기존 컬렉션 삭제 후 재생성 (재실행 시 중복 방지)
try:
    client.delete_collection(COLLECTION_NAME)
except:
    pass
collection = client.create_collection(
    name=COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"}
)

# ── 문서 변환 함수 ────────────────────────────────────────────────
def welfare_to_text(item: dict, source: str) -> str:
    """복지서비스 항목 → 검색용 텍스트"""
    parts = []
    if item.get("servNm"):
        parts.append(f"서비스명: {item['servNm']}")
    if item.get("jurMnofNm"):                          # 중앙부처
        parts.append(f"소관부처: {item['jurMnofNm']}")
    if item.get("bizChrDeptNm"):                        # 지자체
        parts.append(f"담당기관: {item['bizChrDeptNm']}")
    if item.get("ctpvNm"):
        sido = item["ctpvNm"]
        sgg  = item.get("sggNm", "")
        parts.append(f"지역: {sido} {sgg}".strip())
    if item.get("servDgst"):
        parts.append(f"내용: {item['servDgst']}")
    if item.get("trgterIndvdlNmArray"):
        parts.append(f"지원대상: {item['trgterIndvdlNmArray']}")
    if item.get("lifeNmArray"):
        parts.append(f"생애주기: {item['lifeNmArray']}")
    if item.get("srvPvsnNm"):
        parts.append(f"지원유형: {item['srvPvsnNm']}")
    if item.get("aplyMtdNm"):
        parts.append(f"신청방법: {item['aplyMtdNm']}")
    return "\n".join(parts)


def law_to_text(item: dict) -> str:
    """법령 조문 → 검색용 텍스트"""
    title = f"제{item['조문번호']}조" if item.get("조문번호") else ""
    if item.get("조문제목"):
        title += f"({item['조문제목']})"
    return f"법령명: {item.get('법령명', '')}\n조문: {title}\n내용: {item.get('내용', '')}"


# ── 데이터 로드 & 문서 생성 ───────────────────────────────────────
docs, metas, ids = [], [], []

# 1. 중앙부처 복지서비스
with open("data/filtered/central_welfare.json", encoding="utf-8") as f:
    central = json.load(f)
for item in central:
    text = welfare_to_text(item, "중앙부처")
    docs.append(text)
    metas.append({
        "source":   "중앙부처",
        "servId":   item.get("servId", ""),
        "servNm":   item.get("servNm", ""),
        "link":     item.get("servDtlLink", ""),
    })
    ids.append(f"central_{item.get('servId', len(ids))}")
print(f"📄 중앙부처: {len(central)}개")

# 2. 지자체 복지서비스
with open("data/filtered/local_welfare.json", encoding="utf-8") as f:
    local = json.load(f)
for item in local:
    text = welfare_to_text(item, "지자체")
    docs.append(text)
    metas.append({
        "source":   "지자체",
        "servId":   item.get("servId", ""),
        "servNm":   item.get("servNm", ""),
        "ctpvNm":   item.get("ctpvNm", ""),
        "sggNm":    item.get("sggNm", ""),
        "link":     item.get("servDtlLink", ""),
    })
    ids.append(f"local_{item.get('servId', len(ids))}")
print(f"📄 지자체: {len(local)}개")

# 3. 법령 조문
with open("data/filtered/laws.json", encoding="utf-8") as f:
    laws = json.load(f)
for i, item in enumerate(laws):
    text = law_to_text(item)
    docs.append(text)
    metas.append({
        "source":   "법령",
        "법령명":   item.get("법령명", ""),
        "조문번호": item.get("조문번호", ""),
        "조문제목": item.get("조문제목", ""),
    })
    ids.append(f"law_{i}")
print(f"📄 법령: {len(laws)}개 조문")
print(f"\n📦 총 {len(docs)}개 문서 임베딩 시작...\n")

# ── 배치 임베딩 & ChromaDB 저장 ──────────────────────────────────
for i in tqdm(range(0, len(docs), BATCH_SIZE), desc="임베딩"):
    batch_docs  = docs[i:i+BATCH_SIZE]
    batch_metas = metas[i:i+BATCH_SIZE]
    batch_ids   = ids[i:i+BATCH_SIZE]

    embeddings = model.encode(
        batch_docs,
        normalize_embeddings=True,   # cosine similarity 용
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

# ── 빠른 검색 테스트 ─────────────────────────────────────────────
print("\n🔍 검색 테스트: '소년소녀가장 생계 지원'")
test_emb = model.encode(["소년소녀가장 생계 지원"], normalize_embeddings=True).tolist()
results = collection.query(query_embeddings=test_emb, n_results=3)

for i, (doc, meta) in enumerate(zip(results["documents"][0], results["metadatas"][0])):
    print(f"\n  [{i+1}] {meta.get('servNm') or meta.get('조문번호','')} ({meta['source']})")
    print(f"       {doc[:80]}...")
