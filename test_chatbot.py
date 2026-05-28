"""빠른 동작 확인용 — 질문 3개 자동 테스트"""
from chatbot import ask

questions = [
    "소년소녀가장이 받을 수 있는 생계 지원이 뭐가 있어요?",
    "가정위탁아동 양육보조금은 어떻게 신청해요?",
    "아동복지법에서 보호대상아동은 어떻게 정의하나요?",
]

for q in questions:
    print(f"\n{'='*55}")
    print(f"💬 {q}")
    print(f"{'='*55}")
    print(ask(q))
