"""
소년소녀가장 관련 데이터 필터링
- 지자체: 직접 키워드 + 관련 서비스 키워드 (~121개)
- 중앙부처: 동일 기준 적용
- 법령: 전부 유지 (5개 법령, 280개 조문 — 이미 관련 법령만 수집)
"""
import json
import os

os.makedirs("data/filtered", exist_ok=True)

# ── 필터 키워드 정의 ──────────────────────────────────────────────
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


def is_relevant(item: dict) -> bool:
    """항목의 모든 텍스트 필드에서 키워드 하나라도 매칭되면 True"""
    text = " ".join(str(v) for v in item.values())
    return any(kw in text for kw in ALL_KEYWORDS)


# ── 1. 지자체 필터링 ──────────────────────────────────────────────
with open("data/raw/local_welfare.json", encoding="utf-8") as f:
    local_raw = json.load(f)

local_filtered = [item for item in local_raw if is_relevant(item)]

# 어떤 키워드에 걸렸는지 태깅 (디버그용 + RAG 메타데이터 활용 가능)
for item in local_filtered:
    text = " ".join(str(v) for v in item.values())
    matched = [kw for kw in ALL_KEYWORDS if kw in text]
    item["_matched_keywords"] = matched

with open("data/filtered/local_welfare.json", "w", encoding="utf-8") as f:
    json.dump(local_filtered, f, ensure_ascii=False, indent=2)

print(f"✅ 지자체: {len(local_raw)}개 → {len(local_filtered)}개")


# ── 2. 중앙부처 필터링 ───────────────────────────────────────────
with open("data/raw/central_welfare.json", encoding="utf-8") as f:
    central_raw = json.load(f)

central_filtered = [item for item in central_raw if is_relevant(item)]

for item in central_filtered:
    text = " ".join(str(v) for v in item.values())
    matched = [kw for kw in ALL_KEYWORDS if kw in text]
    item["_matched_keywords"] = matched

with open("data/filtered/central_welfare.json", "w", encoding="utf-8") as f:
    json.dump(central_filtered, f, ensure_ascii=False, indent=2)

print(f"✅ 중앙부처: {len(central_raw)}개 → {len(central_filtered)}개")


# ── 3. 법령은 전부 유지 (이미 관련 법령만 수집됨) ────────────────
with open("data/raw/laws.json", encoding="utf-8") as f:
    laws = json.load(f)

with open("data/filtered/laws.json", "w", encoding="utf-8") as f:
    json.dump(laws, f, ensure_ascii=False, indent=2)

print(f"✅ 법령: {len(laws)}개 조문 (필터 없이 전체 유지)")


# ── 결과 요약 ─────────────────────────────────────────────────────
print("\n📊 필터링 결과 요약")
print(f"  지자체   : {len(local_filtered):4d}개")
print(f"  중앙부처  : {len(central_filtered):4d}개")
print(f"  법령 조문 : {len(laws):4d}개")
total = len(local_filtered) + len(central_filtered) + len(laws)
print(f"  ─────────────────")
print(f"  합계      : {total:4d}개  (RAG 입력 문서)")

# ── 키워드별 히트 수 확인 ─────────────────────────────────────────
from collections import Counter
kw_count = Counter()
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
    print(f"  [{item.get('servNm','')}] {item.get('servDgst','')[:70]}")
    print(f"    키워드: {item['_matched_keywords']}")
