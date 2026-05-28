from fastapi import FastAPI
from pydantic import BaseModel
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from chatbot import ask

app = FastAPI(
    title="Helper - 도우미 챗봇",
    description="소년소녀가장 복지 안내 RAG 챗봇 API",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)


class QueryRequest(BaseModel):
    query: str


class QueryResponse(BaseModel):
    answer: str


@app.get("/")
def read_root():
    return {"message": "도우미 챗봇 서버가 실행 중입니다."}


@app.post("/ask", response_model=QueryResponse)
def ask_chatbot(request: QueryRequest):
    answer = ask(request.query)
    return QueryResponse(answer=answer)
