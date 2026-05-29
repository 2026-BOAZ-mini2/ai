"""
app/data/collect_data.py

공공데이터 포털 API에서 복지서비스·법령 데이터를 수집하고
app/data/raw/  에 원본을 저장합니다.

실행 방법 (프로젝트 루트에서):
    python -m app.data.collect_data

환경변수 (.env):
    PUBLIC_DATA_API_KEY=발급받은_인증키
    GEMINI_API_KEY=...

출력 파일:
    app/data/raw/central_welfare.json  ← 중앙부처 복지서비스
    app/data/raw/local_welfare.json    ← 지자체 복지서비스
    app/data/raw/laws.json             ← 법령 조문
"""

from __future__ import annotations

import json
import os
import time
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from dotenv import load_dotenv

warnings.filterwarnings("ignore")

# ------------------------------------------------------------------ #
# 경로 & 환경변수
# ------------------------------------------------------------------ #

BASE_DIR = Path(__file__).resolve().parent        # app/data/
RAW_DIR  = BASE_DIR / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv()
API_KEY = os.environ["PUBLIC_DATA_API_KEY"]
LAW_OC  = "sapphire_5"   # 법제처 OC (법령 조문 조회용)
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


# ------------------------------------------------------------------ #
# 유틸리티
# ------------------------------------------------------------------ #

def xml_elem_to_dict(elem: ET.Element) -> dict:
    """XML <servList> 한 항목을 dict로 변환."""
    return {child.tag: (child.text or "").strip() for child in elem}


# ------------------------------------------------------------------ #
# 1. 중앙부처 복지서비스
# ------------------------------------------------------------------ #

def fetch_central_welfare() -> list[dict]:
    print("📡 중앙부처 복지서비스 수집 중...")
    url       = "https://apis.data.go.kr/B554287/NationalWelfareInformationsV001/NationalWelfarelistV001"
    all_items: list[dict] = []
    page      = 1

    while True:
        params = {
            "serviceKey":  API_KEY,
            "callTp":      "L",
            "pageNo":      page,
            "numOfRows":   100,
            "srchKeyCode": "003",
        }
        try:
            res   = requests.get(url, params=params, headers=HEADERS, timeout=15, verify=False)
            root  = ET.fromstring(res.content)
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

    out_path = RAW_DIR / "central_welfare.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"✅ 중앙부처 완료: {len(all_items)}개 → {out_path}")
    return all_items


# ------------------------------------------------------------------ #
# 2. 지자체 복지서비스
# ------------------------------------------------------------------ #

def fetch_local_welfare() -> list[dict]:
    print("📡 지자체 복지서비스 수집 중...")
    url       = "https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations/LcgvWelfarelist"
    all_items: list[dict] = []
    page      = 1

    while True:
        params = {
            "serviceKey": API_KEY,
            "callTp":     "L",
            "pageNo":     page,
            "numOfRows":  100,
        }
        try:
            res   = requests.get(url, params=params, headers=HEADERS, timeout=15, verify=False)
            root  = ET.fromstring(res.content)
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

    out_path = RAW_DIR / "local_welfare.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"✅ 지자체 완료: {len(all_items)}개 → {out_path}")
    return all_items


# ------------------------------------------------------------------ #
# 3. 법령 조문
# ------------------------------------------------------------------ #

TARGET_LAWS = [
    "아동복지법",
    "국민기초생활 보장법",
    "한부모가족지원법",
    "긴급복지지원법",
    "아동의 빈곤예방 및 지원 등에 관한 법률",
]


def fetch_law_content(law_name: str) -> list[dict] | None:
    print(f"  📜 {law_name} 수집 중...")

    # 1단계: 법령 MST 번호 조회
    try:
        res  = requests.get(
            "https://apis.data.go.kr/1170000/law/lawSearchList.do",
            params={
                "serviceKey": API_KEY, "target": "law", "type": "XML",
                "query": law_name, "numOfRows": 5, "pageNo": 1,
            },
            headers=HEADERS, timeout=10, verify=False,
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
        res2  = requests.get(
            "https://www.law.go.kr/DRF/lawService.do",
            params={"OC": LAW_OC, "target": "law", "type": "XML", "MST": mst},
            headers=HEADERS, timeout=20, verify=False,
        )
        root2 = ET.fromstring(res2.content)

        articles: list[dict] = []
        for unit in root2.findall(".//조문단위"):
            if (unit.findtext("조문여부") or "").strip() == "전문":
                continue

            art_num   = (unit.findtext("조문번호")  or "").strip()
            art_title = (unit.findtext("조문제목")  or "").strip()
            art_body  = (unit.findtext("조문내용")  or "").strip()
            hangs     = [h.findtext("항내용", "").strip() for h in unit.findall(".//항")]
            hos       = [h.findtext("호내용", "").strip() for h in unit.findall(".//호")]

            parts     = [p for p in [art_body] + hangs + hos if p]
            full_text = " ".join(parts).strip()

            if full_text:
                articles.append({
                    "법령명":   law_name,
                    "조문번호": art_num,
                    "조문제목": art_title,
                    "내용":     full_text,
                })

        print(f"    ✅ {len(articles)}개 조문 수집")
        return articles

    except Exception as e:
        print(f"    ❌ 본문 조회 오류: {e}")
        return None


def fetch_all_laws() -> list[dict]:
    print("📡 법제처 법령 수집 중...")
    all_articles: list[dict] = []

    for law_name in TARGET_LAWS:
        articles = fetch_law_content(law_name)
        if articles:
            all_articles.extend(articles)
        time.sleep(0.5)

    out_path = RAW_DIR / "laws.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_articles, f, ensure_ascii=False, indent=2)

    print(f"✅ 법령 완료: {len(all_articles)}개 조문 → {out_path}")
    return all_articles


# ------------------------------------------------------------------ #
# 실행
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    central = fetch_central_welfare()
    local   = fetch_local_welfare()
    laws    = fetch_all_laws()

    print("\n🎉 수집 완료! app/data/raw/ 폴더를 확인하세요.")
    print(f"  - central_welfare.json : {len(central)}개")
    print(f"  - local_welfare.json   : {len(local)}개")
    print(f"  - laws.json            : {len(laws)}개 조문")
    print("\n다음 단계: app/data/filter_data.py 실행 → app/search/embed_store.py 실행")
