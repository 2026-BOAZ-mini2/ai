import requests
import json
import time
import os
import xml.etree.ElementTree as ET
import warnings
from dotenv import load_dotenv
warnings.filterwarnings("ignore")

load_dotenv()

# ✅ 공공데이터포털 API 인증키
API_KEY = os.environ["PUBLIC_DATA_API_KEY"]

# 법령 조문 조회 OC (data.go.kr 게이트웨이 공식 OC — 변경 불필요)
LAW_OC = "sapphire_5"

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

os.makedirs("data/raw", exist_ok=True)


# ── XML <servList> 한 항목을 dict 로 변환 ──────────────────────────
def xml_elem_to_dict(elem):
    d = {}
    for child in elem:
        text = (child.text or "").strip()
        d[child.tag] = text
    return d


# =============================================
# 1. 중앙부처 복지서비스 API  ✅
# =============================================
def fetch_central_welfare():
    print("📡 중앙부처 복지서비스 수집 중...")
    url = "https://apis.data.go.kr/B554287/NationalWelfareInformationsV001/NationalWelfarelistV001"

    all_items = []
    page = 1

    while True:
        params = {
            "serviceKey":  API_KEY,
            "callTp":      "L",    # L=목록
            "pageNo":      page,
            "numOfRows":   100,
            "srchKeyCode": "003",  # 003=제목+내용 (필수 파라미터)
        }
        try:
            res = requests.get(url, params=params, headers=HEADERS, timeout=15, verify=False)
            root = ET.fromstring(res.content)

            total = int(root.findtext("totalCount") or 0)
            items = [xml_elem_to_dict(s) for s in root.findall("servList")]

            if not items:
                print(f"  → 항목 없음 (totalCount={total})")
                break

            all_items.extend(items)
            print(f"  페이지 {page}: {len(items)}개 수집 (전체 {total}개)")

            if page * 100 >= total:
                break
            page += 1
            time.sleep(0.3)

        except Exception as e:
            print(f"  ❌ 오류: {e}")
            break

    with open("data/raw/central_welfare.json", "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"✅ 중앙부처 완료: 총 {len(all_items)}개")
    return all_items


# =============================================
# 2. 지자체 복지서비스 API  ✅
# =============================================
def fetch_local_welfare():
    print("📡 지자체 복지서비스 수집 중...")
    url = "https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations/LcgvWelfarelist"

    all_items = []
    page = 1

    while True:
        params = {
            "serviceKey": API_KEY,
            "callTp":    "L",
            "pageNo":    page,
            "numOfRows": 100,
        }
        try:
            res = requests.get(url, params=params, headers=HEADERS, timeout=15, verify=False)
            root = ET.fromstring(res.content)

            total = int(root.findtext("totalCount") or 0)
            items = [xml_elem_to_dict(s) for s in root.findall("servList")]

            if not items:
                print(f"  → 항목 없음 (totalCount={total})")
                break

            all_items.extend(items)
            print(f"  페이지 {page}: {len(items)}개 수집 (전체 {total}개)")

            if page * 100 >= total:
                break
            page += 1
            time.sleep(0.3)

        except Exception as e:
            print(f"  ❌ 오류: {e}")
            break

    with open("data/raw/local_welfare.json", "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"✅ 지자체 완료: 총 {len(all_items)}개")
    return all_items


# =============================================
# 3. 법령 API  ✅
# =============================================
TARGET_LAWS = [
    "아동복지법",
    "국민기초생활 보장법",
    "한부모가족지원법",
    "긴급복지지원법",
    "아동의 빈곤예방 및 지원 등에 관한 법률",
]

def fetch_law_content(law_name):
    print(f"  📜 {law_name} 수집 중...")

    # 1단계: 법령 MST 조회
    try:
        res = requests.get(
            "https://apis.data.go.kr/1170000/law/lawSearchList.do",
            params={"serviceKey": API_KEY, "target": "law", "type": "XML",
                    "query": law_name, "numOfRows": 5, "pageNo": 1},
            headers=HEADERS, timeout=10, verify=False
        )
        root = ET.fromstring(res.content)

        mst = None
        for law in root.findall(".//law"):
            name = (law.findtext("법령명한글") or "").strip()
            if name == law_name:
                mst = law.findtext("법령일련번호")
                break
        if not mst:
            first = root.find(".//law")
            if first is not None:
                mst = first.findtext("법령일련번호")
                print(f"    ⚠️ 정확 일치 없음 → '{first.findtext('법령명한글', '')}' 사용")
        if not mst:
            print(f"    ❌ 법령 없음")
            return None

    except Exception as e:
        print(f"    ❌ MST 조회 오류: {e}")
        return None

    # 2단계: 조문 본문 조회
    try:
        res2 = requests.get(
            "https://www.law.go.kr/DRF/lawService.do",
            params={"OC": LAW_OC, "target": "law", "type": "XML", "MST": mst},
            headers=HEADERS, timeout=20, verify=False
        )
        root2 = ET.fromstring(res2.content)

        articles = []
        # 실제 XML 구조: <조문> 안에 <조문단위> 여러 개
        for unit in root2.findall(".//조문단위"):
            kind       = (unit.findtext("조문여부") or "").strip()
            if kind == "전문":           # 장·절 구분자 건너뜀
                continue

            art_num   = (unit.findtext("조문번호")  or "").strip()
            art_title = (unit.findtext("조문제목")  or "").strip()
            art_body  = (unit.findtext("조문내용")  or "").strip()

            # 항 내용 합치기
            hangs = [h.findtext("항내용", "").strip() for h in unit.findall(".//항")]
            # 호 내용 합치기
            hos   = [h.findtext("호내용", "").strip() for h in unit.findall(".//호")]

            parts = [p for p in [art_body] + hangs + hos if p]
            full_text = " ".join(parts)

            if full_text.strip():
                articles.append({
                    "법령명":   law_name,
                    "조문번호": art_num,
                    "조문제목": art_title,
                    "내용":     full_text.strip(),
                })

        print(f"    ✅ {len(articles)}개 조문 수집")
        return articles

    except Exception as e:
        print(f"    ❌ 본문 조회 오류: {e}")
        return None


def fetch_all_laws():
    print("📡 법제처 법령 수집 중...")
    all_articles = []

    for law_name in TARGET_LAWS:
        articles = fetch_law_content(law_name)
        if articles:
            all_articles.extend(articles)
        time.sleep(0.5)

    with open("data/raw/laws.json", "w", encoding="utf-8") as f:
        json.dump(all_articles, f, ensure_ascii=False, indent=2)

    print(f"✅ 법령 완료: 총 {len(all_articles)}개 조문")
    return all_articles


# =============================================
# 4. 미리보기
# =============================================
def preview(items, name):
    print(f"\n📋 [{name}] 첫 번째 항목 구조:")
    if items:
        print(json.dumps(items[0], ensure_ascii=False, indent=2))
    else:
        print("  데이터 없음")


# =============================================
# 실행
# =============================================
if __name__ == "__main__":
    central = fetch_central_welfare()
    local   = fetch_local_welfare()
    laws    = fetch_all_laws()

    preview(central, "중앙부처")
    preview(local,   "지자체")
    preview(laws,    "법령")

    print("\n🎉 수집 완료! data/raw/ 폴더 확인해봐요")
    print(f"  - central_welfare.json : {len(central)}개")
    print(f"  - local_welfare.json   : {len(local)}개")
    print(f"  - laws.json            : {len(laws)}개 조문")
