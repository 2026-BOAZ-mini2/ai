import os
import requests, warnings
from dotenv import load_dotenv
warnings.filterwarnings("ignore")

load_dotenv()
API_KEY = os.environ["PUBLIC_DATA_API_KEY"]
HEADERS = {"User-Agent": "Mozilla/5.0"}
P = {"serviceKey": API_KEY, "callTp": "L", "pageNo": 1, "numOfRows": 3, "srchKeyCode": "003"}

def t(label, url):
    r = requests.get(url, params=P, headers=HEADERS, timeout=10, verify=False)
    print(f"[{r.status_code}] {label}")
    if r.text.strip():
        print(f"  {r.text[:300]}")
    else:
        print("  (빈 응답)")

# 공지에서 확인된 중앙부처 정확한 URL
t("중앙 공지URL http",  "http://apis.data.go.kr/B554287/NationalWelfareInformationsV001/NationalWelfarelistV001")
t("중앙 공지URL https", "https://apis.data.go.kr/B554287/NationalWelfareInformationsV001/NationalWelfarelistV001")

# 지자체: 여러 경로 추측
for op in ["LocalGovernmentWelfarelistV001", "LcgvWelfarelistV001",
           "LocalWelfarelistV001", "LgWelfarelistV001",
           "LocalGovernmentWelfarelist", "LocalGovernmentWelfareInformationsV001"]:
    t(f"지자체 /{op}", f"https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations/{op}")
