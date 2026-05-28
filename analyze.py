import json

with open("data/filtered/local_welfare.json", encoding="utf-8") as f:
    data = json.load(f)

# 자립지원만 걸린 항목 샘플 (직접 키워드 없는 것)
only_jaribjiwon = [x for x in data if x["_matched_keywords"] == ["자립지원"]]
print(f"'자립지원'만 걸린 항목: {len(only_jaribjiwon)}개")
for x in only_jaribjiwon[:10]:
    name = x.get("servNm", "")
    tgt  = x.get("trgterIndvdlNmArray", "없음")
    desc = x.get("servDgst", "")[:55]
    print(f"  [{name}] 대상:{tgt} | {desc}")
