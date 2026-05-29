"""
app/data/filter_data.py
 
app/data/raw/ 원본 JSON을 전처리하여
app/data/filtered/ 에 정제된 JSON을 저장합니다.
 
실행 방법 (프로젝트 루트에서):
    python -m app.data.filter_data
 
순서:
    1. collect_data.py  → raw/      생성
    2. filter_data.py   → filtered/ 생성  ← 여기
    3. embed_store.py   → chroma/   생성
 
필터 기준:
    - 지자체/중앙부처: DIRECT_KEYWORDS + RELATED_KEYWORDS 중 하나라도 매칭
    - 법령: 필터 없이 전체 유지 (collect_data.py에서 이미 관련 법령만 수집)
    - 매칭된 키워드는 _matched_keywords 필드로 태깅 (RAG 메타데이터 활용)
"""
 
from __future__ import annotations
 
import json
from collections import Counter
from pathlib import Path
 
# ------------------------------------------------------------------ #
# 경로
# ------------------------------------------------------------------ #
 
BASE_DIR     = Path(__file__).resolve().parent   # app/data/
RAW_DIR      = BASE_DIR / "raw"
FILTERED_DIR = BASE_DIR / "filtered"
FILTERED_DIR.mkdir(parents=True, exist_ok=True)
 
# ------------------------------------------------------------------ #
# 키워드 정의
# ------------------------------------------------------------------ #
 
# 소년소녀가장 직접 언급
DIRECT_KEYWORDS = [
    "소년소녀",
    "소년·소녀",
    "아동가장",
    "아동 가장",
]
 
# 소년소녀가장이 대상이거나 함께 지원받는 서비스
RELATED_KEYWORDS = [
    "가정위탁",
    "위탁아동",
    "보호아동",
    "요보호아동",
    "보호대상아동",
    "드림스타트",
    "지역아동센터",
    "아동복지시설",
    "아동자립",
    "아동생계",
    "자립준비청년",   # 아동복지시설·위탁가정 퇴소 청년 (소년소녀가장 성장 후 대상)
    "조손가정",       # 조부모가 양육하는 가정 — 소년소녀가장과 유사 취약 가구
]
 
ALL_KEYWORDS = DIRECT_KEYWORDS + RELATED_KEYWORDS
 
# ------------------------------------------------------------------ #
# 필터 함수
# ------------------------------------------------------------------ #
 
def is_relevant(item: dict) -> bool:
    """항목의 모든 텍스트 필드에서 키워드 하나라도 매칭되면 True."""
    text = " ".join(str(v) for v in item.values())
    return any(kw in text for kw in ALL_KEYWORDS)
 
 
def tag_keywords(item: dict) -> dict:
    """매칭된 키워드를 _matched_keywords 필드로 태깅 (원본 변경 없이 복사본 반환)."""
    text = " ".join(str(v) for v in item.values())
    item["_matched_keywords"] = [kw for kw in ALL_KEYWORDS if kw in text]
    return item
 
# ------------------------------------------------------------------ #
# 실행
# ------------------------------------------------------------------ #
 
def run() -> None:
    # ── 1. 지자체 필터링 ────────────────────────────────────────────
    with open(RAW_DIR / "local_welfare.json", encoding="utf-8") as f:
        local_raw = json.load(f)
 
    local_filtered = [tag_keywords(item) for item in local_raw if is_relevant(item)]
 
    with open(FILTERED_DIR / "local_welfare.json", "w", encoding="utf-8") as f:
        json.dump(local_filtered, f, ensure_ascii=False, indent=2)
    print(f"✅ 지자체: {len(local_raw)}개 → {len(local_filtered)}개")
 
    # ── 2. 중앙부처 필터링 ──────────────────────────────────────────
    with open(RAW_DIR / "central_welfare.json", encoding="utf-8") as f:
        central_raw = json.load(f)
 
    central_filtered = [tag_keywords(item) for item in central_raw if is_relevant(item)]
 
    with open(FILTERED_DIR / "central_welfare.json", "w", encoding="utf-8") as f:
        json.dump(central_filtered, f, ensure_ascii=False, indent=2)
    print(f"✅ 중앙부처: {len(central_raw)}개 → {len(central_filtered)}개")
 
    # ── 3. 법령: 필터 없이 전체 유지 ────────────────────────────────
    # collect_data.py에서 이미 관련 법령만 수집했으므로 전체 유지
    with open(RAW_DIR / "laws.json", encoding="utf-8") as f:
        laws = json.load(f)
 
    with open(FILTERED_DIR / "laws.json", "w", encoding="utf-8") as f:
        json.dump(laws, f, ensure_ascii=False, indent=2)
    print(f"✅ 법령: {len(laws)}개 조문 (필터 없이 전체 유지)")
 
    # ── 결과 요약 ────────────────────────────────────────────────────
    total = len(local_filtered) + len(central_filtered) + len(laws)
    print(f"""
📊 필터링 결과 요약
  지자체   : {len(local_filtered):4d}개
  중앙부처  : {len(central_filtered):4d}개
  법령 조문 : {len(laws):4d}개
  ─────────────────
  합계      : {total:4d}개  (RAG 입력 문서)""")
 
    # ── 키워드별 히트 수 ─────────────────────────────────────────────
    kw_count: Counter = Counter()
    for item in local_filtered + central_filtered:
        for kw in item.get("_matched_keywords", []):
            kw_count[kw] += 1
 
    print("\n🔍 키워드별 히트 수 (지자체 + 중앙부처)")
    for kw, cnt in kw_count.most_common():
        label = "직접" if kw in DIRECT_KEYWORDS else "관련"
        print(f"  [{label}] {kw}: {cnt}개")
 
    # ── 샘플 출력 ────────────────────────────────────────────────────
    print("\n📋 지자체 필터링 샘플 3개")
    for item in local_filtered[:3]:
        print(f"  [{item.get('servNm', '')}] {item.get('servDgst', '')[:70]}")
        print(f"    키워드: {item['_matched_keywords']}")
 
    print(f"\n📂 저장 위치: {FILTERED_DIR}")
    print("다음 단계: python -m app.search.embed_store")
 
 
if __name__ == "__main__":
    run()